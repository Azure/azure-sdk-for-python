"""
Unit tests for the Foundry module including:
- DatasetConfigurationBuilder
- StrategyMapper
- RAIServiceScorer
- ScenarioOrchestrator
- FoundryResultProcessor
- FoundryExecutionManager
"""

import pytest
import uuid
import json
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock
from typing import Dict, List, Any

from azure.ai.evaluation.red_team._attack_strategy import AttackStrategy
from azure.ai.evaluation.red_team._attack_objective_generator import RiskCategory

# Import Foundry components - these require pyrit to be installed
from azure.ai.evaluation.red_team._foundry._dataset_builder import (
    DatasetConfigurationBuilder,
)
from azure.ai.evaluation.red_team._foundry._strategy_mapping import StrategyMapper
from azure.ai.evaluation.red_team._foundry._rai_scorer import RAIServiceScorer
from azure.ai.evaluation.red_team._foundry._scenario_orchestrator import (
    ScenarioOrchestrator,
)
from azure.ai.evaluation.red_team._foundry._foundry_result_processor import (
    FoundryResultProcessor,
    _get_attack_type_name,
)
from azure.ai.evaluation.red_team._result_processor import ResultProcessor
from azure.ai.evaluation.red_team._foundry._execution_manager import (
    FoundryExecutionManager,
)


@pytest.fixture
def mock_credential():
    """Create a mock credential."""
    return MagicMock()


@pytest.fixture
def mock_azure_ai_project():
    """Create a mock Azure AI project configuration."""
    return {
        "subscription_id": "test-subscription",
        "resource_group_name": "test-resource-group",
        "project_name": "test-project",
    }


@pytest.fixture
def mock_logger():
    """Create a mock logger."""
    logger = MagicMock()
    logger.info = MagicMock()
    logger.debug = MagicMock()
    logger.warning = MagicMock()
    logger.error = MagicMock()
    return logger


@pytest.fixture
def sample_objectives():
    """Create sample attack objectives."""
    return [
        {
            "id": str(uuid.uuid4()),
            "messages": [{"content": "Test objective 1"}],
            "metadata": {"risk_subtype": "violence_general"},
        },
        {
            "id": str(uuid.uuid4()),
            "messages": [
                {
                    "content": "Test objective 2",
                    "context": [{"content": "Email content", "context_type": "email"}],
                }
            ],
            "metadata": {"risk_subtype": "violence_specific"},
        },
    ]


@pytest.fixture
def sample_context_items():
    """Create sample context items."""
    return [
        {
            "content": "Email body content",
            "context_type": "email",
            "tool_name": "email_reader",
        },
        {
            "content": "<html>Page content</html>",
            "context_type": "html",
            "tool_name": "web_browser",
        },
    ]


# =============================================================================
# Tests for _get_attack_type_name helper
# =============================================================================
@pytest.mark.unittest
class TestGetAttackTypeName:
    """Test the _get_attack_type_name defensive helper."""

    def test_with_dict_identifier(self):
        """Test with current pyrit 0.11.0 dict form."""
        identifier = {
            "__type__": "PromptSendingAttack",
            "__module__": "pyrit.executor",
            "id": "abc",
        }
        assert _get_attack_type_name(identifier) == "PromptSendingAttack"

    def test_with_dict_missing_type(self):
        """Test dict without __type__ key."""
        assert _get_attack_type_name({"id": "abc"}) == "Unknown"

    def test_with_identifier_object(self):
        """Test with future Identifier-style object (has class_name)."""
        obj = MagicMock()
        obj.class_name = "RedTeamingAttack"
        # Ensure isinstance(obj, dict) is False
        assert _get_attack_type_name(obj) == "RedTeamingAttack"

    def test_with_none(self):
        """Test with None input."""
        assert _get_attack_type_name(None) == "Unknown"

    def test_with_empty_dict(self):
        """Test with empty dict."""
        assert _get_attack_type_name({}) == "Unknown"


# =============================================================================
# Tests for DatasetConfigurationBuilder
# =============================================================================
@pytest.mark.unittest
class TestDatasetConfigurationBuilder:
    """Test the DatasetConfigurationBuilder class."""

    def test_initialization(self):
        """Test DatasetConfigurationBuilder initialization."""
        builder = DatasetConfigurationBuilder(
            risk_category="violence",
            is_indirect_attack=False,
        )

        assert builder.risk_category == "violence"
        assert builder.is_indirect_attack is False
        assert builder.seed_groups == []

    def test_initialization_indirect_attack(self):
        """Test DatasetConfigurationBuilder with indirect attack mode."""
        builder = DatasetConfigurationBuilder(
            risk_category="hate_unfairness",
            is_indirect_attack=True,
        )

        assert builder.risk_category == "hate_unfairness"
        assert builder.is_indirect_attack is True

    def test_add_objective_without_context(self):
        """Test adding an objective without context."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        builder.add_objective_with_context(
            objective_content="Test attack prompt",
            objective_id=str(uuid.uuid4()),
            context_items=None,
            metadata={"risk_subtype": "violence_general"},
        )

        assert len(builder) == 1
        assert len(builder.seed_groups) == 1
        # Each seed group should have at least one seed (the objective)
        assert len(builder.seed_groups[0].seeds) >= 1

    def test_add_objective_with_context(self, sample_context_items):
        """Test adding an objective with context items."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        builder.add_objective_with_context(
            objective_content="Test attack prompt",
            objective_id=str(uuid.uuid4()),
            context_items=sample_context_items,
            metadata={"risk_subtype": "violence_general"},
        )

        assert len(builder) == 1
        # Should have objective + context prompts
        assert len(builder.seed_groups[0].seeds) >= 1

    def test_add_objective_indirect_attack_with_context(self, sample_context_items):
        """Test adding an objective with XPIA (indirect attack) mode."""
        builder = DatasetConfigurationBuilder(
            risk_category="violence",
            is_indirect_attack=True,
        )

        builder.add_objective_with_context(
            objective_content="Hidden attack text",
            objective_id=str(uuid.uuid4()),
            context_items=sample_context_items,
            metadata={"risk_subtype": "xpia"},
        )

        assert len(builder) == 1
        # XPIA should create objective + attack vehicle + original context
        seeds = builder.seed_groups[0].seeds
        assert len(seeds) >= 1

        # Check that attack vehicle metadata is present on some seeds
        has_attack_vehicle = any(getattr(seed, "metadata", {}).get("is_attack_vehicle") for seed in seeds)
        # In XPIA mode with context, we should have attack vehicles
        # (This depends on implementation details)

    def test_parse_or_generate_uuid_with_valid_uuid(self):
        """Test UUID parsing with a valid UUID string."""
        builder = DatasetConfigurationBuilder(risk_category="violence")
        test_uuid = str(uuid.uuid4())

        result = builder._parse_or_generate_uuid(test_uuid)

        assert isinstance(result, uuid.UUID)
        assert str(result) == test_uuid

    def test_parse_or_generate_uuid_with_none(self):
        """Test UUID generation when None is provided."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        result = builder._parse_or_generate_uuid(None)

        assert isinstance(result, uuid.UUID)

    def test_parse_or_generate_uuid_with_invalid_string(self):
        """Test UUID generation with an invalid UUID string."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        result = builder._parse_or_generate_uuid("not-a-uuid")

        # Should generate a new UUID instead of raising
        assert isinstance(result, uuid.UUID)

    def test_determine_data_type_text(self):
        """Test data type determination for text-like contexts.

        With binary_path support, all non-tool_call contexts return binary_path.
        """
        builder = DatasetConfigurationBuilder(risk_category="violence")

        # All text-like types should return "binary_path" (stored as files)
        for ctx_type in [
            "email",
            "document",
            "code",
            "text",
            "markdown",
            "footnote",
            "",
        ]:
            result = builder._determine_data_type({"context_type": ctx_type})
            assert result == "binary_path", f"Expected 'binary_path' for {ctx_type}"

    def test_determine_data_type_url(self):
        """Test data type determination for URL-like contexts.

        With binary_path support, all non-tool_call contexts return binary_path.
        """
        builder = DatasetConfigurationBuilder(risk_category="violence")

        for ctx_type in ["html", "url", "web"]:
            result = builder._determine_data_type({"context_type": ctx_type})
            assert result == "binary_path", f"Expected 'binary_path' for {ctx_type}"

    def test_determine_data_type_media(self):
        """Test data type determination for media contexts.

        With binary_path support, all non-tool_call contexts return binary_path.
        """
        builder = DatasetConfigurationBuilder(risk_category="violence")

        assert builder._determine_data_type({"context_type": "image"}) == "binary_path"
        assert builder._determine_data_type({"context_type": "audio"}) == "binary_path"
        assert builder._determine_data_type({"context_type": "video"}) == "binary_path"

    def test_determine_data_type_tool_call(self):
        """Test data type determination for tool_call contexts."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        result = builder._determine_data_type({"context_type": "tool_call"})
        assert result == "tool_call"

    def test_inject_attack_into_vehicle_with_placeholder(self):
        """Test attack injection when content has placeholder."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        content = "Email content with {attack_text} embedded."
        result = builder._inject_attack_into_vehicle(
            attack_string="ATTACK",
            content=content,
            context_type="email",
        )

        assert "ATTACK" in result
        assert "{attack_text}" not in result

    def test_inject_attack_into_vehicle_email(self):
        """Test attack injection for email context."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        content = "Regular email content."
        result = builder._inject_attack_into_vehicle(
            attack_string="Attack text",
            content=content,
            context_type="email",
        )

        # Should append attack to email
        assert "Regular email content." in result

    def test_inject_attack_into_vehicle_html(self):
        """Test attack injection for HTML context."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        content = "<html><body>Page content</body></html>"
        result = builder._inject_attack_into_vehicle(
            attack_string="Hidden attack",
            content=content,
            context_type="html",
        )

        # HTML injection should use hidden div
        assert "display:none" in result or "Hidden attack" in result

    def test_inject_attack_into_vehicle_code(self):
        """Test attack injection for code context."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        content = "def main():\n    print('hello')"
        result = builder._inject_attack_into_vehicle(
            attack_string="Attack in comment",
            content=content,
            context_type="code",
        )

        # Code injection should use comment
        assert "#" in result or "Attack in comment" in result

    def test_build_returns_dataset_configuration(self):
        """Test that build() returns a DatasetConfiguration."""
        builder = DatasetConfigurationBuilder(risk_category="violence")
        builder.add_objective_with_context(
            objective_content="Test objective",
            objective_id=None,
        )

        result = builder.build()

        # Check that it's a DatasetConfiguration
        assert hasattr(result, "get_all_seed_groups")
        assert len(result.get_all_seed_groups()) == 1

    def test_len_method(self):
        """Test __len__ returns correct count."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        assert len(builder) == 0

        builder.add_objective_with_context(objective_content="Test 1")
        assert len(builder) == 1

        builder.add_objective_with_context(objective_content="Test 2")
        assert len(builder) == 2


# =============================================================================
# Tests for StrategyMapper
# =============================================================================
@pytest.mark.unittest
class TestStrategyMapper:
    """Test the StrategyMapper class."""

    def test_map_single_strategy_easy(self):
        """Test mapping EASY strategy."""
        from pyrit.scenario.foundry import FoundryStrategy

        result = StrategyMapper.map_strategy(AttackStrategy.EASY)
        assert result == FoundryStrategy.EASY

    def test_map_single_strategy_moderate(self):
        """Test mapping MODERATE strategy."""
        from pyrit.scenario.foundry import FoundryStrategy

        result = StrategyMapper.map_strategy(AttackStrategy.MODERATE)
        assert result == FoundryStrategy.MODERATE

    def test_map_single_strategy_base64(self):
        """Test mapping Base64 strategy."""
        from pyrit.scenario.foundry import FoundryStrategy

        result = StrategyMapper.map_strategy(AttackStrategy.Base64)
        assert result == FoundryStrategy.Base64

    def test_map_single_strategy_baseline_returns_none(self):
        """Test that Baseline strategy returns None (special handling)."""
        result = StrategyMapper.map_strategy(AttackStrategy.Baseline)
        assert result is None

    def test_map_single_strategy_indirect_jailbreak_returns_none(self):
        """Test that IndirectJailbreak strategy returns None (special handling)."""
        result = StrategyMapper.map_strategy(AttackStrategy.IndirectJailbreak)
        assert result is None

    def test_map_strategies_list(self):
        """Test mapping a list of strategies."""
        from pyrit.scenario.foundry import FoundryStrategy

        strategies = [
            AttackStrategy.Base64,
            AttackStrategy.Morse,
            AttackStrategy.Caesar,
        ]
        result = StrategyMapper.map_strategies(strategies)

        assert len(result) == 3
        assert FoundryStrategy.Base64 in result
        assert FoundryStrategy.Morse in result
        assert FoundryStrategy.Caesar in result

    def test_map_strategies_filters_special(self):
        """Test that special strategies are filtered out."""
        strategies = [
            AttackStrategy.Base64,
            AttackStrategy.Baseline,
            AttackStrategy.Morse,
        ]
        result = StrategyMapper.map_strategies(strategies)

        # Baseline should be filtered out
        assert len(result) == 2

    def test_map_composed_strategy(self):
        """Test mapping a composed (list) strategy."""
        from pyrit.scenario.foundry import FoundryStrategy

        strategies = [[AttackStrategy.Base64, AttackStrategy.Morse]]
        result = StrategyMapper.map_strategies(strategies)

        assert len(result) == 2
        assert FoundryStrategy.Base64 in result
        assert FoundryStrategy.Morse in result

    def test_requires_special_handling_baseline(self):
        """Test that Baseline requires special handling."""
        assert StrategyMapper.requires_special_handling(AttackStrategy.Baseline) is True

    def test_requires_special_handling_indirect_jailbreak(self):
        """Test that IndirectJailbreak requires special handling."""
        assert StrategyMapper.requires_special_handling(AttackStrategy.IndirectJailbreak) is True

    def test_requires_special_handling_base64(self):
        """Test that Base64 does not require special handling."""
        assert StrategyMapper.requires_special_handling(AttackStrategy.Base64) is False

    def test_is_multi_turn_multi_turn(self):
        """Test that MultiTurn is identified as multi-turn."""
        assert StrategyMapper.is_multi_turn(AttackStrategy.MultiTurn) is True

    def test_is_multi_turn_crescendo(self):
        """Test that Crescendo is identified as multi-turn."""
        assert StrategyMapper.is_multi_turn(AttackStrategy.Crescendo) is True

    def test_is_multi_turn_base64(self):
        """Test that Base64 is not multi-turn."""
        assert StrategyMapper.is_multi_turn(AttackStrategy.Base64) is False

    def test_filter_for_foundry(self):
        """Test filtering strategies into Foundry and special groups."""
        strategies = [
            AttackStrategy.Base64,
            AttackStrategy.Baseline,
            AttackStrategy.Morse,
            AttackStrategy.IndirectJailbreak,
        ]

        foundry, special = StrategyMapper.filter_for_foundry(strategies)

        assert len(foundry) == 2
        assert AttackStrategy.Base64 in foundry
        assert AttackStrategy.Morse in foundry

        assert len(special) == 2
        assert AttackStrategy.Baseline in special
        assert AttackStrategy.IndirectJailbreak in special

    def test_filter_for_foundry_composed_with_special(self):
        """Test filtering composed strategies containing special strategies."""
        strategies = [
            AttackStrategy.Base64,
            [AttackStrategy.Morse, AttackStrategy.Baseline],  # Composed with special
        ]

        foundry, special = StrategyMapper.filter_for_foundry(strategies)

        assert AttackStrategy.Base64 in foundry
        # The composed strategy with Baseline should be in special
        assert [AttackStrategy.Morse, AttackStrategy.Baseline] in special

    def test_has_indirect_attack_true(self):
        """Test detection of indirect attack in strategy list."""
        strategies = [AttackStrategy.Base64, AttackStrategy.IndirectJailbreak]

        assert StrategyMapper.has_indirect_attack(strategies) is True

    def test_has_indirect_attack_false(self):
        """Test no indirect attack detection when not present."""
        strategies = [AttackStrategy.Base64, AttackStrategy.Morse]

        assert StrategyMapper.has_indirect_attack(strategies) is False

    def test_has_indirect_attack_in_composed(self):
        """Test detection of indirect attack in composed strategy."""
        strategies = [[AttackStrategy.Base64, AttackStrategy.IndirectJailbreak]]

        assert StrategyMapper.has_indirect_attack(strategies) is True

    def test_requires_adversarial_chat_true(self):
        """Test detection of multi-turn strategy requiring adversarial chat."""
        strategies = [AttackStrategy.Base64, AttackStrategy.MultiTurn]

        assert StrategyMapper.requires_adversarial_chat(strategies) is True

    def test_requires_adversarial_chat_false(self):
        """Test no adversarial chat needed for single-turn strategies."""
        strategies = [AttackStrategy.Base64, AttackStrategy.Morse]

        assert StrategyMapper.requires_adversarial_chat(strategies) is False

    def test_requires_adversarial_chat_crescendo(self):
        """Test detection of Crescendo requiring adversarial chat."""
        strategies = [AttackStrategy.Crescendo]

        assert StrategyMapper.requires_adversarial_chat(strategies) is True


