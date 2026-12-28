# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

from typing import TYPE_CHECKING, Any, Dict, List, Literal, Protocol, TypedDict, Union

from typing_extensions import NotRequired
from azure.core.credentials import TokenCredential
from ._evaluator_definition import EvaluatorDefinition
from typing import Dict, List, Optional, Any

if TYPE_CHECKING:
    import httpx
    from azure.core.pipeline.transport import AsyncHttpTransport, HttpTransport


class HttpClientFactory(Protocol):
    """Experimental. Creates the httpx client through which an OpenAI client built by the SDK sends its requests.

    The SDK calls the factory once for each OpenAI client it builds, passing ``is_async=True`` when an
    ``httpx.AsyncClient`` is required and ``is_async=False`` when an ``httpx.Client`` is required. Each call must
    return a new client, which the SDK owns and closes, or None to use the SDK default.
    """

    def __call__(self, *, is_async: bool) -> Optional[Union["httpx.Client", "httpx.AsyncClient"]]:
        """Create an httpx client.

        :keyword is_async: Whether an ``httpx.AsyncClient`` (True) or an ``httpx.Client`` (False) is required.
        :paramtype is_async: bool
        :return: A new httpx client of the requested kind, or None to use the SDK default.
        :rtype: Optional[Union[httpx.Client, httpx.AsyncClient]]
        """
        ...


class TransportFactory(Protocol):
    """Experimental. Creates the azure-core transport for an azure-core pipeline built by the SDK.

    The SDK calls the factory once for each pipeline it builds to a caller-configured endpoint, passing
    ``is_async=True`` when an ``AsyncHttpTransport`` is required and ``is_async=False`` when an ``HttpTransport`` is
    required. Each call must return a new transport, which the SDK owns and closes, or None to use the SDK default.
    """

    def __call__(self, *, is_async: bool) -> Optional[Union["HttpTransport", "AsyncHttpTransport"]]:
        """Create an azure-core transport.

        :keyword is_async: Whether an ``AsyncHttpTransport`` (True) or an ``HttpTransport`` (False) is required.
        :paramtype is_async: bool
        :return: A new transport of the requested kind, or None to use the SDK default.
        :rtype: Optional[Union[~azure.core.pipeline.transport.HttpTransport,
            ~azure.core.pipeline.transport.AsyncHttpTransport]]
        """
        ...


class AzureOpenAIModelConfiguration(TypedDict):
    """Model configuration for Azure OpenAI models

    :param type: The type of the model configuration. Should be 'azure_openai' for AzureOpenAIModelConfiguration
    :type type: NotRequired[Literal["azure_openai"]]
    :param azure_deployment: Name of Azure OpenAI deployment to make requests to
    :type azure_deployment: str
    :param azure_endpoint: Endpoint of Azure OpenAI resource to make requests to
    :type azure_endpoint: str
    :param api_key: API key of Azure OpenAI resource
    :type api_key: str
    :param api_version: API version to use in request to Azure OpenAI deployment. Optional.
    :type api_version: NotRequired[str]
    :param credential: Credential object for AAD authentication. Must have a get_token(scope) method.
        Compatible with azure.core.credentials.TokenCredential.
    :type credential: NotRequired[Any]

    .. admonition:: Example:

        .. literalinclude:: ../samples/evaluation_samples_common.py
            :start-after: [START create_AOAI_model_config]
            :end-before: [END create_AOAI_model_config]
            :language: python
            :dedent: 8
            :caption: Creating an AzureOpenAIModelConfiguration object.

    """

    type: NotRequired[Literal["azure_openai"]]
    azure_deployment: str
    azure_endpoint: str
    """Endpoint of Azure OpenAI resource to make request to"""
    api_key: NotRequired[str]
    """API key of Azure OpenAI resource"""
    api_version: NotRequired[str]
    credential: NotRequired[Any]
    """Credential object for AAD authentication (must have get_token method)"""


