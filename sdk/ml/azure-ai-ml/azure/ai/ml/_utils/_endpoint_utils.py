# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

# pylint: disable=protected-access

import ast
import concurrent.futures
import logging
import time
from concurrent.futures import Future
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Union

from azure.ai.ml._azure_environments import (
    _get_aml_api_domain,
    _get_aml_inference_domain,
    _get_https_url_host,
    _get_url_host_text,
    _is_trusted_aml_api_url,
    _is_trusted_aml_scoring_url,
)
from azure.ai.ml._utils._arm_id_utils import is_ARM_id_for_resource, is_registry_id_for_resource
from azure.ai.ml._utils._logger_utils import initialize_logger_info
from azure.ai.ml._utils._path_containment import propagate_spec_root, upload_spec_root
from azure.ai.ml.constants._common import ARM_ID_PREFIX, AzureMLResourceType, DefaultOpenEncoding, LROConfigurations
from azure.ai.ml.entities import BatchDeployment
from azure.ai.ml.entities._assets._artifacts.code import Code
from azure.ai.ml.entities._deployment.deployment import Deployment
from azure.ai.ml.entities._deployment.model_batch_deployment import ModelBatchDeployment
from azure.ai.ml.exceptions import ErrorCategory, ErrorTarget, MlException, ValidationErrorType, ValidationException
from azure.ai.ml.operations._operation_orchestrator import OperationOrchestrator
from azure.core.credentials import TokenCredential
from azure.core.exceptions import (
    ClientAuthenticationError,
    HttpResponseError,
    ResourceExistsError,
    ResourceNotFoundError,
    ServiceRequestTimeoutError,
    map_error,
)
from azure.core.pipeline import PipelineRequest
from azure.core.pipeline.policies import SansIOHTTPPolicy
from azure.core.polling import LROPoller
from azure.core.rest import HttpResponse
from azure.mgmt.core.exceptions import ARMErrorFormat

module_logger = logging.getLogger(__name__)
initialize_logger_info(module_logger, terminator="")


def check_default_deployment_template(deployment: Deployment, credential: Optional[TokenCredential]) -> None:
    """Check if a registry model has a default deployment template and log if found.

    :param Deployment deployment: Endpoint deployment object.
    :param credential: Credential for registry operations.
    :type credential: Optional[TokenCredential]
    """
    if not (credential and deployment.model and is_registry_id_for_resource(deployment.model)):
        return

    try:
        import re

        from azure.ai.ml._utils._registry_utils import REGISTRY_DATAPLANE_API_VERSION, get_registry_client
        from azure.ai.ml.constants._common import REGISTRY_VERSION_PATTERN
        from azure.core.rest import HttpRequest

        match = re.match(REGISTRY_VERSION_PATTERN, deployment.model, re.IGNORECASE)
        if not match:
            return

        registry_name = match.group(1)
        model_name = match.group(3)
        model_version = match.group(4)

        try:
            _, resource_group_name, subscription_id, _, registry_arm_client = get_registry_client(
                credential=credential,
                registry_name=registry_name,
            )

            # Byte-identical to the legacy v2021_10 msrest ``model_versions.get`` (same MFE endpoint + api-version).
            request = HttpRequest(
                "GET",
                f"/subscriptions/{subscription_id}/resourceGroups/{resource_group_name}"
                f"/providers/Microsoft.MachineLearningServices/registries/{registry_name}"
                f"/models/{model_name}/versions/{model_version}",
                params={"api-version": REGISTRY_DATAPLANE_API_VERSION},
                headers={"Accept": "application/json"},
            )
            response = registry_arm_client.send_request(request)
            response.raise_for_status()
            model_version_data = response.json()

            properties = model_version_data.get("properties", {}) or {}
            default_deployment_template = properties.get("defaultDeploymentTemplate") or {}
            asset_id = default_deployment_template.get("assetId") or default_deployment_template.get("asset_id")

            if asset_id:
                module_logger.info(
                    "\nModel '%s' (version %s) from registry '%s' has a "
                    "default deployment template configured.\n"
                    "The deployment will use the default deployment template settings, "
                    "and some deployment parameters may be ignored.\n"
                    "Default deployment template: %s\n",
                    model_name,
                    model_version,
                    registry_name,
                    asset_id,
                )
        except Exception:  # pylint: disable=broad-except
            pass
    except Exception:  # pylint: disable=broad-except
        pass