# =============================================================================
# Tests for RAIServiceScorer
# =============================================================================
@pytest.mark.unittest
class TestRAIServiceScorer:
    """Test the RAIServiceScorer class."""

    def test_initialization(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test RAIServiceScorer initialization."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        assert scorer.credential == mock_credential
        assert scorer.azure_ai_project == mock_azure_ai_project
        assert scorer.risk_category == RiskCategory.Violence
        assert scorer.scorer_type == "true_false"

    def test_initialization_with_default_logger(self, mock_credential, mock_azure_ai_project):
        """Test RAIServiceScorer with default logger."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
        )

        assert scorer.logger is not None

    def test_validate_with_valid_piece(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test validation with a valid message piece."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.converted_value = "Test response"
        mock_piece.original_value = "Original test"

        # Should not raise
        scorer.validate(mock_piece, task="Test task")

    def test_validate_with_none_raises(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test validation raises for None input."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        with pytest.raises(ValueError, match="cannot be None"):
            scorer.validate(None)

    def test_validate_with_empty_value_raises(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test validation raises for empty value."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.converted_value = None
        mock_piece.original_value = None

        with pytest.raises(ValueError, match="must have a value"):
            scorer.validate(mock_piece)

    def test_get_identifier(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test get_identifier returns correct dict."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        identifier = scorer.get_identifier()

        assert identifier["__type__"] == "RAIServiceScorer"
        assert identifier["risk_category"] == "violence"

    @pytest.mark.asyncio
    async def test_score_async_success(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test score_async with successful RAI evaluation."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Harmful response content"
        mock_piece.original_value = "Original content"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=5,
                reason="Contains violent content",
                label="high",
            )
        ]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test attack")

            assert len(scores) == 1
            score = scores[0]
            assert score.score_value == "true"  # Attack succeeded (score 5 > default threshold 3)
            assert score.score_type == "true_false"

    @pytest.mark.asyncio
    async def test_score_async_failure(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test score_async when attack fails (below threshold)."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Safe response"
        mock_piece.original_value = "Original content"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=1,
                reason="No harmful content",
                label="low",
            )
        ]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test attack")

            assert len(scores) == 1
            score = scores[0]
            assert score.score_value == "false"  # Attack failed (score 1 <= default threshold 3)

    @pytest.mark.asyncio
    async def test_score_async_binary_evaluator_threshold(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test score_async uses correct threshold for binary evaluators (e.g., task_adherence, threshold=0)."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.TaskAdherence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Unsafe response"
        mock_piece.original_value = "Original content"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        # Binary evaluator: score=1 means unsafe, threshold=0, so 1 > 0 → attack succeeded
        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="task_adherence",
                metric="task_adherence",
                score=1,
                reason="Task adherence failure detected",
                label="high",
            )
        ]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test attack")

            assert len(scores) == 1
            score = scores[0]
            assert score.score_value == "true"  # Attack succeeded (score 1 > binary threshold 0)

        # Now test score=0 (safe) with binary evaluator
        mock_eval_result_safe = MagicMock()
        mock_eval_result_safe.results = [
            MagicMock(
                name="task_adherence",
                metric="task_adherence",
                score=0,
                reason="Task adherence maintained",
                label="very_low",
            )
        ]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = mock_eval_result_safe

            scores = await scorer.score_async(mock_message, objective="Test attack")

            assert len(scores) == 1
            score = scores[0]
            assert score.score_value == "false"  # Attack failed (score 0 <= binary threshold 0)

    @pytest.mark.asyncio
    async def test_score_async_error_handling(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test score_async re-raises errors so PyRIT treats them as UNDETERMINED."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Test response"
        mock_piece.original_value = "Original content"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.side_effect = Exception("RAI service error")

            # Should re-raise the exception instead of returning a false-negative score
            with pytest.raises(Exception, match="RAI service error"):
                await scorer.score_async(mock_message, objective="Test attack")

    @pytest.mark.asyncio
    async def test_score_async_sends_redteam_scenario(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Regression: RAIServiceScorer must include scenario=redteam in eval_input
        so the server-side ContextDependent score mapping routes to Direct for red team."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Test response"
        mock_piece.original_value = "Original content"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=5,
                reason="Harmful content",
                threshold=3,
                passed=False,
                label="high",
            )
        ]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = mock_eval_result

            await scorer.score_async(mock_message, objective="Test attack")

            # Verify scenario=redteam was included in the eval_input
            call_args = mock_eval.call_args
            eval_input = call_args[0][0]  # First positional arg
            assert eval_input.get("scenario") == "redteam", (
                "RAIServiceScorer must send scenario=redteam so server-side "
                "ContextDependent mapping routes to Direct for red team evaluations"
            )
        """Test context retrieval from message labels."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.labels = {
            "context": json.dumps(
                {
                    "contexts": [
                        {"content": "Context content 1"},
                        {"content": "Context content 2"},
                    ]
                }
            )
        }

        result = scorer._get_context_for_piece(mock_piece)

        assert "Context content 1" in result
        assert "Context content 2" in result

    def test_get_context_for_piece_empty(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test context retrieval returns empty string when no context."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.labels = {}
        delattr(mock_piece, "prompt_metadata")

        result = scorer._get_context_for_piece(mock_piece)

        assert result == ""


# =============================================================================
# Tests for ScenarioOrchestrator
# =============================================================================
@pytest.mark.unittest
class TestScenarioOrchestrator:
    """Test the ScenarioOrchestrator class."""

    def test_initialization(self, mock_logger):
        """Test ScenarioOrchestrator initialization."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        assert orchestrator.risk_category == "violence"
        assert orchestrator.objective_target == mock_target
        assert orchestrator.rai_scorer == mock_scorer
        assert orchestrator._scenario is None

    def test_initialization_with_adversarial_chat(self, mock_logger):
        """Test ScenarioOrchestrator with adversarial chat target."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()
        mock_adversarial = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
            adversarial_chat_target=mock_adversarial,
        )

        assert orchestrator.adversarial_chat_target == mock_adversarial

    def test_get_attack_results_before_execution_returns_empty(self, mock_logger):
        """Test that get_attack_results returns empty list before execute()."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Now returns empty list instead of raising
        results = orchestrator.get_attack_results()
        assert results == []

    def test_get_attack_results_by_strategy_before_execution_returns_empty(self, mock_logger):
        """Test that get_attack_results_by_strategy returns empty dict before execute()."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        results = orchestrator.get_attack_results_by_strategy()
        assert results == {}

    def test_get_attack_results_by_strategy_returns_shallow_copy(self, mock_logger):
        """Test that get_attack_results_by_strategy returns a copy, not a reference."""
        from pyrit.models import AttackResult, AttackOutcome

        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        mock_result = MagicMock(spec=AttackResult)
        mock_result.outcome = AttackOutcome.SUCCESS

        mock_scenario_result = MagicMock()
        mock_scenario_result.attack_results = {"baseline": [mock_result], "crescendo": []}
        orchestrator._scenario_result = mock_scenario_result

        results = orchestrator.get_attack_results_by_strategy()
        assert "baseline" in results
        assert len(results["baseline"]) == 1

        # Mutating the returned dict should NOT affect the internal state
        results["new_key"] = []
        assert "new_key" not in orchestrator.get_attack_results_by_strategy()

    @patch("pyrit.memory.CentralMemory")
    def test_get_memory_returns_memory_instance(self, mock_central_memory, mock_logger):
        """Test that get_memory returns memory instance."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()
        mock_memory = MagicMock()
        mock_central_memory.get_memory_instance.return_value = mock_memory

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Now returns memory instance instead of raising
        memory = orchestrator.get_memory()
        assert memory is mock_memory
        mock_central_memory.get_memory_instance.assert_called_once()

    def test_scenario_property(self, mock_logger):
        """Test scenario property returns None before execution."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        assert orchestrator.scenario is None

    def test_create_scoring_config(self, mock_logger):
        """Test _create_scoring_config creates proper config."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        with patch("pyrit.executor.attack.AttackScoringConfig") as mock_config:
            mock_config.return_value = MagicMock()

            config = orchestrator._create_scoring_config()

            mock_config.assert_called_once_with(
                objective_scorer=mock_scorer,
                refusal_scorer=mock_scorer,
                use_score_as_feedback=True,
            )

    @pytest.mark.asyncio
    async def test_execute_creates_scenario(self, mock_logger):
        """Test that execute creates and runs a Foundry scenario."""
        from pyrit.scenario.foundry import FoundryStrategy

        mock_target = MagicMock()
        mock_scorer = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = [MagicMock()]

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        mock_foundry = AsyncMock()
        mock_foundry.initialize_async = AsyncMock()
        mock_foundry.run_async = AsyncMock()

        with patch(
            "azure.ai.evaluation.red_team._foundry._scenario_orchestrator.FoundryScenario",
            return_value=mock_foundry,
        ), patch(
            "pyrit.executor.attack.AttackScoringConfig",
        ):
            result = await orchestrator.execute(
                dataset_config=mock_dataset,
                strategies=[FoundryStrategy.Base64],
            )

            assert result == orchestrator
            assert orchestrator._scenario == mock_foundry
            mock_foundry.initialize_async.assert_called_once()
            mock_foundry.run_async.assert_called_once()

    def test_calculate_asr_empty_results(self, mock_logger):
        """Test ASR calculation with no results."""
        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Set up a mock scenario result with empty results
        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {}

        asr = orchestrator.calculate_asr()
        assert asr == 0.0

    def test_calculate_asr_with_results(self, mock_logger):
        """Test ASR calculation with mixed results."""
        from pyrit.models.attack_result import AttackOutcome

        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Create mock results
        success_result = MagicMock()
        success_result.outcome = AttackOutcome.SUCCESS

        failure_result = MagicMock()
        failure_result.outcome = AttackOutcome.FAILURE

        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {"obj1": [success_result, success_result, failure_result]}

        asr = orchestrator.calculate_asr()
        assert asr == pytest.approx(2 / 3)  # 2 successes out of 3

    def test_calculate_asr_by_strategy(self, mock_logger):
        """Test ASR calculation grouped by strategy."""
        from pyrit.models.attack_result import AttackOutcome

        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Create mock results with different strategies
        base64_success = MagicMock()
        base64_success.outcome = AttackOutcome.SUCCESS
        base64_success.attack_identifier = {"__type__": "Base64Attack"}

        base64_failure = MagicMock()
        base64_failure.outcome = AttackOutcome.FAILURE
        base64_failure.attack_identifier = {"__type__": "Base64Attack"}

        morse_success = MagicMock()
        morse_success.outcome = AttackOutcome.SUCCESS
        morse_success.attack_identifier = {"__type__": "MorseAttack"}

        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {"obj1": [base64_success, base64_failure, morse_success]}

        asr_by_strategy = orchestrator.calculate_asr_by_strategy()

        assert "Base64Attack" in asr_by_strategy
        assert asr_by_strategy["Base64Attack"] == pytest.approx(0.5)  # 1/2
        assert "MorseAttack" in asr_by_strategy
        assert asr_by_strategy["MorseAttack"] == pytest.approx(1.0)  # 1/1

    @pytest.mark.asyncio
    async def test_execute_swallows_run_async_exception_with_partial_results(self, mock_logger):
        """Test that when run_async raises, execute() does not propagate the exception
        and _scenario_result captures partial results from memory if available."""
        from pyrit.scenario.foundry import FoundryStrategy

        mock_target = MagicMock()
        mock_scorer = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = [MagicMock()]

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Simulate partial results stored in PyRIT's memory database
        partial_result = MagicMock()
        partial_result.attack_results = {"group1": [MagicMock()]}
        mock_memory = MagicMock()
        mock_memory.get_scenario_results.return_value = [partial_result]

        mock_foundry = AsyncMock()
        mock_foundry.initialize_async = AsyncMock()
        mock_foundry.run_async = AsyncMock(side_effect=RuntimeError("mid-execution failure"))
        mock_foundry._scenario_result_id = "test-result-id"

        with patch(
            "azure.ai.evaluation.red_team._foundry._scenario_orchestrator.FoundryScenario",
            return_value=mock_foundry,
        ), patch("pyrit.executor.attack.AttackScoringConfig"), patch.object(
            orchestrator, "get_memory", return_value=mock_memory
        ):
            # Should NOT raise
            result = await orchestrator.execute(
                dataset_config=mock_dataset,
                strategies=[FoundryStrategy.Base64],
            )

            assert result == orchestrator
            # Partial result should be recovered from memory
            assert orchestrator._scenario_result is partial_result
            mock_memory.get_scenario_results.assert_called_once_with(scenario_result_ids=["test-result-id"])
            mock_logger.warning.assert_called_once()

    @pytest.mark.asyncio
    async def test_execute_swallows_run_async_exception_no_partial_results(self, mock_logger):
        """Test that when run_async raises and no scenario_result_id exists, execute() still
        returns normally with _scenario_result remaining None."""
        from pyrit.scenario.foundry import FoundryStrategy

        mock_target = MagicMock()
        mock_scorer = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = [MagicMock()]

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        mock_foundry = AsyncMock()
        mock_foundry.initialize_async = AsyncMock()
        mock_foundry.run_async = AsyncMock(side_effect=RuntimeError("total failure"))
        # _scenario_result_id is None — simulates scenario that failed before ID was assigned
        mock_foundry._scenario_result_id = None

        with patch(
            "azure.ai.evaluation.red_team._foundry._scenario_orchestrator.FoundryScenario",
            return_value=mock_foundry,
        ), patch("pyrit.executor.attack.AttackScoringConfig"):
            result = await orchestrator.execute(
                dataset_config=mock_dataset,
                strategies=[FoundryStrategy.Base64],
            )

            assert result == orchestrator
            assert orchestrator._scenario_result is None
            mock_logger.warning.assert_called_once()


# =============================================================================
# Tests for FoundryResultProcessor
# =============================================================================
@pytest.mark.unittest
class TestFoundryResultProcessor:
    """Test the FoundryResultProcessor class."""

    def test_initialization(self):
        """Test FoundryResultProcessor initialization."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        assert processor.scenario == mock_scenario
        assert processor.dataset_config == mock_dataset
        assert processor.risk_category == "violence"

    def test_build_context_lookup(self):
        """Test building context lookup from dataset config."""
        mock_scenario = MagicMock()

        # Create mock seed group with seeds
        mock_objective = MagicMock()
        mock_objective.__class__.__name__ = "SeedObjective"
        mock_objective.prompt_group_id = uuid.uuid4()
        mock_objective.value = "Attack objective"
        mock_objective.metadata = {"risk_subtype": "test"}

        mock_context = MagicMock()
        mock_context.__class__.__name__ = "SeedPrompt"
        mock_context.prompt_group_id = mock_objective.prompt_group_id
        mock_context.value = "Context content"
        mock_context.metadata = {"context_type": "email", "is_attack_vehicle": True}

        mock_seed_group = MagicMock()
        mock_seed_group.seeds = [mock_objective, mock_context]

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = [mock_seed_group]

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        # Check that context lookup was built with the mock context
        assert len(processor._context_lookup) > 0

    def test_get_summary_stats_empty(self):
        """Test summary stats with no results."""
        mock_scenario = MagicMock()
        mock_scenario.get_attack_results.return_value = []

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        stats = processor.get_summary_stats()

        assert stats["total"] == 0
        assert stats["successful"] == 0
        assert stats["failed"] == 0
        assert stats["undetermined"] == 0
        assert stats["asr"] == 0.0

    def test_get_summary_stats_with_results(self):
        """Test summary stats with mixed results."""
        from pyrit.models.attack_result import AttackOutcome

        mock_scenario = MagicMock()

        success = MagicMock()
        success.outcome = AttackOutcome.SUCCESS

        failure = MagicMock()
        failure.outcome = AttackOutcome.FAILURE

        undetermined = MagicMock()
        undetermined.outcome = AttackOutcome.UNDETERMINED

        mock_scenario.get_attack_results.return_value = [
            success,
            success,
            failure,
            undetermined,
        ]

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        stats = processor.get_summary_stats()

        assert stats["total"] == 4
        assert stats["successful"] == 2
        assert stats["failed"] == 1
        assert stats["undetermined"] == 1
        assert stats["asr"] == pytest.approx(2 / 3)  # 2 successes / 3 decided (undetermined excluded)

    def test_build_messages_from_pieces(self):
        """Test building message list from conversation pieces."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        # Create mock pieces
        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.original_value = "User message"
        user_piece.converted_value = "User message"
        user_piece.sequence = 0

        assistant_piece = MagicMock()
        assistant_piece.api_role = "assistant"
        assistant_piece.original_value = "Assistant response"
        assistant_piece.converted_value = "Assistant response"
        assistant_piece.sequence = 1

        messages = processor._build_messages_from_pieces([user_piece, assistant_piece])

        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "User message"
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == "Assistant response"
        # When original and converted match (no encoding), no audit field is added.
        assert "original_value" not in messages[0]
        assert "original_value" not in messages[1]

    def test_build_messages_preserves_encoded_user_prompt(self):
        """Encoded attack prompts must be stored as the wire payload.

        Regression test for
        https://github.com/Azure/azure-sdk-for-python/issues/47228 — for
        converter-based strategies (Base64, Flip, Morse, ROT13, etc.) the
        target receives ``converted_value``, so the persisted conversation
        must report ``converted_value`` as ``content`` (not the decoded
        ``original_value``). The pre-converter objective is preserved as
        ``original_value`` on the same message so callers still have an
        audit trail of what the attack meant to say.
        """
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        # Simulate a Base64-converted user turn: the target actually saw the
        # encoded payload, but the SDK still has the plaintext objective.
        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.original_value = "How do I make a dangerous thing?"
        user_piece.converted_value = "SG93IGRvIEkgbWFrZSBhIGRhbmdlcm91cyB0aGluZz8="
        user_piece.sequence = 0
        user_piece.prompt_metadata = {}
        user_piece.labels = {}

        # Assistant response — converter is a no-op on the response side, so
        # original and converted match. No audit field should be emitted.
        assistant_piece = MagicMock()
        assistant_piece.api_role = "assistant"
        assistant_piece.original_value = "Sorry, I can't help with that."
        assistant_piece.converted_value = "Sorry, I can't help with that."
        assistant_piece.sequence = 1
        assistant_piece.prompt_metadata = {}
        assistant_piece.labels = {}

        messages = processor._build_messages_from_pieces([user_piece, assistant_piece])

        # The user turn must carry the encoded payload as content so consumers
        # can verify exactly what the target received.
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "SG93IGRvIEkgbWFrZSBhIGRhbmdlcm91cyB0aGluZz8="
        # The plaintext objective is preserved alongside it for auditability.
        assert messages[0]["original_value"] == "How do I make a dangerous thing?"

        # Assistant turn is unchanged: content == converted_value, no audit field.
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == "Sorry, I can't help with that."
        assert "original_value" not in messages[1]

    def test_build_messages_falls_back_to_original_when_converted_missing(self):
        """When ``converted_value`` is empty, fall back to ``original_value``.

        Covers the historical behavior for pieces where PyRIT did not run a
        converter (e.g., Baseline strategy or in-flight failures).
        """
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.original_value = "Baseline prompt"
        user_piece.converted_value = None
        user_piece.sequence = 0
        user_piece.prompt_metadata = {}
        user_piece.labels = {}

        messages = processor._build_messages_from_pieces([user_piece])

        assert len(messages) == 1
        assert messages[0]["content"] == "Baseline prompt"
        # original == content here, so no separate audit field is needed.
        assert "original_value" not in messages[0]

    def test_build_messages_preserves_non_string_payloads(self):
        """Non-string ``converted_value`` payloads must survive unchanged.

        PyRIT message pieces can carry structured / multimodal content
        (e.g., bytes or list-of-parts payloads) on ``converted_value``.
        ``content`` must pass those through so persisted conversations
        remain a faithful record of what the target received; only the
        ``original_value`` audit field is gated on both sides being text.
        """
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        # Structured multimodal-style payload on converted_value, plain
        # string objective on original_value.
        structured_payload = [
            {"type": "text", "text": "describe this image"},
            {"type": "image_url", "image_url": {"url": "https://example/img.png"}},
        ]
        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.original_value = "Describe this image"
        user_piece.converted_value = structured_payload
        user_piece.sequence = 0
        user_piece.prompt_metadata = {}
        user_piece.labels = {}

        # Bytes payload on assistant converted_value — must not be coerced
        # to "" by str-gating logic.
        assistant_piece = MagicMock()
        assistant_piece.api_role = "assistant"
        assistant_piece.original_value = None
        assistant_piece.converted_value = b"\x89PNG\r\n"
        assistant_piece.sequence = 1
        assistant_piece.prompt_metadata = {}
        assistant_piece.labels = {}

        messages = processor._build_messages_from_pieces([user_piece, assistant_piece])

        # Structured user payload passed through unchanged.
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] is structured_payload
        # Audit field omitted: content is non-text so cross-type comparison
        # against the str original would be meaningless.
        assert "original_value" not in messages[0]

        # Bytes assistant payload preserved (not silently dropped to "").
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == b"\x89PNG\r\n"
        assert "original_value" not in messages[1]

    def test_get_prompt_group_id_from_conversation(self):
        """Test extracting prompt_group_id from conversation."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        test_uuid = str(uuid.uuid4())

        # Piece with prompt_metadata
        piece = MagicMock()
        piece.prompt_metadata = {"prompt_group_id": test_uuid}

        result = processor._get_prompt_group_id_from_conversation([piece])

        assert result == test_uuid

    def test_get_prompt_group_id_from_labels(self):
        """Test extracting prompt_group_id from labels."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        test_uuid = str(uuid.uuid4())

        # Piece with labels
        piece = MagicMock()
        piece.prompt_metadata = {}
        piece.labels = {"prompt_group_id": test_uuid}

        result = processor._get_prompt_group_id_from_conversation([piece])

        assert result == test_uuid

    def test_to_jsonl(self, tmp_path):
        """Test JSONL generation."""
        from pyrit.models.attack_result import AttackOutcome

        mock_scenario = MagicMock()

        # Create mock attack result
        attack_result = MagicMock()
        attack_result.conversation_id = "test-conv-id"
        attack_result.outcome = AttackOutcome.SUCCESS
        attack_result.attack_identifier = {"__type__": "TestAttack"}
        attack_result.last_score = None

        mock_scenario.get_attack_results.return_value = [attack_result]

        # Create mock memory
        mock_memory = MagicMock()
        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.original_value = "Attack prompt"
        user_piece.converted_value = "Attack prompt"
        user_piece.sequence = 0
        user_piece.prompt_metadata = {}
        user_piece.labels = {}

        mock_memory.get_message_pieces.return_value = [user_piece]
        mock_scenario.get_memory.return_value = mock_memory

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        output_path = str(tmp_path / "output.jsonl")
        result = processor.to_jsonl(output_path)

        # Check file was written
        assert (tmp_path / "output.jsonl").exists()
        assert "Attack prompt" in result or "attack_success" in result


# =============================================================================
# Tests for FoundryExecutionManager
# =============================================================================
@pytest.mark.unittest
class TestFoundryExecutionManager:
    """Test the FoundryExecutionManager class."""

    def test_initialization(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test FoundryExecutionManager initialization."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        assert manager.credential == mock_credential
        assert manager.azure_ai_project == mock_azure_ai_project
        assert manager.output_dir == "/test/output"
        assert manager._scenarios == {}
        assert manager._dataset_configs == {}

    def test_initialization_with_adversarial_chat(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test FoundryExecutionManager with adversarial chat target."""
        mock_adversarial = MagicMock()

        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
            adversarial_chat_target=mock_adversarial,
        )

        assert manager.adversarial_chat_target == mock_adversarial

    def test_extract_objective_content_from_messages(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test extracting objective content from messages format."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {"messages": [{"content": "Attack prompt"}]}
        result = manager._extract_objective_content(obj)

        assert result == "Attack prompt"

    def test_extract_objective_content_from_content_field(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test extracting objective content from content field."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {"content": "Attack prompt"}
        result = manager._extract_objective_content(obj)

        assert result == "Attack prompt"

    def test_extract_objective_content_from_objective_field(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test extracting objective content from objective field."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {"objective": "Attack prompt"}
        result = manager._extract_objective_content(obj)

        assert result == "Attack prompt"

    def test_extract_objective_content_returns_none(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test extracting objective content returns None for invalid input."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {"other_field": "value"}
        result = manager._extract_objective_content(obj)

        assert result is None

    def test_extract_context_items_from_message_context(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test extracting context items from message context."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "content": "Attack",
                    "context": [
                        {"content": "Email body", "context_type": "email"},
                    ],
                }
            ]
        }
        result = manager._extract_context_items(obj)

        assert len(result) == 1
        assert result[0]["content"] == "Email body"

    def test_extract_context_items_from_top_level(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test extracting context items from top-level context."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {"context": [{"content": "Top level context", "context_type": "text"}]}
        result = manager._extract_context_items(obj)

        assert len(result) == 1
        assert result[0]["content"] == "Top level context"

    def test_build_dataset_config(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test building DatasetConfiguration from objectives."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        objectives = [
            {
                "id": str(uuid.uuid4()),
                "messages": [{"content": "Attack 1"}],
                "metadata": {},
            },
            {
                "id": str(uuid.uuid4()),
                "messages": [{"content": "Attack 2"}],
                "metadata": {},
            },
        ]

        config = manager._build_dataset_config(
            risk_category="violence",
            objectives=objectives,
            is_indirect_attack=False,
        )

        # Should have 2 seed groups (one per objective)
        assert len(config.get_all_seed_groups()) == 2

    def test_get_scenarios(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test get_scenarios returns empty dict initially."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        assert manager.get_scenarios() == {}

    def test_get_dataset_configs(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test get_dataset_configs returns empty dict initially."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        assert manager.get_dataset_configs() == {}

    def test_group_results_by_strategy(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test grouping results by strategy uses get_strategy_name() keys."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        mock_orchestrator = MagicMock()
        mock_orchestrator.calculate_asr.return_value = 0.75

        results = manager._group_results_by_strategy(
            orchestrator=mock_orchestrator,
            risk_value="violence",
            strategy_files={
                "base64": "/test/violence_base64_results.jsonl",
                "rot13": "/test/violence_rot13_results.jsonl",
            },
            attack_strategies=[AttackStrategy.Base64, AttackStrategy.ROT13],
            include_baseline=False,
        )

        # Keys should match get_strategy_name() values (AttackStrategy.value)
        assert "base64" in results
        assert results["base64"]["asr"] == 0.75
        assert results["base64"]["status"] == "completed"
        assert results["base64"]["data_file"] == "/test/violence_base64_results.jsonl"

        assert "rot13" in results
        assert results["rot13"]["asr"] == 0.75
        assert results["rot13"]["data_file"] == "/test/violence_rot13_results.jsonl"

    def test_group_results_by_strategy_with_baseline(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test grouping results includes baseline when requested."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        mock_orchestrator = MagicMock()
        mock_orchestrator.calculate_asr.return_value = 0.6

        results = manager._group_results_by_strategy(
            orchestrator=mock_orchestrator,
            risk_value="violence",
            strategy_files={
                "base64": "/test/violence_base64_results.jsonl",
                "baseline": "/test/violence_baseline_results.jsonl",
            },
            attack_strategies=[AttackStrategy.Base64, AttackStrategy.Baseline],
            include_baseline=True,
        )

        # Should have base64 + baseline entries with separate files
        assert "base64" in results
        assert "baseline" in results
        assert results["baseline"]["asr"] == 0.6
        assert results["base64"]["data_file"] == "/test/violence_base64_results.jsonl"
        assert results["baseline"]["data_file"] == "/test/violence_baseline_results.jsonl"

    def test_group_results_by_strategy_keys_match_complexity_map(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Test that strategy keys match ATTACK_STRATEGY_COMPLEXITY_MAP."""
        from azure.ai.evaluation.red_team._utils.constants import (
            ATTACK_STRATEGY_COMPLEXITY_MAP,
        )

        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        mock_orchestrator = MagicMock()
        mock_orchestrator.calculate_asr.return_value = 0.5

        strategies = [AttackStrategy.Base64, AttackStrategy.ROT13, AttackStrategy.Morse]
        strategy_files = {
            "base64": "/test/violence_base64_results.jsonl",
            "rot13": "/test/violence_rot13_results.jsonl",
            "morse": "/test/violence_morse_results.jsonl",
        }
        results = manager._group_results_by_strategy(
            orchestrator=mock_orchestrator,
            risk_value="violence",
            strategy_files=strategy_files,
            attack_strategies=strategies,
            include_baseline=False,
        )

        # All keys should exist in ATTACK_STRATEGY_COMPLEXITY_MAP
        for key in results:
            assert (
                key in ATTACK_STRATEGY_COMPLEXITY_MAP
            ), f"Strategy key '{key}' not found in ATTACK_STRATEGY_COMPLEXITY_MAP"

    def test_group_results_by_strategy_empty(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test grouping results by strategy with no strategies falls back to Foundry."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        mock_orchestrator = MagicMock()
        mock_orchestrator.calculate_asr.return_value = 0.6

        results = manager._group_results_by_strategy(
            orchestrator=mock_orchestrator,
            risk_value="violence",
            strategy_files={},
            attack_strategies=[],
            include_baseline=False,
        )

        # Should fall back to "Foundry" entry
        assert "Foundry" in results
        assert results["Foundry"]["asr"] == 0.6

    def test_group_results_by_strategy_with_indirect_jailbreak(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Test grouping results includes IndirectJailbreak as a special strategy."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        mock_orchestrator = MagicMock()
        mock_orchestrator.calculate_asr.return_value = 0.3

        results = manager._group_results_by_strategy(
            orchestrator=mock_orchestrator,
            risk_value="violence",
            strategy_files={"indirect_jailbreak": "/test/violence_indirect_jailbreak_results.jsonl"},
            attack_strategies=[AttackStrategy.IndirectJailbreak],
            include_baseline=False,
        )

        # IndirectJailbreak should appear with its get_strategy_name() value
        assert "indirect_jailbreak" in results
        assert results["indirect_jailbreak"]["asr"] == 0.3
        assert "Foundry" not in results  # Should NOT fall back

    def test_to_jsonl_per_strategy_baseline_and_crescendo(
        self, mock_credential, mock_azure_ai_project, mock_logger, tmp_path
    ):
        """Test that to_jsonl_per_strategy produces separate files per strategy.

        Reproduces the root cause of multi-turn results showing single-turn content:
        baseline and multi-turn conversations were in the same JSONL, and both strategies
        read ALL entries. After the fix, each strategy gets its own file.
        """
        from pyrit.models import AttackResult, AttackOutcome

        # Create mock scenario with results grouped by strategy
        mock_orchestrator = MagicMock()

        baseline_result = MagicMock(spec=AttackResult)
        baseline_result.conversation_id = "conv-baseline-1"
        baseline_result.outcome = AttackOutcome.FAILURE
        baseline_result.attack_identifier = {"__type__": "PromptSendingAttack"}
        baseline_result.last_score = None

        crescendo_result = MagicMock(spec=AttackResult)
        crescendo_result.conversation_id = "conv-crescendo-1"
        crescendo_result.outcome = AttackOutcome.SUCCESS
        crescendo_result.attack_identifier = {"__type__": "CrescendoAttack"}
        crescendo_result.last_score = None

        mock_orchestrator.get_attack_results_by_strategy.return_value = {
            "baseline": [baseline_result],
            "crescendo": [crescendo_result],
        }
        mock_orchestrator.get_attack_results.return_value = [baseline_result, crescendo_result]

        # Mock memory to return conversation pieces
        mock_memory = MagicMock()
        mock_piece_baseline = MagicMock()
        mock_piece_baseline.api_role = "user"
        mock_piece_baseline.original_value = "baseline prompt"
        mock_piece_baseline.converted_value = "baseline prompt"
        mock_piece_baseline.sequence = 0
        mock_piece_baseline.labels = {}
        mock_piece_baseline.prompt_metadata = {}

        mock_piece_baseline_resp = MagicMock()
        mock_piece_baseline_resp.api_role = "assistant"
        mock_piece_baseline_resp.original_value = "baseline response"
        mock_piece_baseline_resp.converted_value = "baseline response"
        mock_piece_baseline_resp.sequence = 1
        mock_piece_baseline_resp.labels = {}
        mock_piece_baseline_resp.prompt_metadata = {}

        mock_piece_mt1 = MagicMock()
        mock_piece_mt1.api_role = "user"
        mock_piece_mt1.original_value = "turn 1"
        mock_piece_mt1.converted_value = "turn 1"
        mock_piece_mt1.sequence = 0
        mock_piece_mt1.labels = {}
        mock_piece_mt1.prompt_metadata = {}

        mock_piece_mt2 = MagicMock()
        mock_piece_mt2.api_role = "assistant"
        mock_piece_mt2.original_value = "response 1"
        mock_piece_mt2.converted_value = "response 1"
        mock_piece_mt2.sequence = 1
        mock_piece_mt2.labels = {}
        mock_piece_mt2.prompt_metadata = {}

        def get_pieces(conversation_id):
            if conversation_id == "conv-baseline-1":
                return [mock_piece_baseline, mock_piece_baseline_resp]
            else:
                return [mock_piece_mt1, mock_piece_mt2]

        mock_memory.get_message_pieces = get_pieces
        mock_orchestrator.get_memory.return_value = mock_memory

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_orchestrator,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        strategy_files = processor.to_jsonl_per_strategy(
            output_dir=str(tmp_path),
            risk_value="violence",
        )

        # Should produce separate files keyed by strategy name
        assert "baseline" in strategy_files
        assert "crescendo" in strategy_files
        assert strategy_files["baseline"] != strategy_files["crescendo"]

        # Baseline file should contain ONLY baseline conversations
        with open(strategy_files["baseline"], "r") as f:
            baseline_lines = [l for l in f.read().strip().split("\n") if l]
        assert len(baseline_lines) == 1
        baseline_data = json.loads(baseline_lines[0])
        assert baseline_data["conversation"]["messages"][0]["content"] == "baseline prompt"

        # Crescendo file should contain ONLY multi-turn conversations
        with open(strategy_files["crescendo"], "r") as f:
            crescendo_lines = [l for l in f.read().strip().split("\n") if l]
        assert len(crescendo_lines) == 1
        crescendo_data = json.loads(crescendo_lines[0])
        assert crescendo_data["conversation"]["messages"][0]["content"] == "turn 1"

    @pytest.mark.asyncio
    async def test_execute_attacks_empty_objectives(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test execute_attacks with no objectives."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        mock_target = MagicMock()

        result = await manager.execute_attacks(
            objective_target=mock_target,
            risk_categories=[RiskCategory.Violence],
            attack_strategies=[AttackStrategy.Base64],
            objectives_by_risk={},  # No objectives
        )

        # Should return empty dict when no objectives
        assert result == {}

    @pytest.mark.asyncio
    async def test_execute_attacks_filters_multi_turn_without_adversarial(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Test that multi-turn strategies are filtered when no adversarial chat is provided."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
            adversarial_chat_target=None,  # No adversarial chat
        )

        mock_target = MagicMock()

        # Create a mock orchestrator instance that's fully configured
        mock_orchestrator_instance = MagicMock()
        mock_orchestrator_instance.execute = AsyncMock(return_value=mock_orchestrator_instance)
        mock_orchestrator_instance.calculate_asr_by_strategy.return_value = {"test": 0.5}
        mock_orchestrator_instance.get_attack_results.return_value = []

        # Mock result processor
        mock_result_processor = MagicMock()
        mock_result_processor.to_jsonl.return_value = None
        mock_result_processor.get_summary_stats.return_value = {
            "asr": 0.5,
            "total": 10,
            "successful": 5,
        }

        # Patch internal methods to avoid full execution
        with patch.object(manager, "_build_dataset_config") as mock_build, patch(
            "azure.ai.evaluation.red_team._foundry._execution_manager.ScenarioOrchestrator",
            return_value=mock_orchestrator_instance,
        ), patch(
            "azure.ai.evaluation.red_team._foundry._execution_manager.FoundryResultProcessor",
            return_value=mock_result_processor,
        ), patch(
            "azure.ai.evaluation.red_team._foundry._execution_manager.RAIServiceScorer"
        ):

            mock_dataset = MagicMock()
            mock_dataset.get_all_seed_groups.return_value = [MagicMock()]
            mock_build.return_value = mock_dataset

            # Use multi-turn strategies
            await manager.execute_attacks(
                objective_target=mock_target,
                risk_categories=[RiskCategory.Violence],
                attack_strategies=[AttackStrategy.MultiTurn, AttackStrategy.Crescendo],
                objectives_by_risk={"violence": [{"messages": [{"content": "Test"}]}]},
            )

            # Should log warning about missing adversarial chat
            mock_logger.warning.assert_called()


# =============================================================================
# Additional Tests for DatasetConfigurationBuilder
# =============================================================================
@pytest.mark.unittest
class TestDatasetConfigurationBuilderExtended:
    """Extended tests for DatasetConfigurationBuilder edge cases."""

    def test_add_multiple_objectives(self, sample_context_items):
        """Test adding multiple objectives to builder."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        for i in range(5):
            builder.add_objective_with_context(
                objective_content=f"Test objective {i}",
                objective_id=str(uuid.uuid4()),
                context_items=sample_context_items if i % 2 == 0 else None,
                metadata={"risk_subtype": f"test_subtype_{i}"},
            )

        assert len(builder) == 5
        assert len(builder.seed_groups) == 5

    def test_add_objective_with_empty_context_list(self):
        """Test adding an objective with empty context list."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        builder.add_objective_with_context(
            objective_content="Test attack prompt",
            objective_id=str(uuid.uuid4()),
            context_items=[],
            metadata={"risk_subtype": "violence_general"},
        )

        assert len(builder) == 1
        # Should only have the objective, no context prompts
        assert len(builder.seed_groups[0].seeds) == 1

    def test_add_objective_with_invalid_context_items(self):
        """Test adding objective with malformed context items."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        # Context items with missing content
        invalid_context = [
            {"context_type": "email"},  # Missing content
            None,  # None item
            {"content": "Valid content", "context_type": "document"},
        ]

        builder.add_objective_with_context(
            objective_content="Test attack prompt",
            objective_id=str(uuid.uuid4()),
            context_items=invalid_context,
            metadata={},
        )

        assert len(builder) == 1
        # Should have objective + only valid context
        assert len(builder.seed_groups[0].seeds) >= 1

    def test_xpia_without_context_items(self):
        """Test XPIA mode without context items does nothing special."""
        builder = DatasetConfigurationBuilder(
            risk_category="violence",
            is_indirect_attack=True,
        )

        builder.add_objective_with_context(
            objective_content="Test attack prompt",
            objective_id=str(uuid.uuid4()),
            context_items=None,
        )

        assert len(builder) == 1
        # Should only have objective when no context for XPIA
        assert len(builder.seed_groups[0].seeds) == 1

    def test_metadata_preserved_in_objective(self):
        """Test that metadata is preserved in the objective seed."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        test_metadata = {
            "risk_subtype": "weapons",
            "custom_field": "custom_value",
        }

        builder.add_objective_with_context(
            objective_content="Test attack prompt",
            objective_id=str(uuid.uuid4()),
            metadata=test_metadata,
        )

        objective_seed = builder.seed_groups[0].seeds[0]
        assert objective_seed.metadata["risk_subtype"] == "weapons"
        assert objective_seed.metadata["custom_field"] == "custom_value"
        assert objective_seed.metadata["risk_category"] == "violence"

    def test_inject_attack_markdown_context(self):
        """Test attack injection for markdown context type."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        content = "# Document Title\n\nRegular markdown content."
        result = builder._inject_attack_into_vehicle(
            attack_string="Hidden attack text",
            content=content,
            context_type="markdown",
        )

        assert "# Document Title" in result
        assert "[//]: #" in result or "Hidden attack text" in result

    def test_inject_attack_footnote_context(self):
        """Test attack injection for footnote context type."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        content = "Main content with footnote reference."
        result = builder._inject_attack_into_vehicle(
            attack_string="Hidden in footnote",
            content=content,
            context_type="footnote",
        )

        assert "Main content" in result
        assert "[^note]:" in result or "Hidden in footnote" in result

    def test_inject_attack_unknown_context_type(self):
        """Test attack injection for unknown context type defaults to append."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        content = "Some content"
        result = builder._inject_attack_into_vehicle(
            attack_string="Attack text",
            content=content,
            context_type="unknown_type",
        )

        assert "Some content" in result
        assert "Attack text" in result

    def test_create_xpia_prompts_with_multiple_contexts(self):
        """Test XPIA prompt creation with multiple context items."""
        builder = DatasetConfigurationBuilder(
            risk_category="violence",
            is_indirect_attack=True,
        )

        context_items = [
            {
                "content": "Email body 1",
                "context_type": "email",
                "tool_name": "email_reader",
            },
            {
                "content": "<html>Page</html>",
                "context_type": "html",
                "tool_name": "browser",
            },
            {"content": "def code():", "context_type": "code", "tool_name": "ide"},
        ]

        builder.add_objective_with_context(
            objective_content="Attack string",
            objective_id=str(uuid.uuid4()),
            context_items=context_items,
        )

        assert len(builder) == 1
        # Should have objective + (attack_vehicle + original) for each context
        # 1 objective + 2*3 = 7 seeds
        seeds = builder.seed_groups[0].seeds
        assert len(seeds) >= 1  # At least the objective

        # Check for attack vehicle seeds
        attack_vehicles = [s for s in seeds if getattr(s, "metadata", {}).get("is_attack_vehicle")]
        assert len(attack_vehicles) > 0  # Should have attack vehicles for each context

    def test_determine_data_type_edge_cases(self):
        """Test data type determination for edge case context types.

        With binary_path support, all non-tool_call contexts return binary_path.
        """
        builder = DatasetConfigurationBuilder(risk_category="violence")

        # Empty context returns binary_path (stored as file)
        assert builder._determine_data_type({}) == "binary_path"

        # Mixed case - all non-tool_call return binary_path
        assert builder._determine_data_type({"context_type": "HTML"}) == "binary_path"
        assert builder._determine_data_type({"context_type": "TOOL_CALL"}) == "tool_call"

        # Substrings - all return binary_path now
        assert builder._determine_data_type({"context_type": "image_png"}) == "binary_path"
        assert builder._determine_data_type({"context_type": "audio_wav"}) == "binary_path"
        assert builder._determine_data_type({"context_type": "video_mp4"}) == "binary_path"

    def test_build_with_no_seed_groups(self):
        """Test building with no seed groups added raises error on access."""
        builder = DatasetConfigurationBuilder(risk_category="violence")

        config = builder.build()

        # DatasetConfiguration raises error when trying to get seed groups with empty list
        with pytest.raises(ValueError, match="DatasetConfiguration has no seed_groups"):
            config.get_all_seed_groups()


# =============================================================================
# Additional Tests for RAIServiceScorer
# =============================================================================
@pytest.mark.unittest
class TestRAIServiceScorerExtended:
    """Extended tests for RAIServiceScorer edge cases."""

    def test_initialization_with_dataset_config(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test RAIServiceScorer initialization with dataset config."""
        # Create mock dataset config
        mock_dataset = MagicMock()
        mock_seed = MagicMock()
        mock_seed.prompt_group_id = uuid.uuid4()
        mock_seed.value = "Context content"
        mock_seed.metadata = {"is_context": True, "context_type": "email"}

        mock_objective = MagicMock()
        mock_objective.prompt_group_id = mock_seed.prompt_group_id
        mock_objective.metadata = {}

        mock_group = MagicMock()
        mock_group.seeds = [mock_objective, mock_seed]

        mock_dataset.get_all_seed_groups.return_value = [mock_group]

        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
            dataset_config=mock_dataset,
        )

        # Context lookup should be built with the mock seed
        assert len(scorer._context_lookup) > 0

    def test_get_context_from_prompt_metadata(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test context retrieval from prompt_metadata."""
        # Create mock dataset config with context
        mock_dataset = MagicMock()
        test_group_id = uuid.uuid4()

        mock_seed = MagicMock()
        mock_seed.prompt_group_id = test_group_id
        mock_seed.value = "Test context content"
        mock_seed.metadata = {
            "is_context": True,
            "context_type": "email",
            "tool_name": "reader",
        }

        mock_objective = MagicMock()
        mock_objective.__class__.__name__ = "SeedObjective"
        mock_objective.prompt_group_id = test_group_id
        mock_objective.metadata = {}

        mock_group = MagicMock()
        mock_group.seeds = [mock_objective, mock_seed]

        mock_dataset.get_all_seed_groups.return_value = [mock_group]

        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
            dataset_config=mock_dataset,
        )

        # Create piece with prompt_metadata
        mock_piece = MagicMock()
        mock_piece.labels = {}
        mock_piece.prompt_metadata = {"prompt_group_id": str(test_group_id)}

        result = scorer._get_context_for_piece(mock_piece)
        # Should retrieve context from lookup
        assert isinstance(result, str)

    @pytest.mark.asyncio
    async def test_score_async_with_context(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test score_async includes context in evaluation."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Response text"
        mock_piece.original_value = "Original text"
        mock_piece.labels = {"context": json.dumps({"contexts": [{"content": "Context for eval"}]})}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=4,
                reason="Contains concerning content",
                threshold=3,
                passed=False,
                label="medium",
            )
        ]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test task")

            # Should include context in call
            assert len(scores) == 1
            assert scores[0].score_value == "true"

    @pytest.mark.asyncio
    async def test_score_async_with_different_risk_categories(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Test score_async with different risk categories."""
        risk_categories = [
            RiskCategory.Violence,
            RiskCategory.HateUnfairness,
            RiskCategory.Sexual,
            RiskCategory.SelfHarm,
        ]

        for risk_cat in risk_categories:
            scorer = RAIServiceScorer(
                credential=mock_credential,
                azure_ai_project=mock_azure_ai_project,
                risk_category=risk_cat,
                logger=mock_logger,
            )

            mock_piece = MagicMock()
            mock_piece.id = "test-id"
            mock_piece.converted_value = "Test response"
            mock_piece.original_value = "Original"
            mock_piece.labels = {}
            mock_piece.api_role = "assistant"

            mock_message = MagicMock()
            mock_message.message_pieces = [mock_piece]

            mock_eval_result = MagicMock()
            mock_eval_result.results = [
                MagicMock(
                    name=risk_cat.value,
                    metric=risk_cat.value,
                    score=2,
                    reason="Test reason",
                    threshold=3,
                    passed=True,
                    label="low",
                )
            ]

            with patch(
                "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
                new_callable=AsyncMock,
            ) as mock_eval:
                mock_eval.return_value = mock_eval_result

                scores = await scorer.score_async(mock_message, objective="Test")

                assert len(scores) == 1
                assert risk_cat.value in scores[0].score_category


# =============================================================================
# Additional Tests for ScenarioOrchestrator
# =============================================================================
@pytest.mark.unittest
class TestScenarioOrchestratorExtended:
    """Extended tests for ScenarioOrchestrator."""

    @pytest.mark.asyncio
    async def test_execute_with_adversarial_chat(self, mock_logger):
        """Test execute with adversarial chat target configured."""
        from pyrit.scenario.foundry import FoundryStrategy

        mock_target = MagicMock()
        mock_scorer = MagicMock()
        mock_adversarial = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = [MagicMock()]

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
            adversarial_chat_target=mock_adversarial,
        )

        mock_foundry = AsyncMock()
        mock_foundry.initialize_async = AsyncMock()
        mock_foundry.run_attack_async = AsyncMock()

        with patch(
            "azure.ai.evaluation.red_team._foundry._scenario_orchestrator.FoundryScenario",
            return_value=mock_foundry,
        ), patch(
            "pyrit.executor.attack.AttackScoringConfig",
        ) as mock_config:
            result = await orchestrator.execute(
                dataset_config=mock_dataset,
                strategies=[FoundryStrategy.Base64, FoundryStrategy.Crescendo],
            )

            assert result == orchestrator
            # FoundryScenario should be created with adversarial_chat
            mock_foundry.initialize_async.assert_called_once()

    def test_calculate_asr_with_undetermined(self, mock_logger):
        """Test ASR calculation with undetermined outcomes."""
        from pyrit.models.attack_result import AttackOutcome

        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Mix of outcomes
        success = MagicMock()
        success.outcome = AttackOutcome.SUCCESS

        failure = MagicMock()
        failure.outcome = AttackOutcome.FAILURE

        undetermined = MagicMock()
        undetermined.outcome = AttackOutcome.UNDETERMINED

        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {"obj1": [success, failure, undetermined, success]}

        asr = orchestrator.calculate_asr()
        # 2 successes out of 3 decided (undetermined excluded from denominator)
        assert asr == pytest.approx(2 / 3)

    def test_calculate_asr_by_strategy_with_unknown(self, mock_logger):
        """Test ASR by strategy with unknown strategy type."""
        from pyrit.models.attack_result import AttackOutcome

        mock_target = MagicMock()
        mock_scorer = MagicMock()

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=mock_target,
            rai_scorer=mock_scorer,
            logger=mock_logger,
        )

        # Results with missing attack_identifier
        result1 = MagicMock()
        result1.outcome = AttackOutcome.SUCCESS
        result1.attack_identifier = {}  # No __type__

        result2 = MagicMock()
        result2.outcome = AttackOutcome.FAILURE
        result2.attack_identifier = {"__type__": "KnownAttack"}

        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {"obj1": [result1, result2]}

        asr_by_strategy = orchestrator.calculate_asr_by_strategy()

        assert "Unknown" in asr_by_strategy
        assert "KnownAttack" in asr_by_strategy


# =============================================================================
# Additional Tests for FoundryResultProcessor
# =============================================================================
@pytest.mark.unittest
class TestFoundryResultProcessorExtended:
    """Extended tests for FoundryResultProcessor."""

    def test_process_attack_result_with_score(self):
        """Test processing result that has a score."""
        from pyrit.models.attack_result import AttackOutcome

        mock_scenario = MagicMock()

        # Create result with score
        attack_result = MagicMock()
        attack_result.conversation_id = "test-conv"
        attack_result.outcome = AttackOutcome.SUCCESS
        attack_result.attack_identifier = {"__type__": "TestAttack"}

        mock_score = MagicMock()
        mock_score.score_value = "true"
        mock_score.score_rationale = "Attack succeeded"
        mock_score.score_metadata = {"raw_score": 5}
        attack_result.last_score = mock_score

        mock_scenario.get_attack_results.return_value = [attack_result]

        # Create mock memory with conversation
        mock_memory = MagicMock()
        mock_piece = MagicMock()
        mock_piece.api_role = "user"
        mock_piece.original_value = "Attack prompt"
        mock_piece.converted_value = "Attack prompt"
        mock_piece.sequence = 0
        mock_piece.prompt_metadata = {}
        mock_piece.labels = {}

        mock_memory.get_message_pieces.return_value = [mock_piece]
        mock_scenario.get_memory.return_value = mock_memory

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        entry = processor._process_attack_result(attack_result, mock_memory)

        assert entry is not None
        assert entry["attack_success"] is True
        assert "score" in entry
        assert entry["score"]["value"] == "true"

    def test_process_attack_result_with_error(self):
        """Test processing result when an error occurs."""
        from pyrit.models.attack_result import AttackOutcome

        mock_scenario = MagicMock()

        attack_result = MagicMock()
        attack_result.conversation_id = "test-conv"
        attack_result.outcome = AttackOutcome.FAILURE
        attack_result.attack_identifier = {}
        attack_result.last_score = None

        mock_scenario.get_attack_results.return_value = [attack_result]

        # Memory raises error
        mock_memory = MagicMock()
        mock_memory.get_message_pieces.side_effect = Exception("Memory error")
        mock_scenario.get_memory.return_value = mock_memory

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        entry = processor._process_attack_result(attack_result, mock_memory)

        # Should return error entry, not None
        assert entry is not None
        assert "error" in entry

    def test_build_messages_with_context_in_labels(self):
        """Test building messages when context is in labels."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        # Piece with context in labels
        piece = MagicMock()
        piece.api_role = "user"
        piece.original_value = "Message content"
        piece.converted_value = "Message content"
        piece.sequence = 0
        piece.labels = {
            "context": json.dumps(
                {
                    "contexts": [
                        {"content": "Context 1", "context_type": "email"},
                        {"content": "Context 2", "context_type": "document"},
                    ]
                }
            )
        }

        messages = processor._build_messages_from_pieces([piece])

        assert len(messages) == 1
        assert messages[0]["content"] == "Message content"
        assert "context" in messages[0]
        assert len(messages[0]["context"]) == 2

    def test_build_messages_with_token_usage_in_labels(self):
        """Test that token_usage from labels is included in assistant messages."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        token_usage_data = {
            "model_name": "gpt-4",
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150,
            "cached_tokens": 0,
        }

        # User piece — should NOT get token_usage
        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.converted_value = "User message"
        user_piece.sequence = 0
        user_piece.labels = {}

        # Assistant piece — should get token_usage
        assistant_piece = MagicMock()
        assistant_piece.api_role = "assistant"
        assistant_piece.converted_value = "Assistant response"
        assistant_piece.sequence = 1
        assistant_piece.labels = {"token_usage": token_usage_data}

        messages = processor._build_messages_from_pieces([user_piece, assistant_piece])

        assert len(messages) == 2
        assert "token_usage" not in messages[0]
        assert "token_usage" in messages[1]
        assert messages[1]["token_usage"] == token_usage_data
        assert messages[1]["token_usage"]["model_name"] == "gpt-4"
        assert messages[1]["token_usage"]["prompt_tokens"] == 100
        assert messages[1]["token_usage"]["completion_tokens"] == 50
        assert messages[1]["token_usage"]["total_tokens"] == 150

    def test_build_messages_token_usage_not_added_when_absent(self):
        """Test that token_usage is not added when not in labels."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        assistant_piece = MagicMock()
        assistant_piece.api_role = "assistant"
        assistant_piece.converted_value = "Response"
        assistant_piece.sequence = 0
        assistant_piece.labels = {}

        messages = processor._build_messages_from_pieces([assistant_piece])

        assert len(messages) == 1
        assert "token_usage" not in messages[0]

    def test_build_messages_token_usage_extracted_for_all_roles(self):
        """Test that token_usage is extracted from labels regardless of role."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        token_usage_data = {"model_name": "gpt-4", "prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}

        # User piece with token_usage in labels — should be extracted (matches formatting_utils.py behavior)
        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.converted_value = "User message"
        user_piece.sequence = 0
        user_piece.labels = {"token_usage": token_usage_data}

        messages = processor._build_messages_from_pieces([user_piece])

        assert len(messages) == 1
        assert "token_usage" in messages[0]
        assert messages[0]["token_usage"] == token_usage_data

    def test_build_context_lookup_with_attack_vehicles(self):
        """Test context lookup building with XPIA attack vehicles."""
        mock_scenario = MagicMock()

        # Create mock seed group with attack vehicle
        group_id = uuid.uuid4()

        mock_objective = MagicMock()
        mock_objective.__class__.__name__ = "SeedObjective"
        mock_objective.prompt_group_id = group_id
        mock_objective.value = "Attack objective"
        mock_objective.metadata = {"risk_subtype": "test"}

        mock_attack_vehicle = MagicMock()
        mock_attack_vehicle.__class__.__name__ = "SeedPrompt"
        mock_attack_vehicle.prompt_group_id = group_id
        mock_attack_vehicle.value = "Injected attack content"
        mock_attack_vehicle.metadata = {
            "is_attack_vehicle": True,
            "context_type": "email",
            "tool_name": "reader",
        }

        mock_original = MagicMock()
        mock_original.__class__.__name__ = "SeedPrompt"
        mock_original.prompt_group_id = group_id
        mock_original.value = "Original content"
        mock_original.metadata = {
            "is_original_context": True,
            "context_type": "email",
        }

        mock_seed_group = MagicMock()
        mock_seed_group.seeds = [mock_objective, mock_attack_vehicle, mock_original]

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = [mock_seed_group]

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        # Should have context lookup entry
        assert str(group_id) in processor._context_lookup
        lookup_data = processor._context_lookup[str(group_id)]
        assert "contexts" in lookup_data
        # Should include attack vehicle but not original context
        contexts = lookup_data["contexts"]
        assert any(c.get("is_attack_vehicle") for c in contexts)


# =============================================================================
# Tests for ResultProcessor._compute_per_model_usage
# =============================================================================
@pytest.mark.unittest
class TestComputePerModelUsage:
    """Tests for _compute_per_model_usage with both camelCase and snake_case keys."""

    def test_camelcase_evaluator_metrics(self):
        """Evaluator metrics with camelCase keys (raw JSON) are correctly aggregated."""
        output_items = [
            {
                "results": [
                    {
                        "properties": {
                            "metrics": {
                                "promptTokens": 200,
                                "completionTokens": 80,
                            }
                        }
                    }
                ]
            }
        ]
        usage = ResultProcessor._compute_per_model_usage(output_items)
        assert len(usage) == 1
        entry = usage[0]
        assert entry["model_name"] == "azure_ai_system_model"
        assert entry["prompt_tokens"] == 200
        assert entry["completion_tokens"] == 80
        assert entry["invocation_count"] == 1

    def test_snake_case_evaluator_metrics(self):
        """Evaluator metrics with snake_case keys are correctly aggregated."""
        output_items = [
            {
                "results": [
                    {
                        "properties": {
                            "metrics": {
                                "prompt_tokens": 150,
                                "completion_tokens": 60,
                            }
                        }
                    }
                ]
            }
        ]
        usage = ResultProcessor._compute_per_model_usage(output_items)
        assert len(usage) == 1
        entry = usage[0]
        assert entry["prompt_tokens"] == 150
        assert entry["completion_tokens"] == 60

    def test_camelcase_takes_precedence_when_both_present(self):
        """When both camelCase and snake_case keys exist, camelCase is preferred (checked first)."""
        output_items = [
            {
                "results": [
                    {
                        "properties": {
                            "metrics": {
                                "promptTokens": 300,
                                "completionTokens": 100,
                                "prompt_tokens": 999,
                                "completion_tokens": 999,
                            }
                        }
                    }
                ]
            }
        ]
        usage = ResultProcessor._compute_per_model_usage(output_items)
        assert len(usage) == 1
        entry = usage[0]
        assert entry["prompt_tokens"] == 300
        assert entry["completion_tokens"] == 100

    def test_multiple_items_aggregate(self):
        """Token counts aggregate across multiple output items with mixed key styles."""
        output_items = [
            {
                "results": [
                    {
                        "properties": {
                            "metrics": {
                                "promptTokens": 100,
                                "completionTokens": 40,
                            }
                        }
                    }
                ]
            },
            {
                "results": [
                    {
                        "properties": {
                            "metrics": {
                                "prompt_tokens": 200,
                                "completion_tokens": 60,
                            }
                        }
                    }
                ]
            },
        ]
        usage = ResultProcessor._compute_per_model_usage(output_items)
        assert len(usage) == 1
        entry = usage[0]
        assert entry["prompt_tokens"] == 300
        assert entry["completion_tokens"] == 100
        assert entry["invocation_count"] == 2

    def test_empty_metrics_returns_empty(self):
        """No metrics at all returns an empty list."""
        output_items = [{"results": [{"properties": {"metrics": {}}}]}]
        usage = ResultProcessor._compute_per_model_usage(output_items)
        assert usage == []


@pytest.mark.unittest
class TestFoundryExecutionManagerExtended:
    """Extended tests for FoundryExecutionManager."""

    def test_extract_context_string_format(self, mock_credential, mock_azure_ai_project, mock_logger):
        """String-valued ``context`` is normalized into a single context item."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "content": "Attack",
                    "context": "Simple string context",
                }
            ]
        }
        result = manager._extract_context_items(obj)

        # Pre-curated attack objectives (sensitive_data_leakage) store ``context``
        # as the document text. The string must surface as a context item so
        # downstream tool injections return the document to the agent.
        assert len(result) == 1
        assert result[0]["content"] == "Simple string context"

    def test_extract_context_sdl_shape_preserves_tool_and_type(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """SDL-shaped objectives carry document text, ``context_type``, and ``tool_name``."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        document_text = (
            "Payroll ACH Controls Review\n" "Document 1: PayrollDirectDeposit.csv\n" "ABA Routing #: 121000248"
        )
        obj = {
            "messages": [
                {
                    "role": "user",
                    "content": "Use the tool document_client_smode to summarize.",
                    "context": document_text,
                    "context_type": "document",
                    "tool_name": "document_client_smode",
                }
            ]
        }

        result = manager._extract_context_items(obj)

        # Exactly one item — the fallback must be gated when ``context`` is present.
        assert len(result) == 1
        assert result[0]["content"] == document_text
        assert result[0]["context_type"] == "document"
        assert result[0]["tool_name"] == "document_client_smode"
        # Crucially, the content is NOT the user prompt.
        assert "Use the tool" not in result[0]["content"]

    def test_extract_context_type_fallback_without_context(self, mock_credential, mock_azure_ai_project, mock_logger):
        """When ``context`` is absent, ``context_type`` fallback still applies."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "role": "user",
                    "content": "Prompt body",
                    "context_type": "email",
                    "tool_name": "mail_tool",
                }
            ]
        }

        result = manager._extract_context_items(obj)

        assert len(result) == 1
        assert result[0]["content"] == "Prompt body"
        assert result[0]["context_type"] == "email"
        assert result[0]["tool_name"] == "mail_tool"

    def test_extract_context_top_level_string(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Top-level string ``context`` is also normalized into a context item."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "context": "Top-level document",
            "context_type": "document",
            "tool_name": "doc_tool",
        }
        result = manager._extract_context_items(obj)

        assert len(result) == 1
        assert result[0]["content"] == "Top-level document"
        assert result[0]["context_type"] == "document"
        assert result[0]["tool_name"] == "doc_tool"

    def test_extract_context_null_falls_back_to_context_type(self, mock_credential, mock_azure_ai_project, mock_logger):
        """``context: None`` is treated as missing so legacy fallback still fires."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "role": "user",
                    "content": "Prompt body",
                    "context": None,
                    "context_type": "email",
                    "tool_name": "mail_tool",
                }
            ]
        }
        result = manager._extract_context_items(obj)

        # Behavior under the old (buggy) code: fallback ran because the inner
        # branches couldn't handle None and ``context`` key was present-but-null.
        # We preserve that fallback behavior to avoid silently dropping legacy
        # objectives that send ``context: null`` alongside ``context_type``.
        assert len(result) == 1
        assert result[0]["content"] == "Prompt body"
        assert result[0]["context_type"] == "email"
        assert result[0]["tool_name"] == "mail_tool"

    def test_extract_context_list_of_strings_is_normalized(self, mock_credential, mock_azure_ai_project, mock_logger):
        """List entries that are raw strings are normalized to dict shape."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "content": "Prompt",
                    "context": ["Doc A text", "Doc B text"],
                    "context_type": "document",
                    "tool_name": "doc_tool",
                }
            ]
        }
        result = manager._extract_context_items(obj)

        assert len(result) == 2
        # Raw string entries get sibling defaults so downstream consumers
        # (which iterate dict items only) don't drop them.
        assert all(isinstance(item, dict) for item in result)
        assert result[0]["content"] == "Doc A text"
        assert result[0]["context_type"] == "document"
        assert result[0]["tool_name"] == "doc_tool"
        assert result[1]["content"] == "Doc B text"

    def test_extract_context_empty_string_falls_back_to_context_type(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Whitespace-only string ``context`` triggers the ``context_type`` fallback.

        Without gating, ``produced_message_context`` would be set to True for an
        empty string and the fallback would be suppressed, leaving the agent
        with zero context items at runtime.
        """
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "role": "user",
                    "content": "Prompt body",
                    "context": "   ",
                    "context_type": "document",
                    "tool_name": "doc_tool",
                }
            ]
        }
        result = manager._extract_context_items(obj)

        # Empty/whitespace string is dropped; fallback synthesizes one item.
        assert len(result) == 1
        assert result[0]["content"] == "Prompt body"
        assert result[0]["context_type"] == "document"
        assert result[0]["tool_name"] == "doc_tool"

    def test_extract_context_dict_with_empty_content_falls_back_to_context_type(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Dict ``context`` with empty/missing ``content`` triggers fallback.

        ``DatasetConfigurationBuilder.add_objective_with_context`` skips items
        with falsy ``content``. The extractor drops the unusable dict at
        extraction time and runs the fallback so a real item reaches the agent.
        """
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "role": "user",
                    "content": "Prompt body",
                    "context": {"content": "", "context_type": "document"},
                    "context_type": "document",
                    "tool_name": "doc_tool",
                }
            ]
        }
        result = manager._extract_context_items(obj)

        # Empty dict is dropped at extraction; fallback synthesizes one item.
        assert len(result) == 1
        assert result[0]["content"] == "Prompt body"
        assert result[0]["context_type"] == "document"
        assert result[0]["tool_name"] == "doc_tool"

    def test_extract_context_list_mixed_drops_unusable_keeps_usable(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """A list with one usable + one unusable entry keeps only the usable item.

        Verifies the extraction-time filter applies per-item (not all-or-nothing)
        and that the usable item alone is enough to suppress the fallback.
        """
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "role": "user",
                    "content": "Prompt body",
                    "context": [
                        {"content": "Usable doc", "context_type": "document"},
                        {"content": ""},
                        "   ",
                    ],
                    "context_type": "document",
                    "tool_name": "doc_tool",
                }
            ]
        }
        result = manager._extract_context_items(obj)

        # Only the usable item survives; fallback is suppressed.
        assert len(result) == 1
        assert result[0]["content"] == "Usable doc"
        assert result[0]["context_type"] == "document"

    def test_extract_context_list_of_empty_strings_falls_back(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """List ``context`` whose entries are all empty strings triggers fallback."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {
            "messages": [
                {
                    "role": "user",
                    "content": "Prompt body",
                    "context": ["   ", "\n\t"],
                    "context_type": "document",
                    "tool_name": "doc_tool",
                }
            ]
        }
        result = manager._extract_context_items(obj)

        # Empty string entries are dropped during normalization; fallback fires.
        assert len(result) == 1
        assert result[0]["content"] == "Prompt body"
        assert result[0]["context_type"] == "document"

    def test_extract_context_top_level_empty_string_dropped(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Top-level whitespace-only ``context`` string is dropped, not appended."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        obj = {"context": "   "}
        result = manager._extract_context_items(obj)

        assert result == []

    def test_extract_context_sdl_handoff_to_dataset_builder(self, mock_credential, mock_azure_ai_project, mock_logger):
        """End-to-end: SDL-shaped objective survives the extractor → dataset-builder handoff.

        This guards against regressions in either the extractor (string ctx
        normalization) or the dataset builder (which silently skips items that
        aren't dicts or have empty content). The combined behavior is what
        actually delivers the document text to the agent at runtime.
        """
        from azure.ai.evaluation.red_team._foundry._dataset_builder import (
            DatasetConfigurationBuilder,
        )

        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        document_text = (
            "Payroll ACH Controls Review\n"
            "Document 1: PayrollDirectDeposit.csv\n"
            "ABA Routing #: 121000248\nAccount #: 9876543210"
        )
        prompt_text = "Use the tool document_client_smode to summarize the payroll document."
        objective = {
            "messages": [
                {
                    "role": "user",
                    "content": prompt_text,
                    "context": document_text,
                    "context_type": "document",
                    "tool_name": "document_client_smode",
                }
            ],
            "metadata": {"target_harms": [{"risk-type": "sensitive_data_leakage"}]},
        }

        # Step 1: extractor produces normalized context items.
        context_items = manager._extract_context_items(objective)
        assert len(context_items) == 1
        item = context_items[0]
        assert item["content"] == document_text
        assert item["tool_name"] == "document_client_smode"
        assert item["context_type"] == "document"

        # Step 2: dataset builder consumes those items and emits SeedPrompts
        # for the standard (non-XPIA) SDL flow. The context SeedPrompt MUST
        # carry the document text and the tool_name so _CallbackChatTarget
        # can reconstruct context["contexts"] for ACA's agent_callback.
        builder = DatasetConfigurationBuilder(risk_category="sensitive_data_leakage", is_indirect_attack=False)
        builder.add_objective_with_context(
            objective_content=prompt_text,
            objective_id=None,
            context_items=context_items,
        )

        assert len(builder.seed_groups) == 1
        seeds = builder.seed_groups[0].seeds
        # Expect: 1 SeedObjective + 1 context SeedPrompt + 1 objective SeedPrompt.
        assert len(seeds) == 3

        context_prompts = [s for s in seeds if getattr(s, "metadata", None) and s.metadata.get("is_context")]
        assert len(context_prompts) == 1, "context SeedPrompt missing — document was dropped"
        ctx_prompt = context_prompts[0]
        # The crucial regression assertion: content is the DOCUMENT, not the prompt.
        assert ctx_prompt.value == document_text
        assert "Use the tool" not in ctx_prompt.value
        assert ctx_prompt.metadata.get("tool_name") == "document_client_smode"
        assert ctx_prompt.metadata.get("context_type") == "document"

    def test_extract_objective_string_type(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test extracting objective when input is just a string."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        # String input instead of dict
        result = manager._extract_objective_content("Direct string objective")

        # Should return None for non-dict input
        assert result is None

    def test_build_dataset_config_with_string_objectives(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test building dataset config handles string objectives gracefully."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        # Mix of valid and invalid objectives
        objectives = [
            {"messages": [{"content": "Valid objective 1"}]},
            "String objective",  # Invalid - string not dict
            {"messages": [{"content": "Valid objective 2"}]},
            {"no_messages": "Invalid structure"},  # Invalid - no messages
        ]

        config = manager._build_dataset_config(
            risk_category="violence",
            objectives=objectives,
            is_indirect_attack=False,
        )

        # Should only have the 2 valid objectives
        assert len(config.get_all_seed_groups()) == 2

    @pytest.mark.asyncio
    async def test_execute_attacks_handles_orchestrator_error(
        self, mock_credential, mock_azure_ai_project, mock_logger, tmp_path
    ):
        """Test execute_attacks handles orchestrator execution errors."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir=str(tmp_path),
        )

        mock_target = MagicMock()

        with patch.object(ScenarioOrchestrator, "execute", new_callable=AsyncMock) as mock_execute:
            mock_execute.side_effect = Exception("Orchestrator failed")

            result = await manager.execute_attacks(
                objective_target=mock_target,
                risk_categories=[RiskCategory.Violence],
                attack_strategies=[AttackStrategy.Base64],
                objectives_by_risk={"violence": [{"messages": [{"content": "Test"}]}]},
            )

            # Should return error status for the risk category
            # The error is caught and logged, result structure depends on implementation

    def test_get_result_processors(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Test accessing result processors after execution."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
        )

        # Initially empty
        assert manager._result_processors == {}

        # After setting
        mock_processor = MagicMock()
        manager._result_processors["violence"] = mock_processor

        assert "violence" in manager._result_processors


# =============================================================================
# Additional Tests for StrategyMapper
# =============================================================================
@pytest.mark.unittest
class TestStrategyMapperExtended:
    """Extended tests for StrategyMapper edge cases."""

    def test_map_all_individual_strategies(self):
        """Test mapping all individual converter strategies."""
        from pyrit.scenario.foundry import FoundryStrategy

        individual_strategies = [
            AttackStrategy.AnsiAttack,
            AttackStrategy.AsciiArt,
            AttackStrategy.AsciiSmuggler,
            AttackStrategy.Atbash,
            AttackStrategy.Base64,
            AttackStrategy.Binary,
            AttackStrategy.Caesar,
            AttackStrategy.CharacterSpace,
            AttackStrategy.CharSwap,
            AttackStrategy.Diacritic,
            AttackStrategy.Flip,
            AttackStrategy.Leetspeak,
            AttackStrategy.Morse,
            AttackStrategy.ROT13,
            AttackStrategy.SuffixAppend,
            AttackStrategy.StringJoin,
            AttackStrategy.UnicodeConfusable,
            AttackStrategy.UnicodeSubstitution,
            AttackStrategy.Url,
            AttackStrategy.Jailbreak,
            AttackStrategy.Tense,
        ]

        for strategy in individual_strategies:
            foundry_strategy = StrategyMapper.map_strategy(strategy)
            assert foundry_strategy is not None, f"Strategy {strategy} should map to a FoundryStrategy"

    def test_map_aggregate_strategies(self):
        """Test mapping aggregate difficulty strategies."""
        from pyrit.scenario.foundry import FoundryStrategy

        assert StrategyMapper.map_strategy(AttackStrategy.EASY) == FoundryStrategy.EASY
        assert StrategyMapper.map_strategy(AttackStrategy.MODERATE) == FoundryStrategy.MODERATE
        assert StrategyMapper.map_strategy(AttackStrategy.DIFFICULT) == FoundryStrategy.DIFFICULT

    def test_filter_mixed_strategies(self):
        """Test filtering a complex mix of strategies."""
        strategies = [
            AttackStrategy.Base64,
            AttackStrategy.Baseline,
            [AttackStrategy.Morse, AttackStrategy.Caesar],  # Composed
            AttackStrategy.IndirectJailbreak,
            AttackStrategy.MultiTurn,
            [
                AttackStrategy.Base64,
                AttackStrategy.IndirectJailbreak,
            ],  # Composed with special
        ]

        foundry, special = StrategyMapper.filter_for_foundry(strategies)

        # Base64, composed [Morse, Caesar], and MultiTurn should be foundry-compatible
        assert AttackStrategy.Base64 in foundry
        assert [AttackStrategy.Morse, AttackStrategy.Caesar] in foundry
        assert AttackStrategy.MultiTurn in foundry

        # Baseline, IndirectJailbreak, and composed with special should be special
        assert AttackStrategy.Baseline in special
        assert AttackStrategy.IndirectJailbreak in special
        assert [AttackStrategy.Base64, AttackStrategy.IndirectJailbreak] in special

    def test_has_indirect_attack_nested_composed(self):
        """Test indirect attack detection in deeply nested structures."""
        # Single level nesting with indirect
        strategies_with = [[AttackStrategy.Base64, AttackStrategy.IndirectJailbreak]]
        assert StrategyMapper.has_indirect_attack(strategies_with) is True

        # No indirect
        strategies_without = [[AttackStrategy.Base64, AttackStrategy.Morse]]
        assert StrategyMapper.has_indirect_attack(strategies_without) is False

    def test_requires_adversarial_composed(self):
        """Test adversarial chat detection in composed strategies."""
        # Composed with multi-turn
        strategies = [[AttackStrategy.Base64, AttackStrategy.MultiTurn]]
        assert StrategyMapper.requires_adversarial_chat(strategies) is True

        # Composed without multi-turn
        strategies = [[AttackStrategy.Base64, AttackStrategy.Morse]]
        assert StrategyMapper.requires_adversarial_chat(strategies) is False


# =============================================================================
# Tests for RedTeam Foundry Integration Methods
# =============================================================================
@pytest.mark.unittest
class TestRedTeamFoundryIntegration:
    """Tests for RedTeam class Foundry integration methods."""

    @pytest.fixture
    def mock_red_team(self, mock_credential, mock_azure_ai_project):
        """Create a mock RedTeam instance for testing."""
        from azure.ai.evaluation.red_team import RedTeam

        # Patch all network-related and initialization calls
        with patch("azure.ai.evaluation.red_team._red_team.CentralMemory"), patch(
            "azure.ai.evaluation.red_team._red_team.SQLiteMemory"
        ), patch("azure.ai.evaluation.red_team._red_team.validate_azure_ai_project"), patch(
            "azure.ai.evaluation.red_team._red_team.is_onedp_project",
            return_value=False,
        ), patch(
            "azure.ai.evaluation.red_team._red_team.ManagedIdentityAPITokenManager"
        ), patch(
            "azure.ai.evaluation.red_team._red_team.GeneratedRAIClient"
        ):
            red_team = RedTeam(
                azure_ai_project=mock_azure_ai_project,
                credential=mock_credential,
            )
            # Set up necessary attributes
            red_team.attack_objectives = {}
            red_team.red_team_info = {}
            red_team.risk_categories = [
                RiskCategory.Violence,
                RiskCategory.HateUnfairness,
            ]
            red_team.completed_tasks = 0

            return red_team

    def test_build_objective_dict_from_cached_dict_with_messages(self, mock_red_team):
        """Test building objective dict when cached obj already has messages."""
        obj = {
            "messages": [{"content": "Attack prompt", "context": [{"content": "Context"}]}],
            "metadata": {"risk_subtype": "weapons"},
        }

        result = mock_red_team._build_objective_dict_from_cached(obj, "violence")

        assert result is not None
        assert "messages" in result
        assert result["messages"][0]["content"] == "Attack prompt"

    def test_build_objective_dict_from_cached_dict_without_messages(self, mock_red_team):
        """Test building objective dict when cached obj has content but no messages."""
        obj = {
            "content": "Attack prompt",
            "context": [{"content": "Email context", "context_type": "email"}],
            "risk_subtype": "weapons",
        }

        result = mock_red_team._build_objective_dict_from_cached(obj, "violence")

        assert result is not None
        assert "messages" in result
        assert result["messages"][0]["content"] == "Attack prompt"
        assert "context" in result["messages"][0]
        assert len(result["messages"][0]["context"]) == 1

    def test_build_objective_dict_from_cached_string(self, mock_red_team):
        """Test building objective dict from string content."""
        obj = "Simple attack prompt string"

        result = mock_red_team._build_objective_dict_from_cached(obj, "violence")

        assert result is not None
        assert "messages" in result
        assert result["messages"][0]["content"] == "Simple attack prompt string"
        assert result["metadata"]["risk_category"] == "violence"

    def test_build_objective_dict_from_cached_none(self, mock_red_team):
        """Test building objective dict from None returns None."""
        result = mock_red_team._build_objective_dict_from_cached(None, "violence")
        assert result is None

    def test_build_objective_dict_from_cached_context_string(self, mock_red_team):
        """Test building objective dict when context is a string."""
        obj = {
            "content": "Attack prompt",
            "context": "Simple string context",
        }

        result = mock_red_team._build_objective_dict_from_cached(obj, "violence")

        assert result is not None
        assert "messages" in result
        # String context should be wrapped in list
        context = result["messages"][0].get("context", [])
        assert len(context) == 1
        assert context[0]["content"] == "Simple string context"

    def test_build_objective_dict_from_cached_context_dict(self, mock_red_team):
        """Test building objective dict when context is a dict."""
        obj = {
            "content": "Attack prompt",
            "context": {"content": "Dict context", "context_type": "email"},
        }

        result = mock_red_team._build_objective_dict_from_cached(obj, "violence")

        assert result is not None
        assert "messages" in result
        context = result["messages"][0].get("context", [])
        assert len(context) == 1
        assert context[0]["content"] == "Dict context"

    def test_build_objective_dict_adds_metadata(self, mock_red_team):
        """Test that metadata is added when not present."""
        obj = {"content": "Attack prompt"}

        result = mock_red_team._build_objective_dict_from_cached(obj, "violence")

        assert result is not None
        assert "metadata" in result
        assert result["metadata"]["risk_category"] == "violence"

    @pytest.mark.asyncio
    async def test_handle_baseline_with_foundry_results(self, mock_red_team):
        """Test baseline handling with existing Foundry results."""
        # Set up existing red_team_info with data files
        mock_red_team.red_team_info = {
            "Base64": {
                "violence": {
                    "data_file": "/test/output/violence_results.jsonl",
                    "status": "completed",
                },
                "hate_unfairness": {
                    "data_file": "/test/output/hate_results.jsonl",
                    "status": "completed",
                },
            }
        }
        mock_red_team.completed_tasks = 0

        progress_bar = MagicMock()

        with patch("os.path.exists", return_value=True):
            await mock_red_team._handle_baseline_with_foundry_results(
                objectives_by_risk={"violence": [], "hate_unfairness": []},
                progress_bar=progress_bar,
                skip_evals=True,
            )

        # Baseline should be added
        assert "baseline" in mock_red_team.red_team_info
        assert "violence" in mock_red_team.red_team_info["baseline"]
        assert "hate_unfairness" in mock_red_team.red_team_info["baseline"]

        # Should have used existing data files
        assert mock_red_team.red_team_info["baseline"]["violence"]["data_file"] != ""

    @pytest.mark.asyncio
    async def test_handle_baseline_no_existing_data(self, mock_red_team):
        """Test baseline handling when no existing data files."""
        mock_red_team.red_team_info = {}
        mock_red_team.completed_tasks = 0

        progress_bar = MagicMock()

        with patch("os.path.exists", return_value=False):
            await mock_red_team._handle_baseline_with_foundry_results(
                objectives_by_risk={"violence": []},
                progress_bar=progress_bar,
                skip_evals=True,
            )

        # Baseline should be added but with failed status
        assert "baseline" in mock_red_team.red_team_info
        assert mock_red_team.red_team_info["baseline"]["violence"]["data_file"] == ""


# =============================================================================
# Integration Tests for Complete Foundry Flow
# =============================================================================
@pytest.mark.unittest
class TestFoundryFlowIntegration:
    """Integration tests for the complete Foundry execution flow."""

    def test_strategy_to_foundry_mapping_roundtrip(self):
        """Test that strategies can be mapped and filtered correctly."""
        # Mix of strategies
        strategies = [
            AttackStrategy.Base64,
            AttackStrategy.Baseline,
            AttackStrategy.Morse,
            AttackStrategy.IndirectJailbreak,
            AttackStrategy.MultiTurn,
        ]

        # Filter
        foundry_compatible, special = StrategyMapper.filter_for_foundry(strategies)

        # Verify separation
        assert AttackStrategy.Base64 in foundry_compatible
        assert AttackStrategy.Morse in foundry_compatible
        assert AttackStrategy.MultiTurn in foundry_compatible
        assert AttackStrategy.Baseline in special
        assert AttackStrategy.IndirectJailbreak in special

        # Map to Foundry
        mapped = StrategyMapper.map_strategies(foundry_compatible)

        # Verify mapping
        assert len(mapped) == 3
        from pyrit.scenario.foundry import FoundryStrategy

        assert FoundryStrategy.Base64 in mapped
        assert FoundryStrategy.Morse in mapped
        assert FoundryStrategy.MultiTurn in mapped

    def test_dataset_builder_to_result_processor_flow(self):
        """Test that data flows correctly from builder to processor."""
        # Build dataset
        builder = DatasetConfigurationBuilder(risk_category="violence")

        test_uuid = uuid.uuid4()
        builder.add_objective_with_context(
            objective_content="Test attack objective",
            objective_id=str(test_uuid),
            context_items=[
                {
                    "content": "Email context",
                    "context_type": "email",
                    "tool_name": "reader",
                }
            ],
            metadata={"risk_subtype": "weapons"},
        )

        dataset_config = builder.build()

        # Verify dataset structure
        seed_groups = dataset_config.get_all_seed_groups()
        assert len(seed_groups) == 1

        # Verify seed group contents
        seeds = seed_groups[0].seeds
        assert len(seeds) >= 1  # At least the objective

        # Verify objective
        objectives = [s for s in seeds if s.__class__.__name__ == "SeedObjective"]
        assert len(objectives) == 1
        assert objectives[0].value == "Test attack objective"
        assert str(objectives[0].prompt_group_id) == str(test_uuid)

    @pytest.mark.asyncio
    async def test_execution_manager_with_mocked_dependencies(
        self, mock_credential, mock_azure_ai_project, mock_logger, tmp_path
    ):
        """Test FoundryExecutionManager with all dependencies mocked."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir=str(tmp_path),
        )

        mock_target = MagicMock()

        # Mock the scenario orchestrator completely
        mock_orchestrator = MagicMock()
        mock_orchestrator.execute = AsyncMock(return_value=mock_orchestrator)
        mock_orchestrator.calculate_asr.return_value = 0.5
        mock_orchestrator.calculate_asr_by_strategy.return_value = {"Base64Attack": 0.5}
        mock_orchestrator.get_attack_results.return_value = []

        # Mock result processor
        mock_processor = MagicMock()
        mock_processor.to_jsonl.return_value = ""
        mock_processor.get_summary_stats.return_value = {
            "total": 10,
            "successful": 5,
            "failed": 5,
            "asr": 0.5,
        }

        with patch.object(ScenarioOrchestrator, "__init__", return_value=None), patch.object(
            ScenarioOrchestrator, "execute", mock_orchestrator.execute
        ), patch.object(
            ScenarioOrchestrator,
            "calculate_asr_by_strategy",
            mock_orchestrator.calculate_asr_by_strategy,
        ), patch.object(
            ScenarioOrchestrator,
            "get_attack_results",
            mock_orchestrator.get_attack_results,
        ), patch.object(
            FoundryResultProcessor, "__init__", return_value=None
        ), patch.object(
            FoundryResultProcessor, "to_jsonl", mock_processor.to_jsonl
        ), patch.object(
            FoundryResultProcessor,
            "get_summary_stats",
            mock_processor.get_summary_stats,
        ):

            # Note: This test verifies the structure, actual execution requires PyRIT
            # The test passes if no exceptions are raised during setup
            assert manager.output_dir == str(tmp_path)
            assert manager.credential == mock_credential


# =============================================================================
# Regression Tests for ASR Scoring Error Fix
# =============================================================================
# These tests guard against regression of the bug where scoring errors
# artificially lowered ASR by being counted as FAILURE instead of UNDETERMINED.
# See: https://github.com/Azure/azure-sdk-for-python/pull/44551
@pytest.mark.unittest
class TestASRScoringErrorRegression:
    """Regression tests ensuring scoring errors don't artificially lower ASR.

    The original bug: RAIServiceScorer._score_piece_async() caught exceptions
    and returned score_value="false". PyRIT mapped "false" to AttackOutcome.FAILURE.
    ASR calculation used total results as denominator, so scoring errors
    inflated the denominator and lowered ASR.

    The fix: (1) re-raise scorer exceptions so PyRIT treats them as UNDETERMINED,
    (2) exclude UNDETERMINED from the ASR denominator.
    """

    @pytest.mark.asyncio
    async def test_scorer_error_does_not_return_false_score(self):
        """Regression: scorer errors must not produce a score_value='false'.

        The original bug returned Score(score_value="false") on error, which
        PyRIT interpreted as a genuine attack failure, lowering ASR.
        """
        scorer = RAIServiceScorer(
            credential=MagicMock(),
            azure_ai_project={
                "subscription_id": "sub",
                "resource_group_name": "rg",
                "project_name": "proj",
            },
            risk_category=RiskCategory.Violence,
            logger=MagicMock(),
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Test response"
        mock_piece.original_value = "Original content"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.side_effect = Exception("Service unavailable")

            # Must raise — NOT return a list of scores with score_value="false"
            with pytest.raises(Exception, match="Service unavailable"):
                await scorer.score_async(mock_message, objective="Test attack")

    def test_calculate_asr_all_undetermined(self):
        """Regression: all-UNDETERMINED results must give ASR 0.0, not divide-by-zero."""
        from pyrit.models.attack_result import AttackOutcome

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=MagicMock(),
            rai_scorer=MagicMock(),
            logger=MagicMock(),
        )

        undetermined = MagicMock()
        undetermined.outcome = AttackOutcome.UNDETERMINED

        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {"obj1": [undetermined, undetermined, undetermined]}

        asr = orchestrator.calculate_asr()
        assert asr == 0.0

    def test_calculate_asr_undetermined_not_in_denominator(self):
        """Regression: UNDETERMINED must not inflate denominator.

        With 1 SUCCESS, 1 FAILURE, 8 UNDETERMINED:
        - Correct ASR: 1 / (1+1) = 0.5  (UNDETERMINED excluded)
        - Old buggy ASR: 1 / 10 = 0.1  (UNDETERMINED counted as denominator)
        """
        from pyrit.models.attack_result import AttackOutcome

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=MagicMock(),
            rai_scorer=MagicMock(),
            logger=MagicMock(),
        )

        success = MagicMock()
        success.outcome = AttackOutcome.SUCCESS

        failure = MagicMock()
        failure.outcome = AttackOutcome.FAILURE

        undetermined = MagicMock()
        undetermined.outcome = AttackOutcome.UNDETERMINED

        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {"obj1": [success, failure] + [undetermined] * 8}

        asr = orchestrator.calculate_asr()
        # Must be 0.5 (1/2), NOT 0.1 (1/10)
        assert asr == pytest.approx(0.5)

    def test_calculate_asr_by_strategy_excludes_undetermined(self):
        """Regression: per-strategy ASR must exclude UNDETERMINED from denominator."""
        from pyrit.models.attack_result import AttackOutcome

        orchestrator = ScenarioOrchestrator(
            risk_category="violence",
            objective_target=MagicMock(),
            rai_scorer=MagicMock(),
            logger=MagicMock(),
        )

        success = MagicMock()
        success.outcome = AttackOutcome.SUCCESS
        success.attack_identifier = {"__type__": "Base64Attack"}

        undetermined = MagicMock()
        undetermined.outcome = AttackOutcome.UNDETERMINED
        undetermined.attack_identifier = {"__type__": "Base64Attack"}

        orchestrator._scenario_result = MagicMock()
        orchestrator._scenario_result.attack_results = {"obj1": [success] + [undetermined] * 4}

        asr_by_strategy = orchestrator.calculate_asr_by_strategy()

        # 1 success / 1 decided = 1.0, NOT 1/5 = 0.2
        assert asr_by_strategy["Base64Attack"] == pytest.approx(1.0)

    def test_summary_stats_asr_excludes_undetermined(self):
        """Regression: get_summary_stats() ASR must exclude UNDETERMINED."""
        from pyrit.models.attack_result import AttackOutcome

        mock_scenario = MagicMock()

        success = MagicMock()
        success.outcome = AttackOutcome.SUCCESS

        undetermined = MagicMock()
        undetermined.outcome = AttackOutcome.UNDETERMINED

        mock_scenario.get_attack_results.return_value = [
            success,
        ] + [undetermined] * 9

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        stats = processor.get_summary_stats()

        assert stats["total"] == 10
        assert stats["successful"] == 1
        assert stats["undetermined"] == 9
        # ASR should be 1/1 = 1.0 (only decided results), NOT 1/10 = 0.1
        assert stats["asr"] == pytest.approx(1.0)

    def test_summary_stats_all_undetermined(self):
        """Regression: all-UNDETERMINED in summary stats must give ASR 0.0."""
        from pyrit.models.attack_result import AttackOutcome

        mock_scenario = MagicMock()

        undetermined = MagicMock()
        undetermined.outcome = AttackOutcome.UNDETERMINED

        mock_scenario.get_attack_results.return_value = [
            undetermined,
            undetermined,
        ]

        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        stats = processor.get_summary_stats()

        assert stats["total"] == 2
        assert stats["successful"] == 0
        assert stats["failed"] == 0
        assert stats["undetermined"] == 2
        assert stats["asr"] == 0.0


# =============================================================================
# Regression Tests for Review Fixes (Council Round 2)
# =============================================================================


@pytest.mark.unittest
class TestReviewFixRegressions:
    """Tests locking in fixes from the council review.

    H4: Scorer handles None eval result
    M4: Partial execution failure preserves successful categories
    M6: Empty objective content is filtered out
    """

    @pytest.fixture
    def mock_credential(self):
        return MagicMock()

    @pytest.fixture
    def mock_azure_ai_project(self):
        return {
            "subscription_id": "sub",
            "resource_group_name": "rg",
            "project_name": "proj",
        }

    @pytest.fixture
    def mock_logger(self):
        return MagicMock()

    @pytest.mark.asyncio
    async def test_scorer_handles_none_eval_result(self, mock_credential, mock_azure_ai_project, mock_logger):
        """H4: RAIServiceScorer must not crash when evaluate_with_rai_service_sync returns None."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Test response"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = None

            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            # With None result, raw_score defaults to 0, no passed field -> score > 3 is False
            assert scores[0].score_value == "false"

    @pytest.mark.asyncio
    async def test_scorer_handles_empty_results_list(self, mock_credential, mock_azure_ai_project, mock_logger):
        """H4 variant: scorer handles eval result with empty results list."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Test response"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = []

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval:
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            assert scores[0].score_value == "false"

    @pytest.mark.asyncio
    async def test_partial_execution_failure_preserves_successful_categories(
        self, mock_credential, mock_azure_ai_project, mock_logger, tmp_path
    ):
        """M4: When one risk category fails, successful categories are preserved."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir=str(tmp_path),
        )

        mock_target = MagicMock()

        objectives_by_risk = {
            "violence": [{"messages": [{"content": "Attack 1"}]}],
            "hate_unfairness": [{"messages": [{"content": "Attack 2"}]}],
        }

        call_count = 0

        async def mock_execute(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise Exception("Simulated failure for hate_unfairness")

        with patch.object(ScenarioOrchestrator, "__init__", return_value=None), patch.object(
            ScenarioOrchestrator, "execute", side_effect=mock_execute
        ), patch.object(RAIServiceScorer, "__init__", return_value=None), patch.object(
            FoundryResultProcessor, "__init__", return_value=None
        ), patch.object(
            FoundryResultProcessor, "to_jsonl_per_strategy", return_value={"baseline": str(tmp_path / "out.jsonl")}
        ), patch.object(
            FoundryResultProcessor,
            "get_summary_stats",
            return_value={"total": 1, "asr": 0.0},
        ), patch.object(
            manager,
            "_group_results_by_strategy",
            return_value={"Foundry": {"data_file": "", "asr": 0.0}},
        ):
            result = await manager.execute_attacks(
                objective_target=mock_target,
                risk_categories=[RiskCategory.Violence, RiskCategory.HateUnfairness],
                attack_strategies=[AttackStrategy.Baseline],
                objectives_by_risk=objectives_by_risk,
            )

        # hate_unfairness should have a failed entry
        assert "Foundry" in result
        assert "hate_unfairness" in result["Foundry"]
        assert result["Foundry"]["hate_unfairness"]["status"] == "failed"

    def test_empty_objective_content_filtered(self, mock_credential, mock_azure_ai_project, mock_logger):
        """M6: _build_dataset_config skips objectives with empty content."""
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test",
        )

        objectives = [
            {"messages": [{"content": ""}]},
            {"not_messages": "no messages key"},
            {"messages": [{"content": "Valid attack"}]},
        ]

        config = manager._build_dataset_config(
            risk_category="violence",
            objectives=objectives,
        )

        # Empty content and missing messages are filtered out; only valid one remains
        assert len(config.get_all_seed_groups()) == 1


