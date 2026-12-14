# pylint: disable=line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Customize generated code here.

Follow our quickstart for examples: https://aka.ms/azsdk/python/dpcodegen/python/customize
"""

from collections.abc import MutableMapping
from typing import Final, FrozenSet, List, Dict, Mapping, Optional, Any, Tuple
from azure.core.polling import LROPoller, AsyncLROPoller, PollingMethod, AsyncPollingMethod
from azure.core.polling.base_polling import (
    OperationFailed,
    _raise_if_bad_http_status_and_method,
)
from azure.core.utils import case_insensitive_dict
from .._utils.model_base import rest_field
from .._utils.polling import AIProjectsLROBasePolling, AsyncAIProjectsLROBasePolling
from ._patch_evaluation_typeddicts import (
    AzureAIAgentTargetParam,
    AzureAIBenchmarkPreviewEvalRunDataSource,
    AzureAIDataSourceConfig,
    AzureAIModelTargetParam,
    AzureAIResponsesEvalRunDataSource,
    EvalCsvFileIdSource,
    EvalCsvRunDataSource,
    TestingCriterionAzureAIEvaluator,
    ModelSamplingConfigParam,
    RedTeamEvalRunDataSource,
    ResponseRetrievalItemGenerationParams,
    TargetCompletionEvalRunDataSource,
    ToolDescriptionParam,
    TracesPreviewEvalRunDataSource,
)
from . import _models
from ._models import CustomCredential as CustomCredentialGenerated
from ..models import (
    AgentInsightRunResult,
    AgentOptimizationJobResult,
    DataGenerationJobResult,
    EvaluatorVersion,
    MemoryStoreUpdateCompletedResult,
    MemoryStoreUpdateResult,
)
from ._enums import _FoundryFeaturesOptInKeys, _AgentDefinitionOptInKeys

_FOUNDRY_FEATURES_HEADER_NAME: Final[str] = "Foundry-Features"
"""The HTTP header name used to opt in to Foundry preview features."""

_PREVIEW_FEATURE_REQUIRED_CODE: Final = "preview_feature_required"
_PREVIEW_FEATURE_ADDED_ERROR_MESSAGE: Final = (
    '\n**Python SDK users**: This operation requires you to set "allow_preview=True" '
    "when calling the AIProjectClient constructor. "
    "\nNote that preview features are under development and subject to change. They should not be used in production environments."
)
_AGENT_OPERATION_FEATURE_HEADERS: Final[str] = ",".join(
    [
        _AgentDefinitionOptInKeys.A2_A_AGENTS_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.WORKFLOW_AGENTS_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.DRAFT_AGENTS_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.VOICE_AGENTS_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.DIGITAL_WORKER_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.GITHUB_COPILOT_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.SKILLS_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.EGRESS_CREDENTIAL_RULES_V1_PREVIEW.value,
        _AgentDefinitionOptInKeys.MICROSOFT_COPILOT_V1_PREVIEW.value,
        _FoundryFeaturesOptInKeys.MODEL_ROUTER_CONTROLS_V1_PREVIEW.value,
    ]
)

_BETA_OPERATION_FEATURE_HEADERS: Final[dict] = {
    "evaluation_taxonomies": _FoundryFeaturesOptInKeys.EVALUATIONS_V1_PREVIEW.value,
    "evaluators": _FoundryFeaturesOptInKeys.EVALUATIONS_V1_PREVIEW.value,
    "insights": _FoundryFeaturesOptInKeys.INSIGHTS_V1_PREVIEW.value,
    "memory_stores": _FoundryFeaturesOptInKeys.MEMORY_STORES_V1_PREVIEW.value,
    "models": _FoundryFeaturesOptInKeys.MODELS_V1_PREVIEW.value,
    "red_teams": _FoundryFeaturesOptInKeys.RED_TEAMS_V1_PREVIEW.value,
    "routines": _FoundryFeaturesOptInKeys.ROUTINES_V2_PREVIEW.value,
    "schedules": _FoundryFeaturesOptInKeys.SCHEDULES_V1_PREVIEW.value,
    "voice_agents": _AgentDefinitionOptInKeys.VOICE_AGENTS_V1_PREVIEW.value,
}
"""Foundry-Features header values keyed by beta sub-client property name."""


_DATA_GENERATION_JOBS_FEATURE_HEADER: Final[str] = _FoundryFeaturesOptInKeys.DATA_GENERATION_JOBS_V1_PREVIEW.value
"""Foundry-Features header value sent by the data generation job methods on the `.datasets` sub-client."""

_CONNECTION_AUTHORIZATIONS_FEATURE_HEADER: Final[str] = (
    _FoundryFeaturesOptInKeys.CONNECTION_AUTHORIZATIONS_V1_PREVIEW.value
)
"""Foundry-Features header value sent by the connection authorization methods on the `.agents` sub-client."""


def _merge_foundry_features_header(headers: Any, foundry_features_value: str) -> MutableMapping[str, Any]:
    """Return a copy of *headers* whose Foundry-Features header includes *foundry_features_value*.

    A caller-supplied Foundry-Features value is preserved; the new value is appended to it
    (comma-separated) unless it is already present.

    :param headers: Caller-supplied request headers, or None.
    :type headers: Any
    :param foundry_features_value: The Foundry-Features opt-in value to add, e.g. "DataGenerationJobs=V1Preview".
    :type foundry_features_value: str
    :return: A case-insensitive headers dictionary including the merged Foundry-Features header.
    :rtype: MutableMapping[str, Any]
    """
    merged = case_insensitive_dict(headers or {})
    existing = merged.get(_FOUNDRY_FEATURES_HEADER_NAME)
    if not existing:
        merged[_FOUNDRY_FEATURES_HEADER_NAME] = foundry_features_value
        return merged
    values = [value.strip() for value in str(existing).split(",") if value.strip()]
    if foundry_features_value.lower() not in (value.lower() for value in values):
        values.append(foundry_features_value)
    merged[_FOUNDRY_FEATURES_HEADER_NAME] = ",".join(values)
    return merged


def _has_header_case_insensitive(headers: Any, header_name: str) -> bool:
    """Return True if headers already contains the provided header name.

    :param headers: The headers mapping to search.
    :type headers: Any
    :param header_name: The header name to look for (case-insensitive).
    :type header_name: str
    :return: True if the header is present, False otherwise.
    :rtype: bool
    """
    try:
        header_name_lower = header_name.lower()
        return any(str(key).lower() == header_name_lower for key in headers)
    except Exception:  # pylint: disable=broad-except
        return False


# TypeSpec's Live tools are an anonymous union, not a model hierarchy. Even after adding the MCP
# properties, typespec-python 0.63.13 tries the first member on read and its constructor rewrites
# every discriminator to "function". Keep the generated API and dispatch just these two lists.
# Remove once the emitter preserves tool types in test_voice_agent_live_models.py without this patch.
_LIVE_TOOL_MODELS = {
    "function": _models.LiveFunctionToolInputParam,
    "web_search": _models.LiveWebSearchToolInputParam,
    "file_search": _models.LiveFileSearchToolInputParam,
    "code_interpreter": _models.LiveCodeInterpreterToolInputParam,
    "shell": _models.LiveHostedShellToolInputParam,
    "image_generation": _models.LiveImageGenerationToolInputParam,
    "mcp": _models.LiveMCPToolInputParam,
    "toolbox": _models.LiveToolboxToolInputParam,
    "custom": _models.LiveCustomToolInputParam,
    "namespace": _models.LiveNamespaceToolInputParam,
    "tool_search": _models.LiveToolSearchToolInputParam,
    "programmatic_tool_calling": _models.LiveProgrammaticToolInputParam,
    "computer": _models.LiveComputerToolInputParam,
    "apply_patch": _models.LiveApplyPatchToolInputParam,
}


def _live_tools(items: list[Any]) -> list[Any]:
    """Restore known tools by their wire type, leaving future types and constructed models intact.

    :param items: Live Responses tool declarations from a definition or session update.
    :type items: list[Any]
    :return: The same declarations with recognized mappings converted to their concrete models.
    :rtype: list[Any]
    """
    result = []
    for item in items:
        kind = item.get("type") if isinstance(item, Mapping) else None
        model = _LIVE_TOOL_MODELS.get(kind) if isinstance(kind, str) else None
        result.append(model(item) if model and not isinstance(item, model) else item)
    return result


class CustomCredential(CustomCredentialGenerated, discriminator="CustomKeys"):
    """Custom credential definition.

    :ivar type: The credential type. Always equals CredentialType.CUSTOM. Required.
    :vartype type: str or ~azure.ai.projects.models.CredentialType
    :ivar credential_keys: The secret custom credential keys. Required.
    :vartype credential_keys: dict[str, str]
    """

    credential_keys: Dict[str, str]
    """The secret custom credential keys. Required."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        # Fix for GitHub issue https://github.com/Azure/azure-sdk-for-net/issues/52355
        # Although the issue was filed on C# Projects SDK, the same problem exists in Python SDK.
        # Assume your Foundry project has a connection of type `Custom`, named "test_custom_connection",
        # and you defined two public and two secrete (private) keys. When you get the connection, the response
        # payload will look something like this:
        #     {
        #         "name": "test_custom_connection",
        #         "id": "/subscriptions/.../connections/test_custom_connection",
        #         "type": "CustomKeys",
        #         "target": "_",
        #         "isDefault": true,
        #         "credentials": {
        #             "nameofprivatekey1": "PrivateKey1",
        #             "nameofprivatekey2": "PrivateKey2",
        #             "type": "CustomKeys"
        #         },
        #         "metadata": {
        #             "NameOfPublicKey1": "PublicKey1",
        #             "NameOfPublicKey2": "PublicKey2"
        #         }
        #     }
        # We would like to add a new Dict property on the Python `credentials` object, named `credential_keys`,
        # to hold all the secret keys. This is done by the line below.
        if args and isinstance(args[0], Mapping):
            self.credential_keys = {k: v for k, v in args[0].items() if k != "type"}
        else:
            self.credential_keys = {}


