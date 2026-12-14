# pylint: disable=line-too-long,useless-suppression,protected-access,too-many-statements
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Customized jobs operations — flat CommandJob and PipelineJob UX, no envelope required."""

from copy import copy, deepcopy
import json
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from os import PathLike
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union, overload
from urllib.parse import urlparse
from uuid import uuid4

from azure.core.exceptions import ResourceNotFoundError

from azure.core.paging import ItemPaged

from azure.core.polling import LROPoller, NoPolling, PollingMethod
from azure.core.polling.base_polling import BadStatus, LROBasePolling

from azure.core.tracing.decorator import distributed_trace

from azure.storage.blob import ContainerClient

from ._operations import BetaJobsOperations as _GeneratedJobsOps
from ._operations import BetaModelsOperations as _GeneratedModelsOps
from ._pipeline_component_registration_operations import (
    PipelineComponentRegistrationOperations as _GeneratedComponentRegistrationOperations,
)
from ._patch_datasets import DatasetsOperations
from ._job_helper import (
    _TERMINAL_JOB_STATUSES,
    _IN_PROGRESS_JOB_STATUSES,
    _FINALIZING_JOB_STATUS,
    _FAILED_JOB_STATUS,
    _FINALIZING_RUN_MARKER,
    _MAX_CONCURRENCY,
    _MAX_WORKER,
    _NAMED_OUTPUTS_DIR,
    _PIPELINE_COMPONENT_CODE_ASSET,
    _ARTIFACTS_DIR,
    _DEFAULT_ARTIFACT_STORE_OUTPUT_NAME,
    _blob_uri_to_prefix,
    _is_folder_marker,
    _ensure_dir,
    _validate_output_for_download,
    _validate_command_job,
    _emit_validation_warnings,
    _command_component_versions,
    _version_submission_components,
    _content_hash,
    _iter_pipeline_command_components,
    _iter_pipeline_registration_nodes,
    _get_sorted_streamable_logs,
    _incremental_print,
    _wait_before_polling,
    _download_log_text,
    _safe_join,
    _sweep_tmp_files,
    _collect_artifact_paths,
    _group_paths_by_prefix,
    _resolve_artifact_uris,
    _download_artifact_to_path,
)
from ..models._models import BlobReference
from ..models._models import DatasetVersion
from ..models._models import Job as _RestJob
from ..models._models import Input as _Input
from ..models._models import Output as _Output
from ..models._models import ModelCredentialRequest as _ModelCredentialRequest
from ..models._enums import AssetTypes
from ..models._patch_jobs import CommandJob, PipelineJob, ServiceInstance, ValidationResult, _from_rest_job
from ..models._patch import _FOUNDRY_FEATURES_HEADER_NAME, _has_header_case_insensitive
from ..models._enums import _FoundryFeaturesOptInKeys

_logger = logging.getLogger(__name__)


class JobsOperations(_GeneratedJobsOps):
    """Patched Jobs operations that expose flat :class:`~azure.ai.projects.models.CommandJob`
    and :class:`~azure.ai.projects.models.PipelineJob` objects without a ``Job`` envelope.

    Also automatically injects the ``Foundry-Features: Jobs=V1Preview`` preview opt-in header
    into every request so callers do not need to supply it manually.

    .. warning::
        **DO NOT** instantiate this class directly.

        Instead, access it via ``client.beta.jobs``.
    """

    _JOBS_PREVIEW_HEADER: str = _FoundryFeaturesOptInKeys.JOBS_V1_PREVIEW.value

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        original_config = self._config
        # Generated Jobs operations use config.api_version; keep the existing preview route
        # without changing the shared v1 config used by datasets and models.
        self._config = copy(original_config)
        self._config.api_version = "2026-01-15-preview"
        self._datasets = DatasetsOperations(self._client, original_config, self._serialize, self._deserialize)
        self._models = _GeneratedModelsOps(self._client, original_config, self._serialize, self._deserialize)
        self._component_registration = _GeneratedComponentRegistrationOperations(
            self._client, original_config, self._serialize, self._deserialize
        )

    @distributed_trace
    def validate(
        self,
        job: CommandJob,
        *,
        raise_on_failure: bool = False,
    ) -> ValidationResult:
        """Validates a CommandJob object before submitting to the service. Only command jobs are
        supported for validation currently.

        :param job: The job object to be validated.
        :type job: ~azure.ai.projects.models.CommandJob
        :keyword raise_on_failure: Specifies if an error should be raised if validation fails.
            Defaults to False.
        :paramtype raise_on_failure: bool
        :return: A ValidationResult object containing all found errors.
        :rtype: ~azure.ai.projects.models.ValidationResult
        """
        return _validate_command_job(job).try_raise(raise_on_failure=raise_on_failure)

    def _resolve_asset_uri(
        self,
        uri: str,
        dataset_name: str,
        base_path: Optional[Union[str, PathLike[str]]] = None,
    ) -> str:
        """Resolve a single URI to a dataset asset URI.

        :param uri: The URI string to resolve.
        :type uri: str
        :param dataset_name: Dataset name to use when uploading a new local asset.
        :type dataset_name: str
        :param base_path: Base directory for resolving relative paths (e.g. the YAML file's parent
            directory). When supplied and ``uri`` is a relative path that does not exist relative to
            the current working directory, it is re-evaluated against this directory.
        :type base_path: str or os.PathLike or None
        :return: A datastore URI suitable for use in an :class:`~azure.ai.projects.models.Input`.
        :rtype: str
        """
        local_path = Path(uri)
        if not local_path.is_absolute() and base_path and not local_path.exists():
            resolved = (Path(base_path) / local_path).resolve()
            if resolved.exists():
                local_path = resolved
        if local_path.exists():
            version = _content_hash(local_path)

            try:
                existing = self._datasets.get(name=dataset_name, version=version)
                if existing and existing.id:
                    _logger.debug(
                        "[JobAssetResolver] Reusing existing dataset '%s' v%s.",
                        dataset_name,
                        version,
                    )
                    return existing.id
            except ResourceNotFoundError:
                pass

            result: DatasetVersion
            if local_path.is_dir():
                _logger.debug(
                    "[JobAssetResolver] Uploading folder '%s' as dataset '%s' v%s.",
                    local_path,
                    dataset_name,
                    version,
                )
                result = self._datasets.upload_folder(
                    name=dataset_name,
                    version=version,
                    folder=str(local_path),
                    max_workers=_MAX_WORKER,
                    max_concurrency=_MAX_CONCURRENCY,
                )
            else:
                _logger.debug(
                    "[JobAssetResolver] Uploading file '%s' as dataset '%s' v%s.",
                    local_path,
                    dataset_name,
                    version,
                )
                result = self._datasets.upload_file(
                    name=dataset_name, version=version, file_path=str(local_path), max_concurrency=_MAX_CONCURRENCY
                )
            if not result.id:
                raise ValueError(f"Dataset upload succeeded but the service did not return a URI for '{local_path}'.")
            _logger.debug("[JobAssetResolver] Resolved '%s' to dataset '%s'.", uri, result.id)
            return result.id

        parsed = urlparse(uri)
        if parsed.scheme and not parsed.netloc:
            raw = uri[len("azureai:") :] if uri.startswith("azureai:") else uri
            ds_name, ds_version = raw.split(":", 1)
            _logger.debug("[JobAssetResolver] Resolving name:version '%s' to a dataset URI.", uri)
            result = self._datasets.get(name=ds_name, version=ds_version)
            if not result.id:
                raise ValueError(f"Dataset '{uri}' was fetched but the service did not return a URI.")
            _logger.debug("[JobAssetResolver] Resolved '%s' to dataset '%s'.", uri, result.id)
            return result.id

        # Already a datastore / remote URI — pass through unchanged.
        return uri

    def _resolve_code(self, name: str, job: CommandJob) -> None:
        """Resolve ``code`` on the job body to a datastore URI if it is a local path.

        :param name: The job name (used to derive a unique dataset name).
        :type name: str
        :param job: The command job body to mutate in-place.
        :type job: ~azure.ai.projects.models.CommandJob
        """
        if not isinstance(job.code, str):
            return
        dataset_name = f"{name}-code"
        job.code = self._resolve_asset_uri(job.code, dataset_name, base_path=job._base_path)

    def _resolve_input_paths(self, name: str, job: CommandJob) -> None:
        """Resolve local paths in ``inputs`` to datastore URIs.

        :param name: The job name (used to derive unique dataset names).
        :type name: str
        :param job: The command job body to mutate in-place.
        :type job: ~azure.ai.projects.models.CommandJob
        """
        if not job.inputs:
            return
        base_path = job._base_path
        for input_key, job_input in job.inputs.items():
            if not isinstance(job_input, _Input):
                continue
            if not isinstance(job_input.path, str):
                continue
            dataset_name = f"{name}-{input_key}"
            job_input.path = self._resolve_asset_uri(job_input.path, dataset_name, base_path=base_path)

    def _resolve_local_paths(self, name: str, job: CommandJob) -> None:
        """Resolve all local paths in the job body to datastore URIs.

        :param name: The job name.
        :type name: str
        :param job: The command job job to mutate in-place.
        :type job: ~azure.ai.projects.models.CommandJob
        """
        self._resolve_code(name, job)
        self._resolve_input_paths(name, job)

    def _resolve_graph_code(self, name: str, jobs: Dict[str, Any], code_dirs: List[Any]) -> Dict[str, str]:
        """Upload local command and parallel task code in a graph and clean its staged directories.

        :param name: Name used to label uploaded Code assets.
        :type name: str
        :param jobs: Graph nodes whose inline component code is replaced in place.
        :type jobs: dict[str, Any]
        :param code_dirs: Staged temporary directories to clean after resolution.
        :type code_dirs: list
        :return: Resolved code URIs keyed by their original ``code`` value.
        :rtype: dict[str, str]
        """
        try:
            resolved_code: Dict[str, str] = {}
            for node_name, component in _iter_pipeline_command_components(jobs):
                code_container = component["task"] if component.get("type") == "parallel" else component
                if not isinstance(code_container.get("code"), str):
                    continue
                code = code_container["code"]
                if code not in resolved_code:
                    _logger.debug(
                        "[PipelineJobCode] Resolving code for PipelineJob '%s', node '%s'.",
                        name,
                        node_name,
                    )
                    resolved_code[code] = self._resolve_asset_uri(code, _PIPELINE_COMPONENT_CODE_ASSET)
                code_container["code"] = resolved_code[code]
            return resolved_code
        finally:
            _logger.debug(
                "[PipelineJobCode] Cleaning %d staged code directory item(s) for PipelineJob '%s'.",
                len(code_dirs),
                name,
            )
            for directory in code_dirs:
                directory.cleanup()
            code_dirs.clear()

    def _resolve_pipeline_code(self, name: str, job: PipelineJob) -> PipelineJob:
        """Resolve code and register command and parallel components on a submission copy.

        :param name: Name of the pipeline job.
        :type name: str
        :param job: Pipeline job containing authored command or parallel nodes.
        :type job: ~azure.ai.projects.models.PipelineJob
        :return: A submission copy referencing registered component IDs.
        :rtype: ~azure.ai.projects.models.PipelineJob
        """
        try:
            code_digests = dict(job._component_code_digests)
            component_versions = _command_component_versions(job.jobs or {}, code_digests)
        except BaseException:
            for directory in job._component_code_dirs:
                directory.cleanup()
            job._component_code_dirs.clear()
            raise
        resolved_code = self._resolve_graph_code(name, job.jobs or {}, job._component_code_dirs)
        for code, uri in resolved_code.items():
            if uri != code and code in code_digests:
                job._component_code_digests[uri] = code_digests[code]

        submission = PipelineJob(deepcopy(job.as_dict(exclude_readonly=True)))
        _version_submission_components(submission.jobs or {}, component_versions)
        for _, node in _iter_pipeline_registration_nodes(submission.jobs or {}):
            component = node["component"]
            resource: Dict[str, Any] = {"componentSpec": component}
            if isinstance(component.get("properties"), dict):
                # The backend reads markers such as azureml.pipelines.dynamic from resource properties.
                resource["properties"] = dict(component["properties"])
            registered = self._component_registration._register_command_component(
                name=component["name"],
                version=component["version"],
                component={"properties": resource},
            )
            component_id = registered.get("id")
            if not isinstance(component_id, str) or not component_id:
                raise ValueError(f"Component '{component['name']}' registration did not return an executable ID.")
            node["componentId"] = component_id
            del node["component"]
        return submission

    def _inject_preview_header(self, kwargs: dict) -> None:
        """Add the Jobs preview feature header if not already present.

        :param kwargs: The keyword arguments dictionary to inject the header into.
        :type kwargs: dict
        """
        headers = kwargs.get("headers", {}) or {}
        if not _has_header_case_insensitive(headers, _FOUNDRY_FEATURES_HEADER_NAME):
            kwargs["headers"] = dict(headers)
            kwargs["headers"][_FOUNDRY_FEATURES_HEADER_NAME] = self._JOBS_PREVIEW_HEADER

    @staticmethod
    def _handle_not_found_as_deleted(polling_method: LROBasePolling) -> None:
        """Patch ``polling_method.update_status`` so that a 404 response on the polling
        URL is treated as success.

        When a delete LRO completes, the backend removes the job and the operation record,
        causing subsequent poll requests to return 404. ``LROBasePolling`` would normally
        raise ``BadStatus`` for any non-2xx response, so we intercept that here and flip
        the status to ``"Succeeded"`` when the response code is 404.

        :param polling_method: The ``LROBasePolling`` instance to patch.
        :type polling_method: ~azure.core.polling.base_polling.LROBasePolling
        """
        _base_update = polling_method.update_status

        def _update_status(_base=_base_update, _pm=polling_method):
            try:
                _base()
            except BadStatus:
                if _pm._pipeline_response and _pm._pipeline_response.http_response.status_code == 404:
                    _pm._status = "Succeeded"
                else:
                    raise

        polling_method.update_status = _update_status  # type: ignore[method-assign]

    @distributed_trace
    def list(  # type: ignore[override]
        self,
        *,
        job_type: Optional[Union[str, Any]] = None,
        tag: Optional[str] = None,
        list_view_type: Optional[Union[str, Any]] = None,
        properties: Optional[str] = None,
        **kwargs: Any,
    ) -> ItemPaged[Union[CommandJob, PipelineJob]]:
        """List Command and Pipeline jobs with ``name`` and ``id`` promoted from the Job envelope.

        :keyword job_type: Filter by job type (``'Command'`` or ``'Pipeline'``). Default value is None.
        :paramtype job_type: str or ~azure.ai.projects.models.JobType
        :keyword tag: Filter by tag in the format ``'key=value'``. Default value is None.
        :paramtype tag: str
        :keyword list_view_type: Which view type to apply. Default value is None.
        :paramtype list_view_type: str or ~azure.ai.projects.models.ListViewType
        :keyword properties: Comma-separated user properties filter. Default value is None.
        :paramtype properties: str
        :return: An iterator of CommandJob or PipelineJob objects.
        :rtype: ~azure.core.paging.ItemPaged[~azure.ai.projects.models.CommandJob or ~azure.ai.projects.models.PipelineJob]
        :raises ~azure.core.exceptions.HttpResponseError:
        """
        self._inject_preview_header(kwargs)

        def _convert_page(page: List[_RestJob]) -> List[Union[CommandJob, PipelineJob]]:
            return [_from_rest_job(item) for item in page]

        return super().list(
            job_type=job_type,
            tag=tag,
            list_view_type=list_view_type,
            properties=properties,
            cls=_convert_page,
            **kwargs,
        )  # type: ignore[return-value]

    @distributed_trace
    def get(self, name: str, **kwargs: Any) -> Union[CommandJob, PipelineJob]:  # type: ignore[override]
        """Get a training job by name.

        :param name: The name of the job. Required.
        :type name: str
        :return: The CommandJob or PipelineJob with ``name`` and ``id`` from the Job envelope.
        :rtype: ~azure.ai.projects.models.CommandJob or ~azure.ai.projects.models.PipelineJob
        :raises ~azure.core.exceptions.HttpResponseError:
        """
        self._inject_preview_header(kwargs)
        rest_result = super().get(name=name, **kwargs)
        return _from_rest_job(rest_result)

    @overload  # type: ignore[override]
    def create_or_update(
        self,
        name: PipelineJob,
        job: None = None,
        *,
        experiment_name: Optional[str] = None,
        skip_validation: bool = False,
        **kwargs: Any,
    ) -> PipelineJob: ...

    @overload
    def create_or_update(
        self,
        name: str,
        job: Union[CommandJob, PipelineJob],
        *,
        skip_validation: bool = False,
        **kwargs: Any,
    ) -> Union[CommandJob, PipelineJob]: ...

    @distributed_trace
    def create_or_update(  # type: ignore[override]
        self,
        name: Union[str, PipelineJob],
        job: Optional[Union[CommandJob, PipelineJob]] = None,
        *,
        experiment_name: Optional[str] = None,
        skip_validation: bool = False,
        **kwargs: Any,
    ) -> Union[CommandJob, PipelineJob]:
        """Create or update a training job.

        :param name: The job name, or a PipelineJob for a unique autogenerated name.
        :type name: str or ~azure.ai.projects.models.PipelineJob
        :param job: The Command or Pipeline job. Required when ``name`` is a string.
        :type job: ~azure.ai.projects.models.CommandJob or ~azure.ai.projects.models.PipelineJob or None
        :keyword experiment_name: Experiment name for a job-only PipelineJob submission.
        :paramtype experiment_name: str or None
        :keyword skip_validation: If ``True``, skip local CommandJob validation.
            PipelineJob nodes are not locally validated. Defaults to ``False``.
        :paramtype skip_validation: bool
        :return: The created/updated job.
        :rtype: ~azure.ai.projects.models.CommandJob or ~azure.ai.projects.models.PipelineJob
        :raises ~azure.core.exceptions.HttpResponseError:
        :raises ValueError: If required fields are missing or empty.
        """
        if isinstance(name, PipelineJob):
            if job is not None:
                raise TypeError("A job cannot be supplied when the first argument is a PipelineJob.")
            job = name
            name = f"pipeline-{uuid4().hex}"
            if experiment_name is not None:
                job.experiment_name = experiment_name
        elif not isinstance(name, str) or job is None:
            raise TypeError("create_or_update requires a job name and job, or one PipelineJob.")
        elif experiment_name is not None:
            raise TypeError("Set job.experiment_name when submitting a job with an explicit name.")

        if isinstance(job, CommandJob):
            if not skip_validation:
                _emit_validation_warnings(_validate_command_job(job).try_raise(raise_on_failure=True))
            self._resolve_local_paths(name, job)
        elif isinstance(job, PipelineJob):
            job = self._resolve_pipeline_code(name, job)
        else:
            raise TypeError("job must be a CommandJob or PipelineJob")
        self._inject_preview_header(kwargs)
        # Wrap the flat job inside the Job envelope required by the wire format.
        rest_body = _RestJob(properties=job)
        rest_result = super().create_or_update(name=name, job=rest_body, **kwargs)
        return _from_rest_job(rest_result)

    # LRO is implemented here rather than via TypeSpec @pollingOperation because the backend
    # uses pure HTTP-status-code Location polling (202=in-progress, 200/204=done) with no
    # JSON status body. TypeSpec requires a status field in the polling response model, which
    # this API does not have. azure-core's built-in LocationPolling (part of LROBasePolling)
    # handles this pattern natively, so we wire it up here directly.
    @distributed_trace
    def begin_delete(self, name: str, **kwargs: Any) -> LROPoller[None]:  # type: ignore[override]
        """Delete a training job by name.

        Returns 202 Accepted with a Location header to poll for completion,
        or 204 if the job does not exist.

        :param name: The name of the job. Required.
        :type name: str
        :return: An instance of LROPoller that returns None.
        :rtype: ~azure.core.polling.LROPoller[None]
        :raises ~azure.core.exceptions.HttpResponseError:
        """
        self._inject_preview_header(kwargs)
        polling: Union[bool, PollingMethod] = kwargs.pop("polling", True)
        lro_delay = kwargs.pop("polling_interval", self._config.polling_interval)
        path_format_arguments = {
            "endpoint": self._serialize.url("self._config.endpoint", self._config.endpoint, "str", skip_quote=True),
        }
        raw_result = super().begin_delete(  # type: ignore[func-returns-value]
            name=name,
            cls=lambda x, y, z: x,
            **kwargs,
        )
        kwargs.pop("error_map", None)
        lro_headers = kwargs.pop("headers", {})
        lro_headers[_FOUNDRY_FEATURES_HEADER_NAME] = self._JOBS_PREVIEW_HEADER

        if polling is True:
            polling_method: PollingMethod = LROBasePolling(
                lro_delay,
                path_format_arguments=path_format_arguments,
                headers=lro_headers,
                **kwargs,
            )
            self._handle_not_found_as_deleted(polling_method)  # type: ignore[arg-type]
        elif polling is False:
            polling_method = NoPolling()
        else:
            polling_method = polling

        return LROPoller[None](self._client, raw_result, lambda _: None, polling_method)

    # LRO is implemented here rather than via TypeSpec @pollingOperation because the backend
    # uses pure HTTP-status-code Location polling (202=in-progress, 200/204=done) with no
    # JSON status body. TypeSpec requires a status field in the polling response model, which
    # this API does not have. azure-core's built-in LocationPolling (part of LROBasePolling)
    # handles this pattern natively, so we wire it up here directly.
    @distributed_trace
    def begin_cancel(self, name: str, **kwargs: Any) -> LROPoller[None]:  # type: ignore[override]
        """Cancel a training job by name.

        Returns 200 if cancelled immediately, or 202 Accepted with a Location header
        to poll for completion.

        :param name: The name of the job. Required.
        :type name: str
        :return: An instance of LROPoller that returns None.
        :rtype: ~azure.core.polling.LROPoller[None]
        :raises ~azure.core.exceptions.HttpResponseError:
        """
        self._inject_preview_header(kwargs)
        polling: Union[bool, PollingMethod] = kwargs.pop("polling", True)
        lro_delay = kwargs.pop("polling_interval", self._config.polling_interval)
        path_format_arguments = {
            "endpoint": self._serialize.url("self._config.endpoint", self._config.endpoint, "str", skip_quote=True),
        }
        raw_result = super().begin_cancel(  # type: ignore[func-returns-value]
            name=name,
            cls=lambda x, y, z: x,
            **kwargs,
        )
        kwargs.pop("error_map", None)
        lro_headers = kwargs.pop("headers", {})
        lro_headers[_FOUNDRY_FEATURES_HEADER_NAME] = self._JOBS_PREVIEW_HEADER

        if polling is True:
            polling_method: PollingMethod = LROBasePolling(
                lro_delay,
                path_format_arguments=path_format_arguments,
                headers=lro_headers,
                **kwargs,
            )
        elif polling is False:
            polling_method = NoPolling()
        else:
            polling_method = polling

        return LROPoller[None](self._client, raw_result, lambda _: None, polling_method)

    @distributed_trace
    def show_services(  # type: ignore[override]
        self, name: str, node_index: int = 0, **kwargs: Any
    ) -> Optional[Dict[str, ServiceInstance]]:
        """Get the runtime service instances associated with a job's compute node.

        Returns the interactive services (e.g. SSH, JupyterLab, VSCode, TensorBoard)
        currently running on the specified node. The ``<nodeIndex>`` placeholder
        in each service ``endpoint`` is substituted with the requested ``node_index``.

        :param name: The name of the job. Required.
        :type name: str
        :param node_index: Zero-based index of the compute node. Defaults to 0.
        :type node_index: int
        :return: A dict of service name to
            :class:`~azure.ai.projects.models.ServiceInstance`, or ``None`` if no
            services are running on the node.
        :rtype: Optional[dict[str, ~azure.ai.projects.models.ServiceInstance]]
        :raises ~azure.core.exceptions.HttpResponseError:
        """
        self._inject_preview_header(kwargs)
        result = super().show_services(name=name, run_id=name, node_id=node_index, **kwargs)
        if not result or not result.instances:
            return None
        return {k: ServiceInstance._from_rest_object(v, node_index) for k, v in result.instances.items()}

    @distributed_trace
    def stream(self, name: str, **kwargs: Any) -> None:  # type: ignore[override]
        """Stream the logs of a running CommandJob to ``sys.stdout`` until the job reaches
        a terminal state.

        Polls the run details endpoint and incrementally prints any new content from the
        job's streamable log files. Raises an exception if the job ends in a failed state.

        :param name: The name of the job. Required.
        :type name: str
        :raises TypeError: If the job is not a CommandJob.
        :raises RuntimeError: If the job ends in a failed state.
        :raises ~azure.core.exceptions.HttpResponseError:
        """
        self._inject_preview_header(kwargs)
        job = self.get(name=name, **kwargs)
        studio_endpoint: Optional[str] = None
        if job.services:
            studio = job.services.get("Studio")
            if studio is not None:
                studio_endpoint = studio.endpoint

        fileout = sys.stdout
        fileout.write("RunId: {}\n".format(name))
        if studio_endpoint:
            fileout.write("Web View: {}\n".format(studio_endpoint))

        processed_logs: Dict[str, int] = {}
        poll_start_time = time.time()
        details = super()._get_run_details(name=name, run_id=name, **kwargs)
        last_content = ""

        while True:
            status = (details.status or "").lower()
            in_progress = status in _IN_PROGRESS_JOB_STATUSES
            finalizing = status == _FINALIZING_JOB_STATUS
            if not in_progress and not finalizing:
                break

            fileout.flush()
            log_files: Dict[str, str] = details.log_files or {}
            available_logs = _get_sorted_streamable_logs(log_files.keys(), processed_logs)
            last_content = ""
            for current_log in available_logs:
                last_content = _download_log_text(log_files[current_log])
                _incremental_print(last_content, processed_logs, current_log, fileout)

            if finalizing and _FINALIZING_RUN_MARKER in last_content:
                break

            time.sleep(_wait_before_polling(time.time() - poll_start_time))
            details = super()._get_run_details(name=name, run_id=name, **kwargs)

        # Final flush: capture any log lines written between the last poll and the
        # job reaching a terminal state (e.g. on cancel or quick completion).
        final_log_files: Dict[str, str] = details.log_files or {}
        for current_log in _get_sorted_streamable_logs(final_log_files.keys(), processed_logs):
            final_content = _download_log_text(final_log_files[current_log])
            _incremental_print(final_content, processed_logs, current_log, fileout)

        fileout.write("\n")
        fileout.write("Execution Summary\n")
        fileout.write("=================\n")
        fileout.write("RunId: {}\n".format(name))
        if studio_endpoint:
            fileout.write("Web View: {}\n".format(studio_endpoint))

        warnings = details.warnings
        if warnings:
            messages: List[str] = [w.message for w in warnings if w.message]
            if messages:
                fileout.write("\nWarnings:\n")
                for message in messages:
                    fileout.write(message + "\n")
                fileout.write("\n")

        if (details.status or "").lower() == _FAILED_JOB_STATUS:
            error_payload: Any = (
                details.error.as_dict()
                if details.error is not None
                else "Detailed error not set on the run. Please check the logs for details."
            )
            error_text = json.dumps(error_payload, indent=4) if isinstance(error_payload, dict) else error_payload
            raise RuntimeError("Exception : \n {} ".format(error_text))

    def _resolve_output_to_blob_ref(self, output_name: str, output: Union[_Output, Mapping[str, Any]]) -> BlobReference:
        """Resolve a job ``Output`` to a :class:`~azure.ai.projects.models.BlobReference`.

        :param output_name: The output name.
        :type output_name: str
        :param output: The job output object from the Get Job response.
        :type output: ~azure.ai.projects.models.Output or Mapping[str, Any]
        :return: A blob reference describing the storage location and SAS credential.
        :rtype: ~azure.ai.projects.models.BlobReference
        """
        output = _validate_output_for_download(output_name, output)
        assert output.asset_name is not None and output.asset_version is not None
        if output.type == AssetTypes.SAFETENSORS_MODEL:
            model_version = self._models.get(name=output.asset_name, version=output.asset_version)
            credential = self._models.get_credentials(
                name=output.asset_name,
                version=output.asset_version,
                credential_request=_ModelCredentialRequest(blob_uri=model_version.blob_uri),
            )
        else:
            credential = self._datasets.get_credentials(name=output.asset_name, version=output.asset_version)
        return credential.blob_reference

    def _download_blob_reference(self, blob_ref: BlobReference, destination: Path) -> Tuple[int, int]:
        """Download the exact file or the folder contents at ``blob_ref`` into ``destination``.

        :param blob_ref: The blob reference to download.
        :type blob_ref: ~azure.ai.projects.models.BlobReference
        :param destination: Local directory to write files to. Created if missing.
        :type destination: ~pathlib.Path
        :return: A tuple of ``(file_count, total_bytes_downloaded)``.
        :rtype: Tuple[int, int]
        :raises ValueError: If the SAS URI or blob URI is missing.
        """
        if not blob_ref or not blob_ref.credential or not blob_ref.credential.sas_uri:
            raise ValueError("Blob reference is missing a SAS URI credential.")
        if not blob_ref.blob_uri:
            raise ValueError("Blob reference is missing the blob URI.")

        prefix = _blob_uri_to_prefix(blob_ref.blob_uri)
        sas_uri = blob_ref.credential.sas_uri

        destination.mkdir(parents=True, exist_ok=True)

        with ContainerClient.from_container_url(container_url=sas_uri) as container_client:
            list_prefix = (prefix + "/") if prefix else ""
            blobs = [
                blob
                for blob in container_client.list_blobs(name_starts_with=prefix or None, include=["metadata"])
                if blob.name == prefix or blob.name.startswith(list_prefix)
            ]
            all_names = {b.name for b in blobs}

            file_count = 0
            total_bytes = 0
            for blob in blobs:
                blob_name = blob.name
                is_folder = _is_folder_marker(blob, all_names)
                if blob_name == prefix:
                    if is_folder:
                        continue
                    relative = blob_name.rsplit("/", 1)[-1]
                else:
                    relative = blob_name[len(list_prefix) :]
                if not relative:
                    continue
                local_path = destination / relative
                if is_folder:
                    _ensure_dir(local_path)
                    continue
                _ensure_dir(local_path.parent)
                _logger.debug(
                    "[JobsOperations] Downloading blob '%s' → '%s'.",
                    blob_name,
                    local_path,
                )
                downloader = container_client.download_blob(blob=blob_name, max_concurrency=_MAX_CONCURRENCY)
                with open(local_path, "wb") as fh:
                    downloader.readinto(fh)
                file_count += 1
                total_bytes += blob.size or 0
            return file_count, total_bytes

    @distributed_trace
    def download(
        self,
        name: str,
        *,
        download_path: Union[PathLike, str] = ".",
        output_name: Optional[str] = None,
        all: bool = False,  # pylint: disable=redefined-builtin
        **kwargs: Any,
    ) -> None:
        """Download the logs and outputs of a job.

        :param name: The name of the job. Required.
        :type name: str
        :keyword download_path: The local path to be used as the download destination.
            Defaults to ``"."``.
        :paramtype download_path: Union[PathLike, str]
        :keyword output_name: The name of the output to download. Defaults to None.
        :paramtype output_name: Optional[str]
        :keyword all: Specifies if all logs and named outputs should be downloaded.
            Defaults to False.
        :paramtype all: bool
        :raises ValueError: If both ``output_name`` and ``all`` are provided, if
            ``output_name`` does not exist on the job, or if the job is not in a
            terminal state.
        :raises ~azure.core.exceptions.HttpResponseError:
        """
        if output_name is not None and all:
            raise ValueError("Specify either 'output_name' or 'all=True', not both.")

        self._inject_preview_header(kwargs)
        job = self.get(name=name, **kwargs)

        job_status = (job.status or "").lower()
        if job_status not in _TERMINAL_JOB_STATUSES:
            raise ValueError(
                f"Job '{name}' is in state '{job.status}'. Download is allowed only when the job is in "
                f"a terminal state: {sorted(_TERMINAL_JOB_STATUSES)}."
            )

        dest_root = Path(download_path)
        outputs: dict = job.outputs or {}

        # "default" is the special name for the job's default artifact store;
        # route it to the default-artifacts download path.
        if output_name == _DEFAULT_ARTIFACT_STORE_OUTPUT_NAME:
            output_name = None

        if output_name is not None:
            if not outputs or output_name not in outputs:
                raise ValueError(
                    f"Job '{name}' has no output named '{output_name}'. "
                    f"Available outputs: {sorted(outputs.keys())}."
                )
            self._download_named_output(name, output_name, outputs[output_name], dest_root)
            return

        if all:
            for out_name, out in outputs.items():
                if out_name == _DEFAULT_ARTIFACT_STORE_OUTPUT_NAME:
                    continue
                try:
                    self._download_named_output(name, out_name, out, dest_root)
                except ValueError as exc:
                    _logger.warning(
                        "[JobsOperations] Skipping output '%s' for job '%s': %s",
                        out_name,
                        name,
                        exc,
                    )
            self._download_default_artifacts(name, dest_root, **kwargs)
            return

        self._download_default_artifacts(name, dest_root, **kwargs)

    def _download_named_output(
        self,
        job_name: str,
        output_name: str,
        output: Union[_Output, Mapping[str, Any]],
        dest_root: Path,
    ) -> None:
        """Resolve and download a single named output into ``<dest_root>/named-outputs/<output_name>/``.

        :param job_name: The name of the job that owns the output.
        :type job_name: str
        :param output_name: The output name to download.
        :type output_name: str
        :param output: The job output object from the Get Job response.
        :type output: ~azure.ai.projects.models.Output or Mapping[str, Any]
        :param dest_root: The base local directory; the output is written into
            ``<dest_root>/named-outputs/<output_name>/``.
        :type dest_root: ~pathlib.Path
        :raises ValueError: If the output cannot be resolved to a blob reference, or
            if the resolved blob reference is missing the SAS URI / blob URI.
        """
        blob_ref = self._resolve_output_to_blob_ref(output_name, output)
        destination = dest_root / _NAMED_OUTPUTS_DIR / output_name
        _logger.info(
            "[JobsOperations] Downloading output '%s' for job '%s' to '%s'.",
            output_name,
            job_name,
            destination,
        )
        file_count, total_bytes = self._download_blob_reference(blob_ref, destination)
        _logger.info(
            "[JobsOperations] Downloaded %d file(s) (%.2f MB) for output '%s'.",
            file_count,
            total_bytes / (1024 * 1024),
            output_name,
        )

    def _download_default_artifacts(
        self,
        name: str,
        dest_root: Path,
        **kwargs: Any,
    ) -> None:
        """Download the run's default artifacts to ``<dest_root>/artifacts/``.

        :param name: Job name (also used as the run id).
        :type name: str
        :param dest_root: Destination root directory; files are written under ``<dest_root>/artifacts/``.
        :type dest_root: ~pathlib.Path
        :raises ValueError: If the run has no ``experimentId``.
        """
        run = super()._get_run(name=name, run_id=name, **kwargs)
        experiment_id = run.experiment_id
        if not experiment_id:
            raise ValueError(f"Job '{name}' run is missing 'experimentId'; cannot list artifacts.")

        paths = _collect_artifact_paths(super()._list_artifacts, name, experiment_id)
        if not paths:
            _logger.info("[JobsOperations] Job '%s' has no default artifacts to download.", name)
            return

        prefixes = _group_paths_by_prefix(paths)
        uri_map = _resolve_artifact_uris(super()._get_artifact_content_information, name, experiment_id, prefixes)

        artifacts_root = dest_root / _ARTIFACTS_DIR
        artifacts_root.mkdir(parents=True, exist_ok=True)
        _sweep_tmp_files(artifacts_root)

        # Dedup by destination path before launching workers.
        work: Dict[Path, str] = {}
        for path in paths:
            entry = uri_map.get(path)
            if entry is None:
                _logger.warning(
                    "[JobsOperations] Artifact '%s' was listed but no contentUri was returned; skipping.",
                    path,
                )
                continue
            content_uri, _ = entry
            try:
                local_path = _safe_join(artifacts_root, path)
            except ValueError as exc:
                _logger.warning("[JobsOperations] Skipping unsafe artifact path '%s': %s", path, exc)
                continue
            work.setdefault(local_path, content_uri)

        if not work:
            return

        _logger.info(
            "[JobsOperations] Downloading %d default artifact file(s) for job '%s' to '%s'.",
            len(work),
            name,
            artifacts_root,
        )

        workers = max(1, min(_MAX_CONCURRENCY, len(work)))
        total_bytes = 0
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(_download_artifact_to_path, uri, local_path, _MAX_CONCURRENCY): local_path
                for local_path, uri in work.items()
            }
            for future in as_completed(futures):
                local_path = futures[future]
                try:
                    total_bytes += future.result()
                except Exception:
                    _logger.error(
                        "[JobsOperations] Failed to download artifact to '%s'.",
                        local_path,
                    )
                    raise

        _logger.info(
            "[JobsOperations] Downloaded %d default artifact file(s) (%.2f MB) for job '%s'.",
            len(work),
            total_bytes / (1024 * 1024),
            name,
        )