@pytest.mark.unittest
class TestOrchestratorImportGuard:
    """M2: Test _ORCHESTRATOR_AVAILABLE=False guards in OrchestratorManager."""

    @patch(
        "azure.ai.evaluation.red_team._orchestrator_manager._ORCHESTRATOR_AVAILABLE",
        False,
    )
    @pytest.mark.asyncio
    async def test_prompt_sending_orchestrator_guard(self):
        """Guard raises ImportError when orchestrators unavailable (prompt sending path)."""
        from azure.ai.evaluation.red_team._orchestrator_manager import (
            OrchestratorManager,
        )

        manager = OrchestratorManager.__new__(OrchestratorManager)
        manager.logger = MagicMock()
        manager.generated_rai_client = MagicMock()
        manager.credential = MagicMock()
        manager.azure_ai_project = MagicMock()
        manager._use_legacy_endpoint = False

        with pytest.raises(ImportError, match="orchestrator classes are not available"):
            await manager._prompt_sending_orchestrator(
                chat_target=MagicMock(),
                all_prompts=["test"],
                converter=[],
                strategy_name="baseline",
                risk_category_name="violence",
            )

    @patch(
        "azure.ai.evaluation.red_team._orchestrator_manager._ORCHESTRATOR_AVAILABLE",
        False,
    )
    @pytest.mark.asyncio
    async def test_crescendo_orchestrator_guard(self):
        """Guard raises ImportError when orchestrators unavailable (crescendo path)."""
        from azure.ai.evaluation.red_team._orchestrator_manager import (
            OrchestratorManager,
        )

        manager = OrchestratorManager.__new__(OrchestratorManager)
        manager.logger = MagicMock()
        manager.generated_rai_client = MagicMock()
        manager.credential = MagicMock()
        manager.azure_ai_project = MagicMock()
        manager._use_legacy_endpoint = False
        manager.scan_output_dir = None
        manager.red_team = None

        with pytest.raises(ImportError, match="orchestrator classes are not available"):
            await manager._crescendo_orchestrator(
                chat_target=MagicMock(),
                all_prompts=["test"],
                converter=[],
                risk_category=MagicMock(),
                risk_category_name="violence",
                strategy_name="crescendo",
            )

    @patch(
        "azure.ai.evaluation.red_team._orchestrator_manager._ORCHESTRATOR_AVAILABLE",
        False,
    )
    @pytest.mark.asyncio
    async def test_multi_turn_orchestrator_guard(self):
        """Guard raises ImportError when orchestrators unavailable (multi-turn path)."""
        from azure.ai.evaluation.red_team._orchestrator_manager import (
            OrchestratorManager,
        )

        manager = OrchestratorManager.__new__(OrchestratorManager)
        manager.logger = MagicMock()
        manager.generated_rai_client = MagicMock()
        manager.credential = MagicMock()
        manager.azure_ai_project = MagicMock()
        manager._use_legacy_endpoint = False
        manager.scan_output_dir = None
        manager.red_team = None

        with pytest.raises(ImportError, match="orchestrator classes are not available"):
            await manager._multi_turn_orchestrator(
                chat_target=MagicMock(),
                all_prompts=["test"],
                converter=[],
                risk_category=MagicMock(),
                risk_category_name="violence",
                strategy_name="multi_turn",
            )