_FINISHED: Final[FrozenSet[str]] = frozenset(["completed", "superseded", "failed"])
_FAILED: Final[FrozenSet[str]] = frozenset(["failed"])


class _UpdateMemoriesLROPollingMethod(AIProjectsLROBasePolling):
    """A custom polling method implementation for Memory Store updates."""

    @property
    def _current_body(self) -> MemoryStoreUpdateResult:
        try:
            return MemoryStoreUpdateResult(self._pipeline_response.http_response.json())
        except Exception:  # pylint: disable=broad-exception-caught
            return MemoryStoreUpdateResult()  # type: ignore[call-overload]

    def finished(self) -> bool:
        """Is this polling finished?

        :return: True/False for whether polling is complete.
        :rtype: bool
        """
        return self._finished(self.status())

    @staticmethod
    def _finished(status) -> bool:
        if hasattr(status, "value"):
            status = status.value
        return str(status).lower() in _FINISHED

    @staticmethod
    def _failed(status) -> bool:
        if hasattr(status, "value"):
            status = status.value
        return str(status).lower() in _FAILED

    def get_continuation_token(self) -> str:
        return self._current_body.update_id

    # pylint: disable=arguments-differ
    def from_continuation_token(self, continuation_token: str, **kwargs: Any) -> Tuple:  # type: ignore[override]
        try:
            client = kwargs["client"]
        except KeyError as exc:
            raise ValueError("Need kwarg 'client' to be recreated from continuation_token") from exc

        try:
            deserialization_callback = kwargs["deserialization_callback"]
        except KeyError as exc:
            raise ValueError("Need kwarg 'deserialization_callback' to be recreated from continuation_token") from exc

        return client, continuation_token, deserialization_callback

    def _poll(self) -> None:
        """Poll status of operation so long as operation is incomplete and
        we have an endpoint to query.

        :raises: OperationFailed if operation status 'Failed' or 'Canceled'.
        :raises: BadStatus if response status invalid.
        :raises: BadResponse if response invalid.
        """

        if not self.finished():
            self.update_status()
        while not self.finished():
            self._delay()
            self.update_status()

        if self._failed(self.status()):
            raise OperationFailed("Operation failed or canceled")

        final_get_url = self._operation.get_final_get_url(self._pipeline_response)
        if final_get_url:
            self._pipeline_response = self.request_status(final_get_url)
            _raise_if_bad_http_status_and_method(self._pipeline_response.http_response)