class OpenAIModelConfiguration(TypedDict):
    """Model configuration for OpenAI models

    :param type: The type of the model configuration. Should be 'openai' for OpenAIModelConfiguration
    :type type: NotRequired[Literal["openai"]]
    :param api_key: API key needed to make requests to model
    :type api_key: str
    :param model: Name of model to be used in OpenAI request
    :type model: str
    :param base_url: Base URL to be used in OpenAI request. Optional.
    :type base_url: NotRequired[str]
    :param organization: OpenAI organization. Optional.
    :type organization: NotRequired[str]
    :param extra_headers: Additional HTTP headers to include in every request. Optional.
    :type extra_headers: NotRequired[Dict[str, str]]

    .. admonition:: Example:

        .. literalinclude:: ../samples/evaluation_samples_common.py
            :start-after: [START create_OAI_model_config]
            :end-before: [END create_OAI_model_config]
            :language: python
            :dedent: 8
            :caption: Creating an OpenAIModelConfiguration object.

    """

    type: NotRequired[Literal["openai"]]
    api_key: str
    model: str
    base_url: NotRequired[str]
    organization: NotRequired[str]
    extra_headers: NotRequired[Dict[str, str]]


class _BYOModelConfiguration(TypedDict):
    """Internal shape of an admin-connected (bring-your-own / BYO) model configuration.

    This is service-internal plumbing, not a caller-facing type. BYO configs are constructed
    server-side by the Foundry platform (the evaluation data plane resolves an admin-connected
    ``ModelGateway`` / ``ApiManagement`` connection and stamps these markers), then routed through
    the Foundry project Responses API where the platform owns connection resolution and auth. It is
    intentionally not exported from ``azure.ai.evaluation``; the public model-config union will be
    widened to advertise BYO once the feature reaches GA.

    :param byo_model: The admin-connected model reference, ``"connection-name/deployment-name"``.
    :type byo_model: str
    :param project_endpoint: The Foundry project endpoint,
        ``https://<account>.services.ai.azure.com/api/projects/<project>``.
    :type project_endpoint: str
    :param extra_headers: Additional HTTP headers to include in every request. Optional.
    :type extra_headers: NotRequired[Dict[str, str]]
    """

    byo_model: str
    project_endpoint: str
    extra_headers: NotRequired[Dict[str, str]]


class AzureAIProject(TypedDict):
    """Information about the Azure AI project

    :param subscription_id: ID of the Azure subscription the project is in
    :type subscription_id: str
    :param resource_group_name: Name of the Azure resource group the project is in
    :type resource_group_name: str
    :param project_name: Name of the Azure project
    :type project_name: str

    .. admonition:: Example:

        .. literalinclude:: ../samples/evaluation_samples_common.py
            :start-after: [START create_azure_ai_project_object]
            :end-before: [END create_azure_ai_project_object]
            :language: python
            :dedent: 8
            :caption: Creating an AzureAIProject object.

    """

    subscription_id: str
    resource_group_name: str
    project_name: str


class EvaluatorConfig(TypedDict, total=False):
    """Configuration for an evaluator"""

    column_mapping: Dict[str, str]
    """Dictionary mapping evaluator input name to column in data"""

    _evaluator_name: NotRequired[Optional[str]]
    """Name of the evaluator from the evaluator asset, currently only used for Otel emission"""

    _evaluator_version: NotRequired[Optional[str]]
    """Version of the evaluator from the evaluator asset, currently only used for Otel emission"""

    _evaluator_id: NotRequired[Optional[str]]
    """ID of the evaluator from the evaluator asset, currently only used for Otel emission"""

    _evaluator_definition: NotRequired[Optional[EvaluatorDefinition]]
    """Definition of the evaluator to be used from the evaluator asset"""
    """Currently only used for Otel emission, will be changed to used in AOAI eval results converter as well in the future."""


class Message(TypedDict):
    role: str
    content: Union[str, List[Dict]]
    context: NotRequired[Dict[str, Any]]


class Conversation(TypedDict):
    messages: Union[List[Message], List[Dict]]
    context: NotRequired[Dict[str, Any]]


class EvaluationResult(TypedDict):
    metrics: Dict
    oai_eval_run_ids: NotRequired[List[Dict[str, str]]]
    studio_url: NotRequired[str]
    rows: List[Dict]
    _evaluation_results_list: List[Dict]
    _evaluation_summary: Dict


class AppInsightsConfig(TypedDict):
    connection_string: str
    credential_type: NotRequired[Literal["ApiKey", "ProjectManagedIdentity"]]
    credential: NotRequired[TokenCredential]
    project_id: NotRequired[str]
    run_type: NotRequired[str]
    schedule_type: NotRequired[str]
    run_id: NotRequired[str]
    extra_attributes: NotRequired[Dict[str, Any]]
