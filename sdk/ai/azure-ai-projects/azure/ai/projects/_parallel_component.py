# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Parallel component authoring for :mod:`azure.ai.projects.dsl`."""

import inspect
from copy import deepcopy
from dataclasses import asdict, dataclass
from os import PathLike
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional, Union

from .models import AssetTypes, Input, InputOutputModes, JobResourceConfiguration
from .models import Output as _JobOutput

if TYPE_CHECKING:
    from .dsl import Output


@dataclass(frozen=True)
class RunFunction:
    """Entry script for a parallel component, using the AzureML ``init()`` / ``run(mini_batch)`` contract.

    ``code`` is a local directory or versioned same-project ``uri_folder`` data asset URI.
    ``environment`` is a container image string, not an AzureML environment reference.
    ``append_row_to`` optionally binds the rows returned by ``run`` to the component's one
    ``uri_file`` output, for example ``"${{outputs.results}}"``.

    :param code: Directory containing the entry script and its dependencies.
    :type code: str or os.PathLike
    :param entry_script: Script path relative to the code directory.
    :type entry_script: str
    :param environment: Container image containing the parallel runtime and script dependencies.
    :type environment: str
    :param program_arguments: Arguments passed to the script.
    :type program_arguments: str or None
    :param append_row_to: Output expression for appending returned rows.
    :type append_row_to: str or None
    """

    code: Union[str, PathLike[str]]
    entry_script: str
    environment: str
    program_arguments: Optional[str] = None
    append_row_to: Optional[str] = None