class _AsyncUpdateMemoriesLROPollingMethod(AsyncAIProjectsLROBasePolling):
    """A custom polling method implementation for Memory Store updates."""

    @property
    def _current_body(self) -> MemoryStoreUpdateResult:
        try:
            return MemoryStoreUpdateResult(self._pipeline_response.http_response.json())
        except Exception:  # pylint: disable=broad-exception-caught
            return MemoryStoreUpdateResult()  # type: ignore[call-overload]

    def finished(self) -> bool:
        """Is this polling finished?

        :return: True/False for whether polling is complete.
        :rtype: bool
        """
        return self._finished(self.status())

    @staticmethod
    def _finished(status) -> bool:
        if hasattr(status, "value"):
            status = status.value
        return str(status).lower() in _FINISHED

    @staticmethod
    def _failed(status) -> bool:
        if hasattr(status, "value"):
            status = status.value
        return str(status).lower() in _FAILED

    def get_continuation_token(self) -> str:
        return self._current_body.update_id

    # pylint: disable=arguments-differ
    def from_continuation_token(self, continuation_token: str, **kwargs: Any) -> Tuple:  # type: ignore[override]
        try:
            client = kwargs["client"]
        except KeyError as exc:
            raise ValueError("Need kwarg 'client' to be recreated from continuation_token") from exc

        try:
            deserialization_callback = kwargs["deserialization_callback"]
        except KeyError as exc:
            raise ValueError("Need kwarg 'deserialization_callback' to be recreated from continuation_token") from exc

        return client, continuation_token, deserialization_callback

    async def _poll(self) -> None:
        """Poll status of operation so long as operation is incomplete and
        we have an endpoint to query.

        :raises: OperationFailed if operation status 'Failed' or 'Canceled'.
        :raises: BadStatus if response status invalid.
        :raises: BadResponse if response invalid.
        """

        if not self.finished():
            await self.update_status()
        while not self.finished():
            await self._delay()
            await self.update_status()

        if self._failed(self.status()):
            raise OperationFailed("Operation failed or canceled")

        final_get_url = self._operation.get_final_get_url(self._pipeline_response)
        if final_get_url:
            self._pipeline_response = await self.request_status(final_get_url)
            _raise_if_bad_http_status_and_method(self._pipeline_response.http_response)