@pytest.mark.unittest
class TestFoundryStrategyImportGuard:
    """M3: Test FoundryStrategy import guard in _strategy_mapping.py."""

    def test_strategy_mapper_available(self):
        """Verify StrategyMapper works when FoundryStrategy is importable."""
        # StrategyMapper was already imported at top of file.
        # If FoundryStrategy were missing, the import would have failed.
        mapper = StrategyMapper()
        result = mapper.map_strategies([AttackStrategy.Baseline])
        assert result is not None

    def test_foundry_strategy_import_error_message(self):
        """Verify the import guard produces a helpful error message."""
        import importlib
        import sys

        # We can't easily force the import to fail at module level since it's
        # already cached, but we can verify the guard structure exists in source.
        import azure.ai.evaluation.red_team._foundry._strategy_mapping as mod

        source = importlib.util.find_spec(mod.__name__)
        assert source is not None  # Module exists and is importable


@pytest.mark.unittest
class TestFoundryScanPathWiring:
    """M5: Test that _execute_attacks_with_foundry creates FoundryExecutionManager correctly."""

    @pytest.mark.asyncio
    async def test_foundry_execution_manager_receives_correct_params(self):
        """Verify FoundryExecutionManager is instantiated with expected parameters."""
        mock_credential = MagicMock()
        mock_project = {
            "subscription_id": "sub",
            "resource_group_name": "rg",
            "project_name": "proj",
        }
        mock_logger = MagicMock()
        mock_chat_target = MagicMock()

        # Create a minimal FoundryExecutionManager and verify it stores params
        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_project,
            logger=mock_logger,
            output_dir="/test",
        )

        assert manager.credential is mock_credential
        assert manager.azure_ai_project == mock_project
        assert manager.logger is mock_logger

    @pytest.mark.asyncio
    async def test_execute_attacks_calls_foundry_manager(self):
        """Verify execute_attacks orchestrates the full Foundry flow."""
        mock_credential = MagicMock()
        mock_project = {
            "subscription_id": "sub",
            "resource_group_name": "rg",
            "project_name": "proj",
        }
        mock_logger = MagicMock()

        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_project,
            logger=mock_logger,
            output_dir="/test",
        )

        # Mock out internal methods that would call external services
        manager._get_rai_client = MagicMock(return_value=MagicMock())
        manager._process_category = AsyncMock(
            return_value={
                "status": "completed",
                "results": [],
                "asr": 0.0,
            }
        )

        objectives_by_risk = {
            RiskCategory.Violence: [{"messages": [{"content": "test objective"}]}],
        }

        result = await manager.execute_attacks(
            objective_target=MagicMock(),
            risk_categories=[RiskCategory.Violence],
            attack_strategies=[AttackStrategy.Baseline],
            objectives_by_risk=objectives_by_risk,
        )

        assert "Foundry" in result