def parallel_run_function(  # pylint: disable=too-many-locals,too-many-statements
    *,
    name: str,
    inputs: Dict[str, Input],
    input_data: str,
    task: RunFunction,
    outputs: Optional[Dict[str, Union["Output", _JobOutput]]] = None,
    version: Optional[str] = None,
    display_name: Optional[str] = None,
    mini_batch_size: str = "1",
    mini_batch_error_threshold: int = 0,
    error_threshold: int = 0,
    retry_settings: Optional[Dict[str, int]] = None,
    logging_level: Optional[str] = None,
    max_concurrency_per_instance: int = 1,
    instance_count: Optional[int] = None,
    resources: Optional[JobResourceConfiguration] = None,
) -> Callable[..., SimpleNamespace]:
    """Author an AzureML-style parallel component callable for use inside ``@pipeline``.

    Submission uploads local task code and registers the component before sending a
    ``componentId`` node; anonymous parallel components are never submitted. Registration
    requires backend support. Runtime execution is not implied by successful registration.

    The current service contract accepts exactly one required ``uri_folder`` input, with
    ``input_data`` referencing it, and either no outputs or one required ``uri_file`` append
    output. Partition keys, extra inputs and non-image environments are not supported.
    The script supplies ``init()`` and ``run(mini_batch)``; this API does not wrap a Python
    function body. See the `AzureML parallel component contract
    <https://learn.microsoft.com/azure/machine-learning/how-to-use-parallel-job-in-pipeline>`_.

    :keyword name: Component name, also the default node name.
    :paramtype name: str
    :keyword inputs: One input declaration using ``Input(type="uri_folder")``.
    :paramtype inputs: dict[str, ~azure.ai.projects.models.Input]
    :keyword input_data: Component input expression, such as ``"${{inputs.data}}"``.
    :paramtype input_data: str
    :keyword task: Entry script configuration.
    :paramtype task: ~azure.ai.projects.dsl.RunFunction
    :keyword outputs: Optional single ``uri_file`` output declaration.
    :paramtype outputs: dict[str, ~azure.ai.projects.dsl.Output] or None
    :keyword version: Registered component version; derived from content when omitted.
    :paramtype version: str or None
    :keyword display_name: Component and default node display name.
    :paramtype display_name: str or None
    :keyword mini_batch_size: Number of files per mini-batch.
    :paramtype mini_batch_size: str
    :keyword mini_batch_error_threshold: Allowed failed mini-batches.
    :paramtype mini_batch_error_threshold: int
    :keyword error_threshold: Allowed failed items.
    :paramtype error_threshold: int
    :keyword retry_settings: ``max_retries`` and ``timeout`` (seconds).
    :paramtype retry_settings: dict[str, int] or None
    :keyword logging_level: Parallel runtime logging level.
    :paramtype logging_level: str or None
    :keyword max_concurrency_per_instance: Parallel workers on each instance.
    :paramtype max_concurrency_per_instance: int
    :keyword instance_count: Node instance count; may also be set with ``node.set_resources``.
    :paramtype instance_count: int or None
    :keyword resources: Node resources; unset fields inherit pipeline defaults.
    :paramtype resources: ~azure.ai.projects.models.JobResourceConfiguration or None
    :return: A callable accepting the declared input by name and returning a pipeline node.
    :rtype: callable
    """
    # dsl re-exports this module, so its pipeline internals are imported when the API is called.
    from .dsl import _ACTIVE_PIPELINE, Output, _InputRef, _Node, _OutputRef, _check_display_name

    _check_display_name(display_name)
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Parallel component name must be a non-empty string.")
    if len(inputs) != 1:
        raise ValueError("Parallel components require exactly one uri_folder input.")
    input_name, declaration = next(iter(inputs.items()))
    if (
        not isinstance(declaration, Input)
        or declaration.type != AssetTypes.URI_FOLDER
        or declaration.path is not None
        or declaration.value is not None
    ):
        raise ValueError("Parallel input must declare Input(type='uri_folder') without a path or value.")
    if input_data != f"${{{{inputs.{input_name}}}}}":
        raise ValueError("input_data must reference the parallel component's uri_folder input.")
    if not isinstance(task, RunFunction):
        raise TypeError("Parallel task must be a RunFunction.")
    if not task.code or not task.entry_script or not isinstance(task.environment, str) or not task.environment.strip():
        raise ValueError("RunFunction requires code, entry_script and a container image environment.")
    outputs = outputs or {}
    if len(outputs) > 1 or any(
        not isinstance(output, (Output, _JobOutput)) or output.type != AssetTypes.URI_FILE
        for output in outputs.values()
    ):
        raise ValueError("Parallel components support at most one uri_file append output.")
    expected_append = f"${{{{outputs.{next(iter(outputs))}}}}}" if outputs else None
    if task.append_row_to != expected_append:
        raise ValueError("append_row_to must reference the single output, or be omitted when there are no outputs.")
    spec: Dict[str, Any] = {
        "name": name,
        "type": "parallel",
        "inputs": {input_name: {"type": AssetTypes.URI_FOLDER}},
        "outputs": {key: {"type": output.type} for key, output in outputs.items()},
        "input_data": input_data,
        "mini_batch_size": str(mini_batch_size),
        "mini_batch_error_threshold": mini_batch_error_threshold,
        "error_threshold": error_threshold,
        "retry_settings": dict(retry_settings) if retry_settings is not None else {"max_retries": 0, "timeout": 60},
        "max_concurrency_per_instance": max_concurrency_per_instance,
        "task": {"type": "run_function", **{key: value for key, value in asdict(task).items() if value is not None}},
    }
    spec["task"]["code"] = str(task.code)
    spec["task"]["environment"] = {"image": task.environment}
    if version is not None:
        spec["version"] = str(version)
    if display_name is not None:
        spec["display_name"] = display_name
    if logging_level is not None:
        spec["logging_level"] = logging_level
    signature = inspect.Signature([inspect.Parameter(input_name, inspect.Parameter.KEYWORD_ONLY)])
    output_modes = {key: output.mode or InputOutputModes.READ_WRITE_MOUNT for key, output in outputs.items()}
    input_mode = declaration.mode or InputOutputModes.DOWNLOAD

    def invoke(**kwargs: Any) -> SimpleNamespace:
        context = _ACTIVE_PIPELINE.get()
        if context is None:
            raise RuntimeError(f"Parallel component '{name}' must be called inside a @pipeline function.")
        value = signature.bind(**kwargs).arguments[input_name]
        if not isinstance(value, (_InputRef, _OutputRef)) or value.owner is not context or value.type != "uri_folder":
            raise TypeError(f"Parallel input '{input_name}' needs a uri_folder pipeline input or node output.")
        binding = (
            f"${{{{parent.inputs.{value.name}}}}}"
            if isinstance(value, _InputRef)
            else f"${{{{parent.jobs.{value.node}.outputs.{value.name}}}}}"
        )
        node_name = name
        suffix = 2
        while node_name in context.jobs:
            node_name = f"{name}_{suffix}"
            suffix += 1
        node: Dict[str, Any] = {
            "type": "parallel",
            "component": deepcopy(spec),
            "inputs": {input_name: {"job_input_type": "uri_folder", "uri": binding, "mode": input_mode}},
            "outputs": {key: {"job_output_type": "uri_file", "mode": mode} for key, mode in output_modes.items()},
            "identity": {"type": "managed", "msi_resource_id": context.identity},
            "computeId": context.compute_id,
        }
        if display_name is not None:
            node["display_name"] = display_name
        context.jobs[node_name] = node
        result = _Node(
            context,
            node_name,
            SimpleNamespace(
                **{key: _OutputRef(context, node_name, key, "uri_file", mode) for key, mode in output_modes.items()}
            ),
        )
        if resources is not None:
            result.resources = resources
        result.set_resources(
            instance_count=instance_count, instance_type=context.instance_type if resources is None else None
        )
        return result

    return invoke