class UpdateMemoriesLROPoller(LROPoller[MemoryStoreUpdateCompletedResult]):
    """Custom LROPoller for Memory Store update operations."""

    _polling_method: "_UpdateMemoriesLROPollingMethod"

    @property
    def update_id(self) -> str:
        """Returns the update ID associated with the long-running update memories operation.

        :return: Returns the update ID.
        :rtype: str
        """
        return self._polling_method._current_body.update_id  # pylint: disable=protected-access

    @property
    def superseded_by(self) -> Optional[str]:
        """Returns the ID of the operation that superseded this update.

        :return: Returns the ID of the superseding operation, if it exists.
        :rtype: Optional[str]
        """
        return (
            self._polling_method._current_body.superseded_by  # pylint: disable=protected-access
            if self._polling_method._current_body  # pylint: disable=protected-access
            else None
        )

    @classmethod
    def from_continuation_token(
        cls, polling_method: PollingMethod[MemoryStoreUpdateCompletedResult], continuation_token: str, **kwargs: Any
    ) -> "UpdateMemoriesLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt
        :type polling_method: ~azure.core.polling.PollingMethod
        :param continuation_token: An opaque continuation token
        :type continuation_token: str
        :return: An instance of UpdateMemoriesLROPoller
        :rtype: UpdateMemoriesLROPoller
        :raises ~azure.core.exceptions.HttpResponseError: If the continuation token is invalid.
        """
        (
            client,
            initial_response,
            deserialization_callback,
        ) = polling_method.from_continuation_token(continuation_token, **kwargs)

        return cls(client, initial_response, deserialization_callback, polling_method)


class AsyncUpdateMemoriesLROPoller(AsyncLROPoller[MemoryStoreUpdateCompletedResult]):
    """Custom AsyncLROPoller for Memory Store update operations."""

    _polling_method: "_AsyncUpdateMemoriesLROPollingMethod"

    @property
    def update_id(self) -> str:
        """Returns the update ID associated with the long-running update memories operation.

        :return: Returns the update ID.
        :rtype: str
        """
        return self._polling_method._current_body.update_id  # pylint: disable=protected-access

    @property
    def superseded_by(self) -> Optional[str]:
        """Returns the ID of the operation that superseded this update.

        :return: Returns the ID of the superseding operation, if it exists.
        :rtype: Optional[str]
        """
        return (
            self._polling_method._current_body.superseded_by  # pylint: disable=protected-access
            if self._polling_method._current_body  # pylint: disable=protected-access
            else None
        )

    @classmethod
    def from_continuation_token(
        cls,
        polling_method: AsyncPollingMethod[MemoryStoreUpdateCompletedResult],
        continuation_token: str,
        **kwargs: Any,
    ) -> "AsyncUpdateMemoriesLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt
        :type polling_method: ~azure.core.polling.PollingMethod
        :param continuation_token: An opaque continuation token
        :type continuation_token: str
        :return: An instance of AsyncUpdateMemoriesLROPoller
        :rtype: AsyncUpdateMemoriesLROPoller
        :raises ~azure.core.exceptions.HttpResponseError: If the continuation token is invalid.
        """
        (
            client,
            initial_response,
            deserialization_callback,
        ) = polling_method.from_continuation_token(continuation_token, **kwargs)

        return cls(client, initial_response, deserialization_callback, polling_method)