def get_duration(start_time: float) -> None:
    """Calculates the duration of the Long running operation took to finish.

    :param start_time: Start time
    :type start_time: float
    """
    end_time = time.time()
    duration = divmod(int(round(end_time - start_time)), 60)
    module_logger.warning("(%sm %ss)\n", duration[0], duration[1])


def polling_wait(
    poller: Union[LROPoller, Future],
    message: Optional[str] = None,
    start_time: Optional[float] = None,
    is_local=False,
    timeout=LROConfigurations.POLLING_TIMEOUT,
) -> Any:
    """Print out status while polling and time of operation once completed.

    :param poller: An poller which will return status update via function done().
    :type poller: Union[LROPoller, concurrent.futures.Future]
    :param (str, optional) message: Message to print out before starting operation write-out.
    :param (float, optional) start_time: Start time of operation.
    :param (bool, optional) is_local: If poller is for a local endpoint, so the timeout is removed.
    :param (int, optional) timeout: New value to overwrite the default timeout.
    """
    module_logger.warning("%s", message)
    if is_local:
        # We removed timeout on local endpoints in case it takes a long time
        # to pull image or install conda env.

        # We want user to be able to see that.

        while not poller.done():
            module_logger.warning(".")
            time.sleep(LROConfigurations.SLEEP_TIME)
    else:
        poller.result(timeout=timeout)

    if poller.done():
        module_logger.warning("Done ")
    else:
        module_logger.warning("Timeout waiting for long running operation")

    if start_time:
        get_duration(start_time)


def local_endpoint_polling_wrapper(func: Callable, message: str, **kwargs) -> Any:
    """Wrapper for polling local endpoint operations.

    :param func: Name of the endpoint.
    :type func: Callable
    :param message: Message to print out before starting operation write-out.
    :type message: str
    :return: The type returned by Func
    """
    pool = concurrent.futures.ThreadPoolExecutor()
    start_time = time.time()
    event = pool.submit(func, **kwargs)
    polling_wait(poller=event, start_time=start_time, message=message, is_local=True)
    return event.result()


def validate_response(response: HttpResponse) -> None:
    """Validates the response of POST requests, throws on error.

    :param HttpResponse response: the response of a POST requests
    :raises Exception: Raised when response is not json serializable
    :raises HttpResponseError: Raised when the response signals that an error occurred
    """
    r_json = {}

    if response.status_code not in [200, 201]:
        # We need to check for an empty response body or catch the exception raised.
        # It is possible the server responded with a 204 No Content response, and json parsing fails.
        if response.status_code != 204:
            try:
                r_json = response.json()
            except ValueError as e:
                # exception is not in the json format
                msg = response.content.decode("utf-8")
                raise MlException(message=msg, no_personal_data_message=msg) from e
        failure_msg = r_json.get("error", {}).get("message", response)
        error_map = {
            401: ClientAuthenticationError,
            404: ResourceNotFoundError,
            408: ServiceRequestTimeoutError,
            409: ResourceExistsError,
            424: HttpResponseError,
        }
        map_error(status_code=response.status_code, response=response, error_map=error_map)
        raise HttpResponseError(response=response, message=failure_msg, error_format=ARMErrorFormat)


def validate_endpoint_scoring_uri(scoring_uri: Any, endpoint_name: str, cloud_name: Optional[str], target: str) -> str:
    """Check that an endpoint's scoring URI is trusted before a Microsoft Entra token is sent to it.

    The scoring URI comes from the service, and a Microsoft Entra token isn't limited to the endpoint. So the scoring
    URI must be an HTTPS URL on the Azure Machine Learning inference or API domain of the client's cloud.

    :param scoring_uri: The scoring URI of the endpoint
    :type scoring_uri: Any
    :param str endpoint_name: The name of the endpoint
    :param cloud_name: The cloud of the client
    :type cloud_name: Optional[str]
    :param str target: The error target
    :return: The scoring URI
    :rtype: str
    :raises ~azure.ai.ml.exceptions.ValidationException: Raised if the scoring URI is missing or not trusted.
    """
    if not scoring_uri:
        raise ValidationException(
            message=(
                f"Endpoint '{endpoint_name}' doesn't have a scoring URI yet. Make sure that it was created "
                "successfully, then try again."
            ),
            no_personal_data_message="The endpoint doesn't have a scoring URI yet.",
            target=target,
            error_category=ErrorCategory.USER_ERROR,
            error_type=ValidationErrorType.MISSING_FIELD,
        )
    if not _is_trusted_aml_scoring_url(scoring_uri, cloud_name):
        domains = " or ".join(
            f"'{domain}'"
            for domain in (_get_aml_inference_domain(cloud_name), _get_aml_api_domain(cloud_name))
            if domain
        )
        raise ValidationException(
            message=(
                f"The scoring URI of endpoint '{endpoint_name}' is not trusted{_get_url_host_text(scoring_uri)}. Azure "
                f"Machine Learning only sends Microsoft Entra tokens to HTTPS URLs under {domains} for this cloud."
            ),
            no_personal_data_message="The endpoint scoring URI is not trusted for this cloud.",
            target=target,
            error_category=ErrorCategory.USER_ERROR,
            error_type=ValidationErrorType.INVALID_VALUE,
        )
    return scoring_uri