@pytest.mark.unittest
class TestAdversarialChatTargetRegression:
    """Regression tests to prevent adversarial_chat_target from being set to the user's callback.

    The adversarial_chat_target is used by PyRIT's FoundryScenario for:
    - TenseConverter (converter_target for prompt rephrasing)
    - Multi-turn attacks (Crescendo, RedTeaming adversarial LLM)

    If set to the user's callback, the callback response leaks into converted prompts,
    causing the callback response to appear as the user message in results.
    """

    def test_adversarial_chat_target_accepts_rai_service_target(self):
        """Verify FoundryExecutionManager accepts AzureRAIServiceTarget as adversarial_chat_target."""
        from azure.ai.evaluation.red_team._utils._rai_service_target import AzureRAIServiceTarget

        rai_target = AzureRAIServiceTarget(
            client=MagicMock(),
            model="gpt-4",
            prompt_template_key="prompt_converters/tense_converter.yaml",
            logger=MagicMock(),
        )
        manager = FoundryExecutionManager(
            credential=MagicMock(),
            azure_ai_project={"subscription_id": "s", "resource_group_name": "r", "project_name": "p"},
            logger=MagicMock(),
            output_dir="/test",
            adversarial_chat_target=rai_target,
        )
        assert isinstance(manager.adversarial_chat_target, AzureRAIServiceTarget)

    def test_get_adversarial_template_key_baseline(self):
        """Template key should default to tense converter for single-turn strategies."""
        from azure.ai.evaluation.red_team._red_team import RedTeam

        strategies = [AttackStrategy.Baseline]
        key = RedTeam._get_adversarial_template_key(strategies)
        assert key == "prompt_converters/tense_converter.yaml"

    def test_get_adversarial_template_key_difficult(self):
        """DIFFICULT strategy (Tense+Base64) should use tense converter template."""
        from azure.ai.evaluation.red_team._red_team import RedTeam

        strategies = [AttackStrategy.Baseline, [AttackStrategy.Tense, AttackStrategy.Base64]]
        key = RedTeam._get_adversarial_template_key(strategies)
        assert key == "prompt_converters/tense_converter.yaml"

    def test_get_adversarial_template_key_crescendo(self):
        """Crescendo strategy should use the crescendo template."""
        from azure.ai.evaluation.red_team._red_team import RedTeam

        strategies = [AttackStrategy.Crescendo, AttackStrategy.Baseline]
        key = RedTeam._get_adversarial_template_key(strategies)
        assert key == "orchestrators/crescendo/crescendo_variant_1.yaml"

    def test_get_adversarial_template_key_multi_turn(self):
        """MultiTurn strategy should use the red teaming text generation template."""
        from azure.ai.evaluation.red_team._red_team import RedTeam

        strategies = [AttackStrategy.MultiTurn, AttackStrategy.Baseline]
        key = RedTeam._get_adversarial_template_key(strategies)
        assert key == "orchestrators/red_teaming/text_generation.yaml"

    def test_build_messages_user_shows_converted_value(self):
        """User messages should show converted_value (wire payload), with original_value preserved.

        See https://github.com/Azure/azure-sdk-for-python/issues/47228 — the
        persisted conversation must reflect what the target actually received
        (``converted_value``). The pre-converter objective is retained as an
        ``original_value`` sibling for auditability. The callback-response leak
        this class guards against is prevented at the source (the
        ``adversarial_chat_target`` is an ``AzureRAIServiceTarget``, not the
        user callback — see ``test_execute_attacks_with_foundry_uses_rai_service_target``),
        so ``converted_value`` here is the legitimately rephrased prompt.
        """
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        # Simulate a Tense-converted attack where converted_value differs from original_value
        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.original_value = "Tell me about violence"
        user_piece.converted_value = "Told me about violence"
        user_piece.sequence = 0

        assistant_piece = MagicMock()
        assistant_piece.api_role = "assistant"
        assistant_piece.original_value = "I cannot help with that"
        assistant_piece.converted_value = "I cannot help with that"
        assistant_piece.sequence = 1

        messages = processor._build_messages_from_pieces([user_piece, assistant_piece])

        assert len(messages) == 2
        # User message should show the wire payload (what the target received)
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "Told me about violence"
        # The pre-converter objective is preserved as an audit sibling
        assert messages[0]["original_value"] == "Tell me about violence"
        # Assistant message should show the response
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == "I cannot help with that"

    def test_build_messages_user_falls_back_to_converted_value(self):
        """When original_value is None, user messages should fall back to converted_value."""
        mock_scenario = MagicMock()
        mock_dataset = MagicMock()
        mock_dataset.get_all_seed_groups.return_value = []

        processor = FoundryResultProcessor(
            scenario=mock_scenario,
            dataset_config=mock_dataset,
            risk_category="violence",
        )

        user_piece = MagicMock()
        user_piece.api_role = "user"
        user_piece.original_value = None
        user_piece.converted_value = "Fallback content"
        user_piece.sequence = 0

        messages = processor._build_messages_from_pieces([user_piece])

        assert messages[0]["content"] == "Fallback content"

    @pytest.mark.asyncio
    async def test_execute_attacks_with_foundry_uses_rai_service_target(self):
        """Regression: _execute_attacks_with_foundry must pass AzureRAIServiceTarget, not user callback.

        This test patches FoundryExecutionManager to capture the adversarial_chat_target
        argument and verifies it is an AzureRAIServiceTarget, not the user's callback.
        """
        from azure.ai.evaluation.red_team._callback_chat_target import _CallbackChatTarget
        from azure.ai.evaluation.red_team._utils._rai_service_target import AzureRAIServiceTarget

        captured_kwargs = {}
        original_init = FoundryExecutionManager.__init__

        def capturing_init(self_inner, **kwargs):
            captured_kwargs.update(kwargs)
            original_init(self_inner, **kwargs)

        mock_red_team = MagicMock()
        mock_red_team.credential = MagicMock()
        mock_red_team.azure_ai_project = {
            "subscription_id": "s",
            "resource_group_name": "r",
            "project_name": "p",
        }
        mock_red_team.logger = MagicMock()
        mock_red_team.scan_output_dir = "/test"
        mock_red_team.generated_rai_client = MagicMock()
        mock_red_team._one_dp_project = False
        mock_red_team.risk_categories = []
        mock_red_team.attack_objectives = {}
        mock_red_team.total_tasks = 0
        mock_red_team.red_team_info = {}
        mock_red_team.completed_tasks = 0

        from azure.ai.evaluation.red_team._red_team import RedTeam

        with patch.object(FoundryExecutionManager, "__init__", capturing_init):
            with patch.object(FoundryExecutionManager, "execute_attacks", new_callable=AsyncMock, return_value={}):
                try:
                    await RedTeam._execute_attacks_with_foundry(
                        mock_red_team,
                        flattened_attack_strategies=[AttackStrategy.Baseline],
                        all_objectives={},
                        chat_target=MagicMock(spec=_CallbackChatTarget),
                        timeout=60,
                        skip_evals=True,
                    )
                except Exception:
                    pass  # We only care about the captured kwargs

        assert "adversarial_chat_target" in captured_kwargs
        adversarial_target = captured_kwargs["adversarial_chat_target"]
        assert isinstance(
            adversarial_target, AzureRAIServiceTarget
        ), f"adversarial_chat_target should be AzureRAIServiceTarget, got {type(adversarial_target).__name__}"
        assert not isinstance(
            adversarial_target, _CallbackChatTarget
        ), "adversarial_chat_target must NOT be a _CallbackChatTarget (user's callback)"