class DatasetGenerationLROPoller(LROPoller[DataGenerationJobResult]):
    """Custom LROPoller for data generation job operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        self._job_id = self._get_job_id(initial_response)
        super().__init__(client, initial_response, deserialization_callback, polling_method)

    @staticmethod
    def _get_job_id(initial_response: Any) -> Optional[str]:
        try:
            return initial_response.http_response.json().get("id")
        except (AttributeError, TypeError, ValueError):
            return None

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the data generation job operation.

        The mapping contains a ``job_id`` key whose value is the created data generation job ID.

        :return: A mapping containing the ``job_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"job_id": self._job_id}

    @classmethod
    def from_continuation_token(
        cls, polling_method: PollingMethod[DataGenerationJobResult], continuation_token: str, **kwargs: Any
    ) -> "DatasetGenerationLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.PollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of DatasetGenerationLROPoller.
        :rtype: DatasetGenerationLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


class AsyncDatasetGenerationLROPoller(AsyncLROPoller[DataGenerationJobResult]):
    """Custom AsyncLROPoller for data generation job operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        super().__init__(client, initial_response, deserialization_callback, polling_method)
        self._job_id = DatasetGenerationLROPoller._get_job_id(initial_response)

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the data generation job operation.

        The mapping contains a ``job_id`` key whose value is the created data generation job ID.

        :return: A mapping containing the ``job_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"job_id": self._job_id}

    @classmethod
    def from_continuation_token(
        cls,
        polling_method: AsyncPollingMethod[DataGenerationJobResult],
        continuation_token: str,
        **kwargs: Any,
    ) -> "AsyncDatasetGenerationLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.AsyncPollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of AsyncDatasetGenerationLROPoller.
        :rtype: AsyncDatasetGenerationLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