def get_trusted_next_link(next_link: Any, first_page_url: str, target: str) -> Optional[str]:
    """Get the link to the next page of a list response, after checking that it's on the host of the first page.

    The list requests send a Microsoft Entra token, and the SDK builds the URL of the first page from an endpoint it
    has checked. So a next page link, or a continuation token passed back by the caller, must be an HTTPS URL on the
    same host.

    :param next_link: The ``nextLink`` of the response, or a continuation token
    :type next_link: Any
    :param str first_page_url: The URL of the first page, or the endpoint it's sent to
    :param str target: The error target
    :return: The next page link, or None if there are no more pages
    :rtype: Optional[str]
    :raises ~azure.ai.ml.exceptions.ValidationException: Raised if the next page link isn't an HTTPS URL on the host of
        the first page.
    """
    if not next_link:
        return None
    host = _get_https_url_host(next_link)
    if host is None or host != _get_https_url_host(first_page_url):
        raise ValidationException(
            message=(
                f"The next page link of the list is not trusted{_get_url_host_text(next_link)}. Azure Machine Learning "
                "only follows HTTPS next page links on the host of the first page."
            ),
            no_personal_data_message="The next page link of the list is not trusted.",
            target=target,
            error_category=ErrorCategory.USER_ERROR,
            error_type=ValidationErrorType.INVALID_VALUE,
        )
    return next_link


class TrustedAzureMLHostPolicy(SansIOHTTPPolicy):
    """Stop a client from sending its token to a URL outside Azure Machine Learning.

    Generated clients follow next page links, long-running operation URLs and redirects from service responses, and
    their authentication policy adds the caller's token to any HTTPS URL. Added as a per-call policy, this checks each
    request before the pipeline runs. Added as a per-retry policy too, it checks each attempt again after redirects and
    retries, before the authentication policy adds the token. It only lets a request through if it's an HTTPS URL on
    the client's endpoint host or on the cloud's Azure Machine Learning API domain.

    :param str endpoint: The endpoint the client was created with
    :param cloud_name: The name of the client's cloud
    :type cloud_name: Optional[str]
    :param str target: The error target
    """

    def __init__(self, endpoint: str, cloud_name: Optional[str], target: str) -> None:
        super().__init__()
        self._endpoint_host = _get_https_url_host(endpoint)
        self._cloud_name = cloud_name
        self._target = target

    def on_request(self, request: PipelineRequest) -> None:
        """Check the URL of the request before the token is added.

        :param request: The request
        :type request: ~azure.core.pipeline.PipelineRequest
        :raises ~azure.ai.ml.exceptions.ValidationException: Raised if the URL isn't an HTTPS URL on the endpoint's host
            or on the Azure Machine Learning API domain.
        """
        url = request.http_request.url
        host = _get_https_url_host(url)
        if host is not None and (host == self._endpoint_host or _is_trusted_aml_api_url(url, self._cloud_name)):
            return
        raise ValidationException(
            message=(
                f"The request URL is not trusted{_get_url_host_text(url)}. Azure Machine Learning only sends this "
                "request to HTTPS URLs on the host of its endpoint or on the Azure Machine Learning API domain."
            ),
            no_personal_data_message="The request URL is not trusted.",
            target=self._target,
            error_category=ErrorCategory.USER_ERROR,
            error_type=ValidationErrorType.INVALID_VALUE,
        )


