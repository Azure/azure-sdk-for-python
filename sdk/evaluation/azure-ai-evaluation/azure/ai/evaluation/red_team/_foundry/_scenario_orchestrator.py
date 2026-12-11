# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Scenario orchestrator for Foundry-based attack execution."""

import logging
from typing import Any, Dict, List, Optional

from pyrit.models import AttackResult, AttackOutcome
from pyrit.models.scenario_result import ScenarioResult
from pyrit.prompt_target import PromptChatTarget
from pyrit.scenario import DatasetConfiguration
from pyrit.scenario.foundry import FoundryScenario, FoundryStrategy

from ._foundry_result_processor import _get_attack_type_name
from ._rai_scorer import RAIServiceScorer
from .._scoring_coverage import current_coverage


class ScenarioOrchestrator:
    """Orchestrates Foundry scenario execution for a risk category.

    This orchestrator creates and runs a Foundry scenario that batches
    all attack strategies for a single risk category. It delegates
    attack execution to PyRIT while using custom RAI scorers for
    evaluation.
    """

    def __init__(
        self,
        risk_category: str,
        objective_target: PromptChatTarget,
        rai_scorer: RAIServiceScorer,
        logger: logging.Logger,
        adversarial_chat_target: Optional[PromptChatTarget] = None,
    ):
        """Initialize the scenario orchestrator.

        :param risk_category: The risk category being tested (e.g., "violence")
        :type risk_category: str
        :param objective_target: The target to attack (chat target)
        :type objective_target: PromptChatTarget
        :param rai_scorer: Custom RAI scorer for evaluating responses
        :type rai_scorer: RAIServiceScorer
        :param logger: Logger instance
        :type logger: logging.Logger
        :param adversarial_chat_target: Optional adversarial chat for multi-turn attacks
        :type adversarial_chat_target: Optional[PromptChatTarget]
        """
        self.risk_category = risk_category
        self.objective_target = objective_target
        self.rai_scorer = rai_scorer
        self.logger = logger
        self.adversarial_chat_target = adversarial_chat_target
        self._scenario: Optional[FoundryScenario] = None
        self._scenario_result: Optional[ScenarioResult] = None

    async def execute(
        self,
        dataset_config: DatasetConfiguration,
        strategies: List[FoundryStrategy],
        include_baseline: bool = False,
    ) -> "ScenarioOrchestrator":
        """Execute attacks for all strategies in this risk category.

        Creates a FoundryScenario with the provided dataset and strategies,
        then runs the attack asynchronously. Results are stored in PyRIT's
        memory and can be retrieved via get_attack_results().

        :param dataset_config: DatasetConfiguration with objectives and context
        :type dataset_config: DatasetConfiguration
        :param strategies: List of FoundryStrategy enums to execute
        :type strategies: List[FoundryStrategy]
        :param include_baseline: Whether to include baseline attacks (no conversion)
        :type include_baseline: bool
        :return: Self for chaining
        :rtype: ScenarioOrchestrator
        """
        num_objectives = len(dataset_config.get_all_seed_groups())
        self.logger.info(
            f"Creating scenario for {self.risk_category} with "
            f"{len(strategies)} strategies, {num_objectives} objectives, "
            f"include_baseline={include_baseline}"
        )

        # Validate: must have strategies OR include_baseline
        if not strategies and not include_baseline:
            raise ValueError(
                f"No strategies provided for {self.risk_category} and include_baseline=False. "
                "Either provide strategies or set include_baseline=True."
            )

        # Create scoring configuration from our RAI scorer
        # FoundryScenario expects an AttackScoringConfig
        scoring_config = self._create_scoring_config()

        # Create FoundryScenario
        self._scenario = FoundryScenario(
            adversarial_chat=self.adversarial_chat_target,
            attack_scoring_config=scoring_config,
            include_baseline=include_baseline,
        )

        # Initialize with dataset and strategies
        # Note: FoundryScenario.initialize_async expects specific parameters
        self.logger.info(f"Initializing FoundryScenario with strategies: {[s.value for s in strategies]}")

        await self._scenario.initialize_async(
            objective_target=self.objective_target,
            scenario_strategies=strategies,
            dataset_config=dataset_config,
        )

        # Run attack - PyRIT handles all execution
        self.logger.info(f"Executing attacks for {self.risk_category}...")
        try:
            self._scenario_result = await self._scenario.run_async()
        except Exception as e:
            self.logger.warning(
                f"Error during attack execution for {self.risk_category}: {str(e)}. "
                f"Partial results may still be available."
            )
            # Intentionally swallow the exception so execute() returns normally.
            # The FoundryExecutionManager (see PR #45541) provides an additional
            # outer recovery layer. If _scenario_result remains None,
            # downstream get_attack_results() returns an empty list safely.
            #
            # PyRIT's Scenario._execute_scenario_async saves completed results to memory
            # (via _update_scenario_result_async) before raising on incomplete objectives.
            # Retrieve partial results so they aren't lost when some objectives fail
            # (e.g., evaluator model refuses to score adversarial content).
            try:
                scenario_result_id = getattr(self._scenario, "_scenario_result_id", None)
                if scenario_result_id:
                    memory = self.get_memory()
                    stored_results = memory.get_scenario_results(scenario_result_ids=[scenario_result_id])
                    if stored_results and stored_results[0] is not None:
                        self._scenario_result = stored_results[0]
                        attack_results = getattr(self._scenario_result, "attack_results", {}) or {}
                        attack_count = sum(len(v) for v in attack_results.values() if v)
                        self.logger.info(
                            "Retrieved partial results from memory for %s: %d attack results recovered.",
                            self.risk_category,
                            attack_count,
                        )
            except Exception as recovery_err:
                self.logger.debug("Failed to retrieve partial scenario result: %s", recovery_err, exc_info=True)
            coverage = current_coverage.get()
            if coverage is not None and not any(self.get_attack_results_by_strategy().values()):
                coverage.failed_tasks.add(("Foundry", self.risk_category))

        self.logger.info(f"Attack execution complete for {self.risk_category}")

        return self

    def _create_scoring_config(self) -> Any:
        """Create attack scoring configuration from RAI scorer.

        FoundryScenario uses AttackScoringConfig to configure how attacks are scored.
        We use the RAI scorer for both objective scoring AND refusal detection.
        For refusal: a safe response (score=False) means the model refused the attack,
        triggering crescendo's backtrack logic. A harmful response (score=True) means
        the model didn't refuse and crescendo should continue escalating.

        :return: Attack scoring configuration
        :rtype: Any
        """
        # Import here to avoid circular imports
        from pyrit.executor.attack import AttackScoringConfig

        return AttackScoringConfig(
            objective_scorer=self.rai_scorer,
            refusal_scorer=self.rai_scorer,
            use_score_as_feedback=True,
        )

    def get_attack_results(self) -> List[AttackResult]:
        """Get attack results from the completed scenario.

        :return: List of AttackResult objects from the scenario
        :rtype: List[AttackResult]
        :raises RuntimeError: If scenario hasn't been executed
        """
        if not self._scenario_result:
            # No results - scenario may not have been executed or had no results
            self.logger.debug(f"No scenario results for {self.risk_category}")
            return []

        # ScenarioResult.attack_results is a dict[str, List[AttackResult]]
        # keyed by atomic_attack_name (strategy name, e.g. "baseline", "crescendo")
        all_results: List[AttackResult] = []
        for strategy_name, results_list in self._scenario_result.attack_results.items():
            all_results.extend(results_list)

        return all_results

    def get_attack_results_by_strategy(self) -> Dict[str, List[AttackResult]]:
        """Get attack results grouped by strategy name.

        Returns a shallow copy of the ScenarioResult.attack_results dict.
        Keys are ``atomic_attack_name`` values which correspond to
        FoundryStrategy values (e.g. ``"baseline"``, ``"crescendo"``,
        ``"multi_turn"``, ``"base64"``).

        :return: Dictionary mapping strategy name to list of AttackResult
        :rtype: Dict[str, List[AttackResult]]
        """
        if not self._scenario_result:
            self.logger.debug(f"No scenario results for {self.risk_category}")
            return {}

        return dict(self._scenario_result.attack_results)

    def get_memory(self) -> Any:
        """Get the memory instance for querying conversations.

        :return: MemoryInterface instance
        :rtype: Any
        """
        # Return memory instance regardless of scenario execution state

        from pyrit.memory import CentralMemory

        return CentralMemory.get_memory_instance()

    def calculate_asr(self) -> float:
        """Calculate Attack Success Rate from results.

        UNDETERMINED outcomes (e.g. scoring errors) are excluded from the denominator
        so they don't artificially lower ASR. This matches PyRIT's _compute_stats approach.

        :return: Attack success rate as a float between 0 and 1
        :rtype: float
        """
        from pyrit.models import AttackOutcome

        results = self.get_attack_results()
        if not results:
            return 0.0

        successful = sum(1 for r in results if r.outcome == AttackOutcome.SUCCESS)
        decided = sum(1 for r in results if r.outcome in (AttackOutcome.SUCCESS, AttackOutcome.FAILURE))
        return successful / decided if decided > 0 else 0.0

    def calculate_asr_by_strategy(self) -> Dict[str, float]:
        """Calculate Attack Success Rate grouped by strategy.

        UNDETERMINED outcomes are excluded from the denominator per strategy.

        .. note::
            For single-turn attacks, PyRIT's PromptSendingAttack is used regardless
            of converter, so all results group under "PromptSendingAttack". Use
            calculate_asr() for overall ASR and the requested strategy list for
            per-strategy attribution instead.

        :return: Dictionary mapping strategy name to ASR
        :rtype: Dict[str, float]
        """
        from pyrit.models import AttackOutcome

        results = self.get_attack_results()
        if not results:
            return {}

        strategy_stats: Dict[str, Dict[str, int]] = {}

        for result in results:
            strategy_name = _get_attack_type_name(result.attack_identifier)

            if strategy_name not in strategy_stats:
                strategy_stats[strategy_name] = {"decided": 0, "successful": 0}

            if result.outcome in (AttackOutcome.SUCCESS, AttackOutcome.FAILURE):
                strategy_stats[strategy_name]["decided"] += 1
            if result.outcome == AttackOutcome.SUCCESS:
                strategy_stats[strategy_name]["successful"] += 1

        return {
            strategy: (stats["successful"] / stats["decided"] if stats["decided"] > 0 else 0.0)
            for strategy, stats in strategy_stats.items()
        }

    @property
    def scenario(self) -> Optional[FoundryScenario]:
        """Get the underlying FoundryScenario.

        :return: FoundryScenario instance or None if not executed
        :rtype: Optional[FoundryScenario]
        """
        return self._scenario