class EvaluatorGenerationLROPoller(LROPoller[EvaluatorVersion]):
    """Custom LROPoller for evaluator generation job operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        self._job_id = DatasetGenerationLROPoller._get_job_id(initial_response)
        super().__init__(client, initial_response, deserialization_callback, polling_method)

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the evaluator generation job operation.

        The mapping contains a ``job_id`` key whose value is the created evaluator generation job ID.

        :return: A mapping containing the ``job_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"job_id": self._job_id}

    @classmethod
    def from_continuation_token(
        cls, polling_method: PollingMethod[EvaluatorVersion], continuation_token: str, **kwargs: Any
    ) -> "EvaluatorGenerationLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.PollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of EvaluatorGenerationLROPoller.
        :rtype: EvaluatorGenerationLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


class AsyncEvaluatorGenerationLROPoller(AsyncLROPoller[EvaluatorVersion]):
    """Custom AsyncLROPoller for evaluator generation job operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        super().__init__(client, initial_response, deserialization_callback, polling_method)
        self._job_id = DatasetGenerationLROPoller._get_job_id(initial_response)

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the evaluator generation job operation.

        The mapping contains a ``job_id`` key whose value is the created evaluator generation job ID.

        :return: A mapping containing the ``job_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"job_id": self._job_id}

    @classmethod
    def from_continuation_token(
        cls,
        polling_method: AsyncPollingMethod[EvaluatorVersion],
        continuation_token: str,
        **kwargs: Any,
    ) -> "AsyncEvaluatorGenerationLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.AsyncPollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of AsyncEvaluatorGenerationLROPoller.
        :rtype: AsyncEvaluatorGenerationLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


class AgentOptimizationLROPoller(LROPoller[AgentOptimizationJobResult]):
    """Custom LROPoller for agent optimization job operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        self._job_id = DatasetGenerationLROPoller._get_job_id(initial_response)
        super().__init__(client, initial_response, deserialization_callback, polling_method)

    def status(self) -> str:
        """Return the job status using the service spelling ``cancelled``.

        :return: The current job status.
        :rtype: str
        """
        status = super().status()
        return "cancelled" if status.lower() == "canceled" else status

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the agent optimization job operation.

        The mapping contains a ``job_id`` key whose value is the created agent optimization job ID.

        :return: A mapping containing the ``job_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"job_id": self._job_id}

    @classmethod
    def from_continuation_token(
        cls, polling_method: PollingMethod[AgentOptimizationJobResult], continuation_token: str, **kwargs: Any
    ) -> "AgentOptimizationLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.PollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of AgentOptimizationLROPoller.
        :rtype: AgentOptimizationLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


class AsyncAgentOptimizationLROPoller(AsyncLROPoller[AgentOptimizationJobResult]):
    """Custom AsyncLROPoller for agent optimization job operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        super().__init__(client, initial_response, deserialization_callback, polling_method)
        self._job_id = DatasetGenerationLROPoller._get_job_id(initial_response)

    def status(self) -> str:
        """Return the job status using the service spelling ``cancelled``.

        :return: The current job status.
        :rtype: str
        """
        status = super().status()
        return "cancelled" if status.lower() == "canceled" else status

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the agent optimization job operation.

        The mapping contains a ``job_id`` key whose value is the created agent optimization job ID.

        :return: A mapping containing the ``job_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"job_id": self._job_id}

    @classmethod
    def from_continuation_token(
        cls,
        polling_method: AsyncPollingMethod[AgentOptimizationJobResult],
        continuation_token: str,
        **kwargs: Any,
    ) -> "AsyncAgentOptimizationLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.AsyncPollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of AsyncAgentOptimizationLROPoller.
        :rtype: AsyncAgentOptimizationLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