def upload_dependencies(
    deployment: Deployment, orchestrators: OperationOrchestrator, credential: Optional[TokenCredential] = None
) -> None:
    """Upload code, dependency, model dependencies. For BatchDeployment only register compute.

    :param Deployment deployment: Endpoint deployment object.
    :param OperationOrchestrator orchestrators: Operation Orchestrator.
    :param credential: Optional credential for registry operations.
    :type credential: Optional[TokenCredential]
    """

    module_logger.debug("Uploading the dependencies for deployment %s", deployment.name)

    # Create a code asset if code is not already an ARM ID
    if (
        deployment.code_configuration
        and not is_ARM_id_for_resource(deployment.code_configuration.code, AzureMLResourceType.CODE)
        and not is_registry_id_for_resource(deployment.code_configuration.code)
    ):
        if deployment.code_configuration.code.startswith(ARM_ID_PREFIX):
            deployment.code_configuration.code = orchestrators.get_asset_arm_id(
                deployment.code_configuration.code[len(ARM_ID_PREFIX) :],
                azureml_type=AzureMLResourceType.CODE,
            )
        else:
            spec_root = getattr(deployment, "_spec_root", None)
            # the code is hashed on construction, so symbolic links in it may resolve inside the deployment's spec root
            with upload_spec_root(spec_root):
                code = Code(base_path=deployment._base_path, path=deployment.code_configuration.code)
            deployment.code_configuration.code = orchestrators.get_asset_arm_id(
                propagate_spec_root(code, spec_root),
                azureml_type=AzureMLResourceType.CODE,
            )

    if not is_registry_id_for_resource(deployment.environment):
        deployment.environment = (
            orchestrators.get_asset_arm_id(deployment.environment, azureml_type=AzureMLResourceType.ENVIRONMENT)
            if deployment.environment
            else None
        )

    check_default_deployment_template(deployment, credential)

    if not is_registry_id_for_resource(deployment.model):
        deployment.model = (
            orchestrators.get_asset_arm_id(deployment.model, azureml_type=AzureMLResourceType.MODEL)
            if deployment.model
            else None
        )
    if isinstance(deployment, (BatchDeployment, ModelBatchDeployment)) and deployment.compute:
        deployment.compute = orchestrators.get_asset_arm_id(
            deployment.compute, azureml_type=AzureMLResourceType.COMPUTE
        )


def validate_scoring_script(deployment):
    score_script_path = Path(deployment.base_path).joinpath(
        deployment.code_configuration.code, deployment.scoring_script
    )
    try:
        with open(score_script_path, "r", encoding=DefaultOpenEncoding.READ) as script:
            contents = script.read()
            try:
                ast.parse(contents, score_script_path)
            except SyntaxError as err:
                err.filename = err.filename.split("/")[-1]
                msg = (
                    f"Failed to submit deployment {deployment.name} due to syntax errors "
                    f"in scoring script {err.filename}.\nError on line {err.lineno}: "
                    f"{err.text}\nIf you wish to bypass this validation use --skip-script-validation paramater."
                )

                np_msg = (
                    "Failed to submit deployment due to syntax errors in deployment script."
                    "\n If you wish to bypass this validation use --skip-script-validation paramater."
                )
                raise ValidationException(
                    message=msg,
                    target=(
                        ErrorTarget.BATCH_DEPLOYMENT
                        if isinstance(deployment, BatchDeployment)
                        else ErrorTarget.ONLINE_DEPLOYMENT
                    ),
                    no_personal_data_message=np_msg,
                    error_category=ErrorCategory.USER_ERROR,
                    error_type=ValidationErrorType.CANNOT_PARSE,
                ) from err
    except OSError as err:
        raise MlException(
            message=f"Failed to open scoring script {err.filename}.",
            no_personal_data_message="Failed to open scoring script.",
        ) from err


def convert_v1_dataset_to_v2(output_data_set: Dict[str, Any], file_name: str) -> Dict[str, Any]:
    # ``DataVersion`` / ``UriFileJobOutput`` are not modeled on arm_ml_service; build the wire dict directly
    # (JSON-direct), byte-identical to the legacy ``UriFileJobOutput(uri=...).serialize()`` output.
    datastore_id = output_data_set.get("datastore_id")
    path = output_data_set.get("path")
    if file_name:
        uri = f"azureml://datastores/{datastore_id}/paths/{path}/{file_name}"
    else:
        uri = f"azureml://datastores/{datastore_id}/paths/{path}"
    v2_dataset = {"uri": uri, "jobOutputType": "UriFile"}
    return {"output_name": v2_dataset}