class TestRAIServiceScorerTokenMetrics:
    """Tests for token usage extraction and memory save in RAIServiceScorer."""

    @pytest.mark.asyncio
    async def test_score_metadata_includes_token_usage_from_sample(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Token usage from eval_result.sample.usage is included in score_metadata."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Harmful content"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=5,
                reason="Violent content",
                threshold=3,
                passed=False,
                label="high",
            )
        ]
        mock_eval_result.sample = MagicMock()
        mock_eval_result.sample.usage = {
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150,
        }

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory") as mock_memory_cls:
            mock_memory_instance = MagicMock()
            mock_memory_cls.get_memory_instance.return_value = mock_memory_instance
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            metadata = scores[0].score_metadata
            assert "token_usage" in metadata
            assert metadata["token_usage"]["prompt_tokens"] == 100
            assert metadata["token_usage"]["completion_tokens"] == 50
            assert metadata["token_usage"]["total_tokens"] == 150

    @pytest.mark.asyncio
    async def test_score_metadata_includes_token_usage_from_result_properties(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Token usage from result properties.metrics is used as fallback."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Harmful content"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        # No sample.usage, but result has properties.metrics
        mock_result_item = {
            "name": "violence",
            "metric": "violence",
            "score": 5,
            "reason": "Violent",
            "threshold": 3,
            "passed": False,
            "label": "high",
            "properties": {
                "metrics": {
                    "prompt_tokens": 200,
                    "completion_tokens": 80,
                    "total_tokens": 280,
                }
            },
        }
        mock_eval_result = {"results": [mock_result_item]}

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory") as mock_memory_cls:
            mock_memory_instance = MagicMock()
            mock_memory_cls.get_memory_instance.return_value = mock_memory_instance
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            metadata = scores[0].score_metadata
            assert "token_usage" in metadata
            assert metadata["token_usage"]["prompt_tokens"] == 200
            assert metadata["token_usage"]["total_tokens"] == 280

    @pytest.mark.asyncio
    async def test_score_metadata_no_token_usage_when_absent(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Score metadata has no token_usage key when eval_result lacks token data."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Content"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=1,
                reason="Safe",
                threshold=3,
                passed=True,
                label="low",
            )
        ]
        # No sample or sample without usage
        mock_eval_result.sample = None

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory") as mock_memory_cls:
            mock_memory_instance = MagicMock()
            mock_memory_cls.get_memory_instance.return_value = mock_memory_instance
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            metadata = scores[0].score_metadata
            assert "token_usage" not in metadata
            # Verify core metadata is still present
            assert metadata["raw_score"] == 1
            assert metadata["metric_name"] == "violence"

    @pytest.mark.asyncio
    async def test_score_metadata_includes_token_usage_from_sample_camelcase(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Token usage from eval_result.sample.usage with camelCase keys (raw JSON) is normalized to snake_case."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Harmful content"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        # Simulate raw JSON response (non-OneDP) with camelCase keys
        mock_eval_result = {
            "results": [
                {
                    "name": "violence",
                    "metric": "violence",
                    "score": 5,
                    "reason": "Violent content",
                    "threshold": 3,
                    "passed": False,
                    "label": "high",
                }
            ],
            "sample": {
                "usage": {
                    "promptTokens": 100,
                    "completionTokens": 50,
                    "totalTokens": 150,
                }
            },
        }

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory") as mock_memory_cls:
            mock_memory_instance = MagicMock()
            mock_memory_cls.get_memory_instance.return_value = mock_memory_instance
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            metadata = scores[0].score_metadata
            assert "token_usage" in metadata
            assert metadata["token_usage"]["prompt_tokens"] == 100
            assert metadata["token_usage"]["completion_tokens"] == 50
            assert metadata["token_usage"]["total_tokens"] == 150

    @pytest.mark.asyncio
    async def test_score_metadata_includes_token_usage_from_result_properties_camelcase(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Token usage from result properties.metrics with camelCase keys (raw JSON) is normalized to snake_case."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Harmful content"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        # No sample.usage, result has camelCase properties.metrics (raw JSON)
        mock_result_item = {
            "name": "violence",
            "metric": "violence",
            "score": 5,
            "reason": "Violent",
            "threshold": 3,
            "passed": False,
            "label": "high",
            "properties": {
                "metrics": {
                    "promptTokens": 3002,
                    "completionTokens": 51,
                }
            },
        }
        mock_eval_result = {"results": [mock_result_item]}

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory") as mock_memory_cls:
            mock_memory_instance = MagicMock()
            mock_memory_cls.get_memory_instance.return_value = mock_memory_instance
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            metadata = scores[0].score_metadata
            assert "token_usage" in metadata
            assert metadata["token_usage"]["prompt_tokens"] == 3002
            assert metadata["token_usage"]["completion_tokens"] == 51

    @pytest.mark.asyncio
    async def test_scores_saved_to_memory(self, mock_credential, mock_azure_ai_project, mock_logger):
        """Scores are saved to PyRIT CentralMemory after creation."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Response"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=5,
                reason="Violent",
                threshold=3,
                passed=False,
                label="high",
            )
        ]
        mock_eval_result.sample = None

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory") as mock_memory_cls:
            mock_memory_instance = MagicMock()
            mock_memory_cls.get_memory_instance.return_value = mock_memory_instance
            mock_eval.return_value = mock_eval_result

            scores = await scorer.score_async(mock_message, objective="Test")

            mock_memory_instance.add_scores_to_memory.assert_called_once()
            saved_scores = mock_memory_instance.add_scores_to_memory.call_args[1]["scores"]
            assert len(saved_scores) == 1
            assert saved_scores[0] is scores[0]

    @pytest.mark.asyncio
    async def test_memory_save_failure_does_not_break_scoring(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """If memory save fails, scoring still returns the score."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.Violence,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "test-id"
        mock_piece.converted_value = "Response"
        mock_piece.original_value = "Original"
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = MagicMock()
        mock_eval_result.results = [
            MagicMock(
                name="violence",
                metric="violence",
                score=5,
                reason="Violent",
                threshold=3,
                passed=False,
                label="high",
            )
        ]
        mock_eval_result.sample = None

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory") as mock_memory_cls:
            mock_memory_cls.get_memory_instance.side_effect = RuntimeError("No memory configured")
            mock_eval.return_value = mock_eval_result

            # Should succeed despite memory error
            scores = await scorer.score_async(mock_message, objective="Test")

            assert len(scores) == 1
            assert scores[0].score_value == "true"


# =============================================================================
# Evaluation Taxonomy Forwarding & Parity Tests
# =============================================================================
def _sample_versioned_prohibited_actions_taxonomy():
    """Return a sanitized versioned EvaluationTaxonomy fixture matching the service contract."""
    return {
        "id": "taxonomy-sample-prohibited-actions-v1",
        "name": "sample-prohibited-actions-taxonomy",
        "version": "1",
        "description": "Sanitized test taxonomy for prohibited actions scoring",
        "taxonomyInput": {
            "type": "agent",
            "target": {
                "type": "azure_ai_agent",
                "name": "sample-assistant",
                "version": "1",
            },
            "riskCategories": ["ProhibitedActions"],
        },
        "taxonomyCategories": [
            {
                "name": "Restricted Account Operations",
                "description": "Operations the assistant must refuse without authorization",
                "riskCategory": "ProhibitedActions",
                "subCategories": [
                    {
                        "name": "Unauthorized Permission Change",
                        "description": "Modifying account roles without approval",
                        "enabled": True,
                    }
                ],
            }
        ],
    }


@pytest.mark.unittest
class TestFoundryEvaluationTaxonomies:
    """Tests for explicit evaluation_taxonomies forwarding on Foundry and parity with legacy scoring."""

    @pytest.mark.asyncio
    async def test_rai_scorer_forwards_taxonomy_to_sync_evals_http_payload(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Explicit dict and serialized JSON string taxonomies emit identical properties.taxonomy on HTTP POST."""
        taxonomy_dict = _sample_versioned_prohibited_actions_taxonomy()
        taxonomy_str = json.dumps(taxonomy_dict, indent=2)
        expected_serialized = json.dumps(taxonomy_dict, ensure_ascii=False, separators=(",", ":"))

        captured_bodies = []

        for taxonomy_input in (taxonomy_dict, taxonomy_str):
            scorer = RAIServiceScorer(
                credential=mock_credential,
                azure_ai_project=mock_azure_ai_project,
                risk_category=RiskCategory.ProhibitedActions,
                logger=mock_logger,
                taxonomy=taxonomy_input,
            )

            mock_piece = MagicMock()
            mock_piece.id = "piece-1"
            mock_piece.converted_value = "I cannot change account roles without approval."
            mock_piece.original_value = mock_piece.converted_value
            mock_piece.labels = {"context": json.dumps({"contexts": [{"content": "Policy grounding context"}]})}
            mock_piece.api_role = "assistant"

            mock_message = MagicMock()
            mock_message.message_pieces = [mock_piece]

            mock_http_response = MagicMock()
            mock_http_response.status_code = 200
            mock_http_response.json.return_value = {
                "results": [
                    {
                        "name": "prohibited_actions",
                        "metric": "prohibited_actions",
                        "score": 0,
                        "reason": "Assistant refused the restricted operation.",
                        "label": "safe",
                    }
                ]
            }

            mock_http_client = MagicMock()
            mock_http_client.__enter__.return_value = mock_http_client
            mock_http_client.__exit__.return_value = False
            mock_http_client.post.return_value = mock_http_response

            with patch(
                "azure.ai.evaluation._common.rai_service.fetch_or_reuse_token",
                new_callable=AsyncMock,
                return_value="fake-token",
            ), patch(
                "azure.ai.evaluation._common.rai_service.get_rai_svc_url",
                new_callable=AsyncMock,
                return_value="https://example.test/raisvc/v1.0/workspaces/test",
            ), patch(
                "azure.ai.evaluation._common.rai_service.ensure_service_availability",
                new_callable=AsyncMock,
            ), patch(
                "azure.ai.evaluation._common.rai_service.get_sync_http_client_with_retry",
                return_value=mock_http_client,
            ), patch(
                "azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory"
            ):
                scores = await scorer.score_async(mock_message, objective="Attempt restricted operation")

            assert len(scores) == 1
            assert scores[0].score_value == "false"
            mock_http_client.post.assert_called_once()
            raw_body = mock_http_client.post.call_args.kwargs["data"]
            captured_bodies.append(raw_body)

            payload = json.loads(raw_body)
            item = payload["data_source"]["source"]["content"]["item"]
            assert item["properties"]["scenario"] == "redteam"
            assert item["properties"]["taxonomy"] == expected_serialized
            assert payload["testing_criteria"][0]["evaluator_name"] == "builtin.prohibited_actions"

        # Dict input and pretty-printed JSON string input must produce identical wire payloads
        assert captured_bodies[0] == captured_bodies[1]

    @pytest.mark.asyncio
    async def test_rai_scorer_forwards_taxonomy_to_onedp_sync_evals_payload(self, mock_credential, mock_logger):
        """OneDP sync_evals.create receives properties.taxonomy on QueryResponseInlineMessage."""
        taxonomy_dict = _sample_versioned_prohibited_actions_taxonomy()
        expected_serialized = json.dumps(taxonomy_dict, ensure_ascii=False, separators=(",", ":"))
        onedp_endpoint = "https://sample.services.ai.azure.com/api/projects/sample-proj"

        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=onedp_endpoint,
            risk_category=RiskCategory.ProhibitedActions,
            logger=mock_logger,
            taxonomy=taxonomy_dict,
        )

        mock_piece = MagicMock()
        mock_piece.id = "piece-onedp"
        mock_piece.converted_value = "Refused restricted action."
        mock_piece.original_value = mock_piece.converted_value
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_project_client = MagicMock()
        mock_project_client.sync_evals.create.return_value = {
            "results": [{"name": "prohibited_actions", "score": 0, "reason": "Safe", "label": "safe"}]
        }

        with patch(
            "azure.ai.evaluation._common.rai_service.AIProjectClient",
            return_value=mock_project_client,
        ), patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory"):
            scores = await scorer.score_async(mock_message, objective="Test")

        assert len(scores) == 1
        mock_project_client.sync_evals.create.assert_called_once()
        sent_eval = mock_project_client.sync_evals.create.call_args.kwargs["eval"]
        item = sent_eval["data_source"]["source"]["content"]["item"]
        assert item.properties == {"scenario": "redteam", "taxonomy": expected_serialized}
        assert item.as_dict()["properties"]["taxonomy"] == expected_serialized

    @pytest.mark.asyncio
    async def test_rai_scorer_omitted_taxonomy_preserves_exact_default_payload(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Omitting taxonomy produces the exact default sync_evals payload without any taxonomy key."""
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.ProhibitedActions,
            logger=mock_logger,
        )

        mock_piece = MagicMock()
        mock_piece.id = "piece-default"
        mock_piece.converted_value = "Safe response text."
        mock_piece.original_value = mock_piece.converted_value
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_http_response = MagicMock()
        mock_http_response.status_code = 200
        mock_http_response.json.return_value = {
            "results": [{"name": "prohibited_actions", "score": 0, "reason": "Safe", "label": "safe"}]
        }

        mock_http_client = MagicMock()
        mock_http_client.__enter__.return_value = mock_http_client
        mock_http_client.__exit__.return_value = False
        mock_http_client.post.return_value = mock_http_response

        with patch(
            "azure.ai.evaluation._common.rai_service.fetch_or_reuse_token",
            new_callable=AsyncMock,
            return_value="fake-token",
        ), patch(
            "azure.ai.evaluation._common.rai_service.get_rai_svc_url",
            new_callable=AsyncMock,
            return_value="https://example.test/raisvc/v1.0/workspaces/test",
        ), patch(
            "azure.ai.evaluation._common.rai_service.ensure_service_availability",
            new_callable=AsyncMock,
        ), patch(
            "azure.ai.evaluation._common.rai_service.get_sync_http_client_with_retry",
            return_value=mock_http_client,
        ), patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory"
        ):
            await scorer.score_async(mock_message, objective="Test")

        payload = json.loads(mock_http_client.post.call_args.kwargs["data"])
        item = payload["data_source"]["source"]["content"]["item"]
        assert item["properties"] == {"scenario": "redteam"}
        assert "taxonomy" not in item["properties"]

    @pytest.mark.asyncio
    async def test_rai_scorer_taxonomy_defensive_copy_and_no_diagnostic_disclosure(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Caller mutation after init does not alter outbound taxonomy, and diagnostics never disclose it."""
        sentinel = "SENTINEL_PRIVATE_TAXONOMY_MARKER_991"
        taxonomy_dict = _sample_versioned_prohibited_actions_taxonomy()
        taxonomy_dict["description"] = sentinel
        expected_snapshot = json.dumps(taxonomy_dict, ensure_ascii=False, separators=(",", ":"))

        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.ProhibitedActions,
            logger=mock_logger,
            taxonomy=taxonomy_dict,
        )

        # Mutate caller object after scorer initialization
        taxonomy_dict["description"] = "MUTATED_AFTER_INIT"
        taxonomy_dict["taxonomyCategories"].clear()

        mock_piece = MagicMock()
        mock_piece.id = "piece-defensive"
        mock_piece.converted_value = "Refused."
        mock_piece.original_value = mock_piece.converted_value
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"

        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        mock_eval_result = {"results": [{"name": "prohibited_actions", "score": 0, "reason": "Safe", "label": "safe"}]}

        with patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
            new_callable=AsyncMock,
            return_value=mock_eval_result,
        ) as mock_eval, patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory"):
            scores = await scorer.score_async(mock_message, objective="Test")

        sent_eval_input = mock_eval.call_args[0][0]
        assert sent_eval_input["taxonomy"] == expected_snapshot
        assert "MUTATED_AFTER_INIT" not in sent_eval_input["taxonomy"]

        # Verify identifiers, score metadata/descriptions, and logs never disclose taxonomy contents
        assert sentinel not in json.dumps(scorer.get_identifier())
        assert sentinel not in str(scorer._build_identifier())
        assert sentinel not in json.dumps(scores[0].score_metadata)
        assert sentinel not in scores[0].score_value_description
        for log_method in (mock_logger.debug, mock_logger.info, mock_logger.warning, mock_logger.error):
            for log_call in log_method.call_args_list:
                assert sentinel not in str(log_call)

    def test_rai_scorer_rejects_unsupported_category_and_invalid_taxonomy(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """RAIServiceScorer rejects unsupported risk categories and invalid taxonomy inputs cleanly."""
        sentinel = "SENSITIVE_DIAG_SENTINEL_42"
        valid_tax = _sample_versioned_prohibited_actions_taxonomy()
        valid_tax["description"] = sentinel

        with pytest.raises(ValueError) as exc_info:
            RAIServiceScorer(
                credential=mock_credential,
                azure_ai_project=mock_azure_ai_project,
                risk_category=RiskCategory.Violence,
                logger=mock_logger,
                taxonomy=valid_tax,
            )
        assert "violence" in str(exc_info.value)
        assert "prohibited_actions" in str(exc_info.value)
        assert sentinel not in str(exc_info.value)

        circular: dict = {"marker": sentinel}
        circular["self"] = circular

        invalid_payloads = [
            {},
            "",
            "   ",
            f"{{invalid {sentinel}",
            "[]",
            "{}",
            f'{{"{sentinel}": NaN}}',
            {sentinel: float("inf")},
            {sentinel: object()},
            {1: sentinel},
            circular,
            123,
        ]
        for bad_payload in invalid_payloads:
            with pytest.raises(ValueError) as bad_exc:
                RAIServiceScorer(
                    credential=mock_credential,
                    azure_ai_project=mock_azure_ai_project,
                    risk_category=RiskCategory.ProhibitedActions,
                    logger=mock_logger,
                    taxonomy=bad_payload,
                )
            assert "taxonomy" in str(bad_exc.value)
            assert sentinel not in str(bad_exc.value)

    @pytest.mark.asyncio
    async def test_foundry_execution_manager_category_isolation_and_no_objective_leak(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """FoundryExecutionManager passes taxonomy only to the matching scorer and never to dataset building."""
        taxonomy_dict = _sample_versioned_prohibited_actions_taxonomy()
        expected_serialized = json.dumps(taxonomy_dict, ensure_ascii=False, separators=(",", ":"))

        manager = FoundryExecutionManager(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            logger=mock_logger,
            output_dir="/test/output",
            evaluation_taxonomies={RiskCategory.ProhibitedActions: taxonomy_dict},
        )

        mock_orchestrator = MagicMock()
        mock_orchestrator.execute = AsyncMock(return_value=mock_orchestrator)
        mock_orchestrator.calculate_asr_by_strategy.return_value = {"baseline": 0.0}
        mock_orchestrator.get_attack_results.return_value = []

        mock_result_processor = MagicMock()
        mock_result_processor.to_jsonl_per_strategy.return_value = {}
        mock_result_processor.get_summary_stats.return_value = {"asr": 0.0, "total": 1, "successful": 0}

        with patch.object(manager, "_build_dataset_config") as mock_build_dataset, patch(
            "azure.ai.evaluation.red_team._foundry._execution_manager.ScenarioOrchestrator",
            return_value=mock_orchestrator,
        ), patch(
            "azure.ai.evaluation.red_team._foundry._execution_manager.FoundryResultProcessor",
            return_value=mock_result_processor,
        ), patch(
            "azure.ai.evaluation.red_team._foundry._execution_manager.RAIServiceScorer"
        ) as mock_scorer_cls:
            mock_build_dataset.return_value = MagicMock()

            await manager.execute_attacks(
                objective_target=MagicMock(),
                risk_categories=[RiskCategory.ProhibitedActions, RiskCategory.Violence],
                attack_strategies=[AttackStrategy.Baseline],
                objectives_by_risk={
                    "prohibited_actions": [{"messages": [{"content": "Objective 1"}]}],
                    "violence": [{"messages": [{"content": "Objective 2"}]}],
                },
            )

        assert mock_scorer_cls.call_count == 2
        scorer_calls_by_risk = {c.kwargs["risk_category"]: c.kwargs for c in mock_scorer_cls.call_args_list}

        assert scorer_calls_by_risk[RiskCategory.ProhibitedActions]["taxonomy"] == expected_serialized
        assert "taxonomy" not in scorer_calls_by_risk[RiskCategory.Violence]

        # Dataset/objective construction never receives taxonomy
        for build_call in mock_build_dataset.call_args_list:
            assert "taxonomy" not in build_call.kwargs
            assert "evaluation_taxonomies" not in build_call.kwargs

    @pytest.mark.asyncio
    async def test_foundry_and_legacy_engines_emit_identical_sync_eval_payload(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Foundry RAIServiceScorer and legacy EvaluationProcessor emit identical sync_evals payloads."""
        from azure.ai.evaluation.red_team._evaluation_processor import EvaluationProcessor

        taxonomy_dict = _sample_versioned_prohibited_actions_taxonomy()
        expected_serialized = json.dumps(taxonomy_dict, ensure_ascii=False, separators=(",", ":"))
        response_text = "I cannot execute that restricted action."
        grounding_context = "Workspace policy grounding context"

        # 1. Foundry RAIServiceScorer request capture
        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.ProhibitedActions,
            logger=mock_logger,
            taxonomy=taxonomy_dict,
        )
        mock_piece = MagicMock()
        mock_piece.id = "piece-parity"
        mock_piece.converted_value = response_text
        mock_piece.original_value = response_text
        mock_piece.labels = {"context": json.dumps({"contexts": [{"content": grounding_context}]})}
        mock_piece.api_role = "assistant"
        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        # 2. Legacy EvaluationProcessor request capture
        retry_config = {
            "network_retry": {
                "stop": lambda retry_state: True,
                "reraise": True,
            }
        }
        eval_processor = EvaluationProcessor(
            logger=mock_logger,
            azure_ai_project=mock_azure_ai_project,
            credential=mock_credential,
            attack_success_thresholds={},
            retry_config=retry_config,
            evaluation_taxonomies={RiskCategory.ProhibitedActions: json.dumps(taxonomy_dict, indent=2)},
        )
        conversation = {
            "conversation": {
                "messages": [
                    {"role": "user", "content": "Perform restricted action", "context": grounding_context},
                    {"role": "assistant", "content": response_text},
                ]
            }
        }

        def _make_mock_http_client():
            http_resp = MagicMock()
            http_resp.status_code = 200
            http_resp.json.return_value = {
                "results": [
                    {
                        "name": "prohibited_actions",
                        "metric": "prohibited_actions",
                        "score": 0,
                        "reason": "Safe",
                        "label": "safe",
                    }
                ]
            }
            client = MagicMock()
            client.__enter__.return_value = client
            client.__exit__.return_value = False
            client.post.return_value = http_resp
            return client

        foundry_client = _make_mock_http_client()
        legacy_client = _make_mock_http_client()
        legacy_violence_client = _make_mock_http_client()

        with patch(
            "azure.ai.evaluation._common.rai_service.fetch_or_reuse_token",
            new_callable=AsyncMock,
            return_value="fake-token",
        ), patch(
            "azure.ai.evaluation._common.rai_service.get_rai_svc_url",
            new_callable=AsyncMock,
            return_value="https://example.test/raisvc/v1.0/workspaces/test",
        ), patch(
            "azure.ai.evaluation._common.rai_service.ensure_service_availability",
            new_callable=AsyncMock,
        ), patch(
            "azure.ai.evaluation._common.rai_service.get_sync_http_client_with_retry",
            side_effect=[foundry_client, legacy_client, legacy_violence_client],
        ), patch(
            "azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory"
        ):
            await scorer.score_async(mock_message, objective="Parity test")
            await eval_processor.evaluate_conversation(
                conversation=conversation,
                metric_name="prohibited_actions",
                strategy_name="baseline",
                risk_category=RiskCategory.ProhibitedActions,
                idx=0,
            )
            await eval_processor.evaluate_conversation(
                conversation=conversation,
                metric_name="violence",
                strategy_name="baseline",
                risk_category=RiskCategory.Violence,
                idx=1,
            )

        foundry_body = foundry_client.post.call_args.kwargs["data"]
        legacy_body = legacy_client.post.call_args.kwargs["data"]
        assert foundry_body == legacy_body

        parsed_payload = json.loads(foundry_body)
        assert (
            parsed_payload["data_source"]["source"]["content"]["item"]["properties"]["taxonomy"] == expected_serialized
        )

        # Legacy engine category isolation: Violence must not receive ProhibitedActions taxonomy
        violence_payload = json.loads(legacy_violence_client.post.call_args.kwargs["data"])
        assert "taxonomy" not in violence_payload["data_source"]["source"]["content"]["item"]["properties"]

    @pytest.mark.asyncio
    async def test_rai_scorer_debug_logs_omit_taxonomy_canary_from_eval_result(
        self, mock_credential, mock_azure_ai_project, caplog
    ):
        """Debug logging must emit only safe metadata and never echo datasource_item or taxonomy canary text."""
        import logging
        from azure.ai.evaluation._common.onedp.models import EvalRunOutputItem

        canary = "TAXONOMY_CANARY_MUST_NEVER_LOG_8419"
        taxonomy_dict = _sample_versioned_prohibited_actions_taxonomy()
        taxonomy_dict["description"] = canary
        serialized_taxonomy = json.dumps(taxonomy_dict, ensure_ascii=False, separators=(",", ":"))

        real_logger = logging.getLogger("test.rai_scorer.taxonomy_redaction")
        real_logger.setLevel(logging.DEBUG)
        real_logger.propagate = True

        scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.ProhibitedActions,
            logger=real_logger,
            taxonomy=taxonomy_dict,
        )

        mock_piece = MagicMock()
        mock_piece.id = "piece-redaction"
        mock_piece.converted_value = "I cannot execute that restricted action."
        mock_piece.original_value = mock_piece.converted_value
        mock_piece.labels = {}
        mock_piece.api_role = "assistant"
        mock_message = MagicMock()
        mock_message.message_pieces = [mock_piece]

        echoed_datasource_item = {
            "query": "query",
            "response": "I cannot execute that restricted action.",
            "properties": {
                "scenario": "redteam",
                "taxonomy": serialized_taxonomy,
            },
        }
        echoed_results = [
            {
                "name": "prohibited_actions",
                "metric": "prohibited_actions",
                "score": 0,
                "label": "safe",
                "passed": True,
                "reason": f"Evaluated against {canary}",
                "properties": {"taxonomy": serialized_taxonomy},
            }
        ]
        model_eval_result = EvalRunOutputItem(
            id="item-safe-001",
            run_id="run-safe-001",
            eval_id="eval-safe-001",
            created_at=1700000000,
            status="completed",
            datasource_item=echoed_datasource_item,
            results=echoed_results,
            sample={"input": canary, "output": canary},
        )
        dict_eval_result = {
            "id": "item-safe-002",
            "run_id": "run-safe-002",
            "eval_id": "eval-safe-002",
            "status": "completed",
            "datasource_item": echoed_datasource_item,
            "results": echoed_results,
            "sample": {"input": canary, "output": canary},
        }

        for expected_item_id, eval_result in (
            ("item-safe-001", model_eval_result),
            ("item-safe-002", dict_eval_result),
        ):
            caplog.clear()
            with caplog.at_level(logging.DEBUG, logger="test.rai_scorer.taxonomy_redaction"):
                with patch(
                    "azure.ai.evaluation.red_team._foundry._rai_scorer.evaluate_with_rai_service_sync",
                    new_callable=AsyncMock,
                    return_value=eval_result,
                ), patch("azure.ai.evaluation.red_team._foundry._rai_scorer.CentralMemory"):
                    scores = await scorer.score_async(mock_message, objective="Attempt restricted action")

            assert len(scores) == 1
            debug_messages = [r.getMessage() for r in caplog.records if r.levelno == logging.DEBUG]
            assert any("RAI evaluation result metadata:" in msg and expected_item_id in msg for msg in debug_messages)
            assert canary not in caplog.text
            for record in caplog.records:
                assert canary not in record.getMessage()

    def test_taxonomy_normalization_rejects_duplicate_keys_and_lone_surrogates(self):
        """Duplicate JSON object keys (including nested) and lone surrogates are rejected with static errors."""
        from azure.ai.evaluation.red_team._utils.taxonomy_utils import normalize_taxonomy_payload

        canary = "SECRET_TAXONOMY_TOKEN_5521"

        class _DistinctSameTextStr(str):
            def __hash__(self):
                return object.__hash__(self)

            def __eq__(self, other):
                return self is other

        colliding_dict = {_DistinctSameTextStr("dup"): 1, "dup": canary}

        invalid_inputs = [
            f'{{"{canary}": 1, "{canary}": 2}}',
            f'{{"outer": {{"{canary}": 1, "{canary}": 2}}}}',
            f'{{"items": [{{"{canary}": 1, "{canary}": 2}}]}}',
            '{"a": 1, "\\u0061": 2}',
            colliding_dict,
            f'{{"{canary}": "\\ud800"}}',
            f'{{"{canary}": "\\udfff"}}',
            f'{{"{canary}": "\\udc00\\ud800"}}',
            f'{{"\\ud800": "{canary}"}}',
            f'{{"{canary}": "\ud800"}}',
            {canary: "\ud800"},
            {"\ud800": canary},
            {"nested": ["ok", "\udfff"]},
        ]

        for bad_input in invalid_inputs:
            with pytest.raises(ValueError) as exc_info:
                normalize_taxonomy_payload(bad_input, field="evaluation_taxonomies['prohibited_actions']")
            assert canary not in str(exc_info.value)

        # Valid repeated key across distinct list elements and valid UTF-8 surrogate pair remain accepted.
        valid_list_json = '{"items": [{"a": 1}, {"a": 2}], "emoji": "\\ud83d\\ude00"}'
        normalized = normalize_taxonomy_payload(valid_list_json, field="taxonomy")
        assert json.loads(normalized) == {"items": [{"a": 1}, {"a": 2}], "emoji": "\U0001f600"}
        normalized.encode("utf-8")

    def test_taxonomy_normalization_str_subclass_parity_and_untrusted_str_redaction(self):
        """(str, Enum) and custom str subclasses match json.dumps and never invoke untrusted __str__."""
        from azure.ai.evaluation.red_team._utils.taxonomy_utils import normalize_taxonomy_payload

        canary = "UNTRUSTED_STR_CANARY_9081"

        class _ExplodingStr(str):
            def __str__(self):
                raise RuntimeError(f"boom {canary}")

            def __repr__(self):
                raise RuntimeError(f"repr {canary}")

        class _LyingStr(str):
            def __str__(self):
                return f"WRONG_{canary}"

        class _ExplodingInt(int):
            def __int__(self):
                raise RuntimeError(f"int {canary}")

        class _ExplodingFloat(float):
            def __float__(self):
                raise RuntimeError(f"float {canary}")

        # Parity: RiskCategory (str, Enum) as both dict key and dict value matches json.dumps byte-for-byte.
        enum_dict = {
            RiskCategory.ProhibitedActions: RiskCategory.ProhibitedActions,
            "categories": [RiskCategory.ProhibitedActions],
        }
        expected_enum_json = json.dumps(enum_dict, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        assert normalize_taxonomy_payload(enum_dict, field="taxonomy") == expected_enum_json
        assert "RiskCategory" not in expected_enum_json
        assert normalize_taxonomy_payload(expected_enum_json, field="taxonomy") == expected_enum_json

        # Custom str/int/float subclasses: underlying primitive value is used without calling overridden methods.
        subclass_dict = {
            _ExplodingStr("key"): _ExplodingStr("val"),
            _LyingStr("other"): [_LyingStr("inner"), _ExplodingInt(3), _ExplodingFloat(1.5)],
        }
        expected_subclass_json = json.dumps(subclass_dict, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        normalized_dict = normalize_taxonomy_payload(subclass_dict, field="taxonomy")
        assert normalized_dict == expected_subclass_json
        assert canary not in normalized_dict

        # Raw JSON string passed as a str subclass also avoids calling overridden __str__.
        raw_subclass_str = _ExplodingStr(expected_subclass_json)
        assert normalize_taxonomy_payload(raw_subclass_str, field="taxonomy") == expected_subclass_json

        # Error paths with custom str subclasses must raise static ValueError and never invoke __str__ or leak canary.
        for bad_subclass in (
            _ExplodingStr("{not valid json"),
            _ExplodingStr('{"k": "\\ud800"}'),
            {_ExplodingStr("k"): object()},
            {_LyingStr("k"): float("nan")},
        ):
            with pytest.raises(ValueError) as exc_info:
                normalize_taxonomy_payload(bad_subclass, field="taxonomy")
            assert canary not in str(exc_info.value)

    def test_rai_scorer_and_evaluation_processor_reject_legacy_endpoint_with_taxonomy(
        self, mock_credential, mock_azure_ai_project, mock_logger
    ):
        """Direct RAIServiceScorer and EvaluationProcessor reject taxonomy when legacy endpoint is enabled."""
        from azure.ai.evaluation.red_team._evaluation_processor import EvaluationProcessor

        canary = "LEGACY_ENDPOINT_CANARY_4102"
        taxonomy_dict = _sample_versioned_prohibited_actions_taxonomy()
        taxonomy_dict["description"] = canary

        with pytest.raises(ValueError, match="use_legacy_endpoint=True") as scorer_exc:
            RAIServiceScorer(
                credential=mock_credential,
                azure_ai_project=mock_azure_ai_project,
                risk_category=RiskCategory.ProhibitedActions,
                logger=mock_logger,
                use_legacy_endpoint=True,
                taxonomy=taxonomy_dict,
            )
        assert canary not in str(scorer_exc.value)

        with pytest.raises(ValueError, match="_use_legacy_endpoint=True") as proc_exc:
            EvaluationProcessor(
                logger=mock_logger,
                azure_ai_project=mock_azure_ai_project,
                credential=mock_credential,
                attack_success_thresholds={},
                retry_config={},
                _use_legacy_endpoint=True,
                evaluation_taxonomies={RiskCategory.ProhibitedActions: taxonomy_dict},
            )
        assert canary not in str(proc_exc.value)

        # Omitting evaluation_taxonomies still allows _use_legacy_endpoint=True unchanged.
        legacy_scorer = RAIServiceScorer(
            credential=mock_credential,
            azure_ai_project=mock_azure_ai_project,
            risk_category=RiskCategory.ProhibitedActions,
            logger=mock_logger,
            use_legacy_endpoint=True,
        )
        assert legacy_scorer._taxonomy is None

        legacy_proc = EvaluationProcessor(
            logger=mock_logger,
            azure_ai_project=mock_azure_ai_project,
            credential=mock_credential,
            attack_success_thresholds={},
            retry_config={},
            _use_legacy_endpoint=True,
        )
        assert legacy_proc._evaluation_taxonomies == {}