class AgentInsightRunLROPoller(LROPoller[AgentInsightRunResult]):
    """Custom LROPoller for Agent Insights run operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        self._run_id = DatasetGenerationLROPoller._get_job_id(initial_response)
        super().__init__(client, initial_response, deserialization_callback, polling_method)

    def status(self) -> str:
        """Return the run status using the Agent Insights spelling ``cancelled``.

        :return: The current run status.
        :rtype: str
        """
        status = super().status()
        return "cancelled" if status.lower() == "canceled" else status

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the Agent Insights run operation.

        The mapping contains a ``run_id`` key whose value is the created run ID. Use it to call
        ``get_run`` or ``cancel_run`` while the run is still in progress.

        :return: A mapping containing the ``run_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"run_id": self._run_id}

    @classmethod
    def from_continuation_token(
        cls, polling_method: PollingMethod[AgentInsightRunResult], continuation_token: str, **kwargs: Any
    ) -> "AgentInsightRunLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.PollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of AgentInsightRunLROPoller.
        :rtype: AgentInsightRunLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


class AsyncAgentInsightRunLROPoller(AsyncLROPoller[AgentInsightRunResult]):
    """Custom AsyncLROPoller for Agent Insights run operations."""

    def __init__(self, client: Any, initial_response: Any, deserialization_callback: Any, polling_method: Any) -> None:
        super().__init__(client, initial_response, deserialization_callback, polling_method)
        self._run_id = DatasetGenerationLROPoller._get_job_id(initial_response)

    def status(self) -> str:
        """Return the run status using the Agent Insights spelling ``cancelled``.

        :return: The current run status.
        :rtype: str
        """
        status = super().status()
        return "cancelled" if status.lower() == "canceled" else status

    @property
    def details(self) -> Mapping[str, Any]:
        """Returns metadata associated with the Agent Insights run operation.

        The mapping contains a ``run_id`` key whose value is the created run ID. Use it to call
        ``get_run`` or ``cancel_run`` while the run is still in progress.

        :return: A mapping containing the ``run_id`` key.
        :rtype: Mapping[str, Any]
        """
        return {"run_id": self._run_id}

    @classmethod
    def from_continuation_token(
        cls,
        polling_method: AsyncPollingMethod[AgentInsightRunResult],
        continuation_token: str,
        **kwargs: Any,
    ) -> "AsyncAgentInsightRunLROPoller":
        """Create a poller from a continuation token.

        :param polling_method: The polling strategy to adopt.
        :type polling_method: ~azure.core.polling.AsyncPollingMethod
        :param continuation_token: An opaque continuation token.
        :type continuation_token: str
        :return: An instance of AsyncAgentInsightRunLROPoller.
        :rtype: AsyncAgentInsightRunLROPoller
        """
        client, initial_response, deserialization_callback = polling_method.from_continuation_token(
            continuation_token, **kwargs
        )
        return cls(client, initial_response, deserialization_callback, polling_method)


__all__: List[str] = [
    "AgentInsightRunLROPoller",
    "AgentOptimizationLROPoller",
    "AsyncAgentInsightRunLROPoller",
    "AsyncAgentOptimizationLROPoller",
    "AsyncDatasetGenerationLROPoller",
    "AsyncEvaluatorGenerationLROPoller",
    "AsyncUpdateMemoriesLROPoller",
    "AzureAIAgentTargetParam",
    "AzureAIBenchmarkPreviewEvalRunDataSource",
    "AzureAIDataSourceConfig",
    "AzureAIModelTargetParam",
    "AzureAIResponsesEvalRunDataSource",
    "CustomCredential",
    "DatasetGenerationLROPoller",
    "EvaluatorGenerationLROPoller",
    "EvalCsvFileIdSource",
    "EvalCsvRunDataSource",
    "TestingCriterionAzureAIEvaluator",
    "ModelSamplingConfigParam",
    "RedTeamEvalRunDataSource",
    "ResponseRetrievalItemGenerationParams",
    "TargetCompletionEvalRunDataSource",
    "ToolDescriptionParam",
    "TracesPreviewEvalRunDataSource",
    "UpdateMemoriesLROPoller",
]  # Add all objects you want publicly available to users at this package level


def patch_sdk():
    """Do not remove from this file.

    `patch_sdk` is a last resort escape hatch that allows you to do customizations
    you can't accomplish using the techniques described in
    https://aka.ms/azsdk/python/dpcodegen/python/customize
    """
    # Replacing the two field descriptors (rather than shadowing the settings models with
    # subclasses) preserves the generated public types, annotations and overloaded constructors.
    # The explicit field type prevents eager first-union-member coercion during construction;
    # the deserializer handles both reads and assignment through the normal mutable list cache.
    for settings in (
        _models.LiveResponsesDelegationSettingsInputParam,
        _models.LiveResponsesDelegationSettingsUpdateInputParam,
    ):
        settings.tools = rest_field(type=_live_tools, deserializer=_live_tools)
