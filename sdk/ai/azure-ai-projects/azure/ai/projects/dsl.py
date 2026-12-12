# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Python authoring for Foundry command and parallel components and pipeline jobs."""

import ast
import base64
import inspect
import json
import re
import textwrap
from copy import deepcopy
from contextvars import ContextVar
from dataclasses import dataclass
from functools import wraps
from os import PathLike
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple, Union, get_type_hints, overload

from ._component_runner import _PRIMITIVE_OUTPUT_TYPES
from ._component_source import (
    _ComponentSource,
    _RUNNER_NAME,
    _copy_source_tree,
    _source_for_component,
    _stage_component_runner,
    _stage_component_source,
)
from ._parallel_component import RunFunction, parallel_component, parallel_run_function
from .models import (
    AssetTypes,
    CommandJob,
    Input,
    InputOutputModes,
    JobResourceConfiguration,
    PipelineJob,
    QueueSettings,
)
from .models import Output as _JobOutput

# Keep Input available for explicit imports without documenting the same model twice in Sphinx.
__all__ = [
    "Output",
    "RunFunction",
    "component",
    "do_while",
    "dynamic",
    "load_component",
    "parallel_component",
    "parallel_run_function",
    "pipeline",
    "programmed_training",
]

_DYNAMIC_PROPERTY = "azureml.pipelines.dynamic"
_DYNAMIC_EXECUTOR_MODULE = "azure.ai.projects._dynamic_executor"
# Image used by inline command components without their own environment_image_reference.
_DEFAULT_IMAGE = "mcr.microsoft.com/mirror/docker/library/python:3.11-slim"
# Image with azure-ai-projects, used by dynamic nodes and by code= components without their own image,
# because both import azure.ai.projects when they run.
_DYNAMIC_IMAGE = "foundrysdkdocsamples.azurecr.io/foundry-sdk-preview:py311-7324e66"


@dataclass(frozen=True)
class Output:
    """Declare an output of a Python component.

    A parameter declares a writable file or folder with the parameter's name, read-write
    mounted unless ``mode`` is specified. A return annotation declares a single primitive
    output named ``output`` of type ``boolean``, ``string``, ``integer``, or ``number``.
    Mark a boolean return with ``is_control=True`` to use it as a loop condition.
    """

    type: Union[str, AssetTypes]
    mode: Optional[Union[str, InputOutputModes]] = None
    is_control: bool = False


@dataclass(frozen=True)
class _Port:
    name: str
    type: str
    conversion: str
    mode: Optional[Union[str, InputOutputModes]] = None
    is_control: bool = False


@dataclass(frozen=True)
class _InputRef:
    owner: object
    name: str
    type: str


@dataclass(frozen=True)
class _NodeInputRef:
    owner: object
    node: str
    name: str


@dataclass(frozen=True)
class _DynamicInputRef(_InputRef):
    """A pipeline input inside a running @dynamic function, carrying its resolved value."""

    value: Any

    def result(self) -> Any:
        """Return the value this input resolved to when the dynamic node started.

        :return: The converted primitive value, or the local path of a uri_file or uri_folder input.
        :rtype: Any
        """
        return self.value


@dataclass(frozen=True)
class _OutputRef:
    owner: object
    node: str
    name: str
    # None for outputs of a loaded component, whose interface is known only to the service.
    type: Optional[str]
    mode: Optional[Union[str, InputOutputModes]]
    is_control: bool = False


class _LoadedOutputs:
    """Outputs of a loaded component node, resolved by attribute name."""

    def __init__(self, context: "_PipelineContext", node: str) -> None:
        self._context = context
        self._node = node

    def __getattr__(self, name: str) -> _OutputRef:
        if name.startswith("_"):
            raise AttributeError(name)
        return _OutputRef(self._context, self._node, name, None, InputOutputModes.READ_WRITE_MOUNT)


_ACTIVE_PIPELINE: ContextVar[Optional["_PipelineContext"]] = ContextVar("foundry_pipeline", default=None)
_DATA_PORT_TYPES = (AssetTypes.URI_FILE, AssetTypes.URI_FOLDER)
_PRIMITIVES: Dict[Any, Tuple[str, str]] = {
    str: ("string", "str"),
    int: ("integer", "int"),
    float: ("number", "float"),
    bool: ("boolean", "bool"),
}


def _component_ports(func: Callable[..., Any]) -> Tuple[List[_Port], List[_Port]]:
    inputs: List[_Port] = []
    outputs: List[_Port] = []
    annotations = get_type_hints(func)
    for parameter in inspect.signature(func).parameters.values():
        if parameter.kind not in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY):
            raise TypeError(f"Component '{func.__name__}' supports only named parameters.")
        annotation = annotations.get(parameter.name, parameter.annotation)
        if isinstance(annotation, Output):
            if annotation.type not in _DATA_PORT_TYPES:
                raise ValueError(f"Component output '{parameter.name}' must be a uri_file or uri_folder.")
            if annotation.is_control:
                raise ValueError("Only a boolean return output can be a control output.")
            if parameter.default is not inspect.Parameter.empty:
                raise TypeError(f"Component output '{parameter.name}' cannot have a default.")
            outputs.append(
                _Port(
                    parameter.name,
                    annotation.type,
                    "str",
                    annotation.mode if annotation.mode is not None else InputOutputModes.READ_WRITE_MOUNT,
                )
            )
        elif isinstance(annotation, Input):
            if annotation.type not in _DATA_PORT_TYPES or annotation.path or annotation.value or annotation.mode:
                raise ValueError(
                    f"Component input '{parameter.name}' supports only Input(type='uri_file') "
                    "or Input(type='uri_folder')."
                )
            inputs.append(_Port(parameter.name, annotation.type, "str"))
        elif annotation in _PRIMITIVES:
            component_type, conversion = _PRIMITIVES[annotation]
            inputs.append(_Port(parameter.name, component_type, conversion))
        else:
            raise TypeError(f"Component parameter '{parameter.name}' needs a primitive, Input, or Output annotation.")
    returned = annotations.get("return")
    if isinstance(returned, Output):
        if returned.type not in _PRIMITIVE_OUTPUT_TYPES or returned.mode is not None:
            raise ValueError("A component return output must be boolean, string, integer, or number without a mode.")
        if returned.is_control and returned.type != "boolean":
            raise ValueError("Only a boolean return output can be a control output.")
        if any(port.name == "output" for port in outputs):
            raise ValueError("A component return output conflicts with the parameter output named 'output'.")
        outputs.append(_Port("output", returned.type, "str", is_control=returned.is_control))
    return inputs, outputs


def _function_script(func: Callable[..., Any], ports: List[_Port], return_type: Optional[str]) -> str:
    try:
        source_file = inspect.getsourcefile(func)
        if source_file is None:
            raise OSError("no source file")
        function_tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
        module_tree = ast.parse(Path(source_file).read_text(encoding="utf-8"))
    except (OSError, TypeError, SyntaxError) as error:
        raise ValueError(f"Component '{func.__name__}' must be defined in a readable Python source file.") from error

    if len(function_tree.body) != 1 or not isinstance(function_tree.body[0], ast.FunctionDef):
        raise TypeError(f"Component '{func.__name__}' must be a synchronous Python function.")
    definition = function_tree.body[0]
    if definition.name != func.__name__:
        raise ValueError(f"Component '{func.__name__}' must be defined by its original function name.")

    free_vars = inspect.getclosurevars(func)
    if free_vars.nonlocals:
        raise ValueError(
            f"Component '{func.__name__}' cannot capture enclosing variables: {sorted(free_vars.nonlocals)}."
        )
    globals_needed = set(free_vars.globals)
    imports: List[str] = []
    for statement in module_tree.body:
        if isinstance(statement, ast.Import):
            names = {alias.asname or alias.name.split(".")[0] for alias in statement.names}
        elif isinstance(statement, ast.ImportFrom):
            names = {alias.asname or alias.name for alias in statement.names}
        else:
            continue
        if names & globals_needed:
            imports.append(ast.unparse(statement))
            globals_needed -= names
    if globals_needed:
        raise ValueError(
            f"Component '{func.__name__}' uses unsupported module globals: {sorted(globals_needed)}. "
            "Import dependencies at module scope or inside the function."
        )

    definition.decorator_list = []
    definition.returns = None
    for parameter in definition.args.posonlyargs + definition.args.args + definition.args.kwonlyargs:
        parameter.annotation = None
    definition.args.defaults = []
    definition.args.kw_defaults = [None] * len(definition.args.kwonlyargs)

    arguments: List[str] = []
    for index, port in enumerate(ports, start=1):
        value = f"sys.argv[{index}]"
        if port.conversion == "bool":
            value = f"({value} == 'True')"
        elif port.conversion != "str":
            value = f"{port.conversion}({value})"
        arguments.append(f"{port.name}={value}")

    call = f"{definition.name}({', '.join(arguments)})"
    if return_type is not None:
        imports.append(f"from {Path(_RUNNER_NAME).stem} import _write_primitive_output")
        call = f"_write_primitive_output({return_type!r}, {call})"
    return "\n".join(
        ["import sys", *imports, "", ast.unparse(definition), "", "if __name__ == '__main__':", f"    {call}", ""]
    )


class _PipelineContext:
    def __init__(self, compute_id: str, image: str, identity: str, instance_type: Optional[str]) -> None:
        self.compute_id = compute_id
        self.image = image
        self.identity = identity
        self.instance_type = instance_type
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.code_dirs: List[TemporaryDirectory] = []
        self.code_dirs_by_root: Dict[Path, TemporaryDirectory] = {}
        self.parallel_code_dirs: Dict[Tuple[Path, str], TemporaryDirectory] = {}

    def _source_command(
        self, source: _ComponentSource, function: str, ports: List[_Port], is_dynamic: bool, return_type: Optional[str]
    ) -> str:
        if is_dynamic:
            settings = {
                "compute_id": self.compute_id,
                "image": self.image,
                "identity": self.identity,
                "instance_type": self.instance_type,
            }
            encoded = base64.urlsafe_b64encode(json.dumps(settings, sort_keys=True).encode("utf-8")).decode("ascii")
            return f"python -m {_DYNAMIC_EXECUTOR_MODULE} {encoded} {source.module} {function}"
        port_spec = ",".join(f"{port.name}:{port.conversion}" for port in ports) or "-"
        option = f"--return-type {return_type} " if return_type is not None else ""
        return f"python {_RUNNER_NAME} {option}{source.module} {function} {port_spec}"

    def add(  # pylint: disable=too-many-statements,too-many-branches
        self,
        func: Callable[..., Any],
        inputs: List[_Port],
        outputs: List[_Port],
        arguments: Dict[str, Any],
        source: Optional[_ComponentSource],
        pipeline_context: Optional["_PipelineContext"] = None,
        is_dynamic: bool = False,
        display_name: Optional[str] = None,
        image: Optional[str] = None,
        command: Optional[str] = None,
        code_root: Optional[Path] = None,
    ) -> SimpleNamespace:
        name = func.__name__
        suffix = 2
        while name in self.jobs:
            name = f"{func.__name__}_{suffix}"
            suffix += 1

        bound_inputs: Dict[str, Input] = {}
        for port in inputs:
            value = arguments[port.name]
            if isinstance(value, _InputRef):
                if value.owner is not self or value.type != port.type:
                    raise ValueError(f"Component input '{port.name}' has an incompatible pipeline input.")
                serialized = f"${{{{parent.inputs.{value.name}}}}}"
            elif isinstance(value, _OutputRef):
                if value.owner is not self or (value.type is not None and value.type != port.type):
                    raise ValueError(f"Component input '{port.name}' has an incompatible node output.")
                if value.type is None and port.type in _DATA_PORT_TYPES:
                    # A loaded component's output takes its type from the authored input it feeds, so the
                    # node declares it and the graph connects the two steps.
                    self.jobs[value.node]["outputs"].setdefault(
                        value.name, {"job_output_type": port.type, "mode": InputOutputModes.READ_WRITE_MOUNT}
                    )
                serialized = f"${{{{parent.jobs.{value.node}.outputs.{value.name}}}}}"
            elif port.type in _DATA_PORT_TYPES:
                raise TypeError(f"Component input '{port.name}' needs a pipeline input or node data output.")
            elif type(value) in _PRIMITIVES and _PRIMITIVES[type(value)][1] == port.conversion:
                serialized = str(value)
            else:
                raise TypeError(f"Component input '{port.name}' has an incompatible primitive value.")
            input_type = port.type if port.type in _DATA_PORT_TYPES else AssetTypes.LITERAL
            bound_inputs[port.name] = Input(type=input_type, value=serialized)

        data_outputs = [port for port in outputs if port.type in _DATA_PORT_TYPES]
        if pipeline_context is not None:
            node: Dict[str, Any] = {
                "type": "pipeline",
                "component": {
                    "name": name,
                    "version": "1",
                    "type": "pipeline",
                    "inputs": {port.name: {"type": port.type} for port in inputs},
                    "outputs": {port.name: {"type": port.type} for port in outputs},
                    "jobs": pipeline_context.jobs,
                },
                "inputs": {
                    port_name: {"job_input_type": "literal", "value": value.value}
                    for port_name, value in bound_inputs.items()
                },
                "outputs": {port.name: {"job_output_type": port.type, "mode": port.mode} for port in data_outputs},
            }
            if pipeline_context.compute_id != self.compute_id:
                node["compute"] = pipeline_context.compute_id
        else:
            return_type = next((port.type for port in outputs if port.type in _PRIMITIVE_OUTPUT_TYPES), None)
            arguments_in_command = " ".join(
                [f'"${{{{inputs.{port.name}}}}}"' for port in inputs]
                + [f'"${{{{outputs.{port.name}}}}}"' for port in data_outputs]
            )
            code_dir: Optional[TemporaryDirectory] = None
            if command is not None:
                if code_root is not None:
                    # pylint: disable-next=consider-using-with
                    code_dir = TemporaryDirectory(prefix="foundry-component-yaml-")
                    self.code_dirs.append(code_dir)
                    _copy_source_tree(code_root, Path(code_dir.name), code_root, [])
            elif source is None:
                code_dir = TemporaryDirectory(prefix="foundry-component-")
                self.code_dirs.append(code_dir)
                code_path = Path(code_dir.name)
                if return_type is not None:
                    _stage_component_runner(code_path)
                (code_path / "component.py").write_text(
                    _function_script(func, inputs + data_outputs, return_type), encoding="utf-8"
                )
                command = "python component.py " + arguments_in_command
            else:
                shared_code_dir = self.code_dirs_by_root.get(source.root)
                if shared_code_dir is None:
                    # pylint: disable-next=consider-using-with
                    code_dir = TemporaryDirectory(prefix="foundry-component-source-")
                    self.code_dirs.append(code_dir)
                    self.code_dirs_by_root[source.root] = code_dir
                    _stage_component_source(source.root, Path(code_dir.name))
                else:
                    code_dir = shared_code_dir
                if not (Path(code_dir.name) / source.relative_file).is_file():
                    raise ValueError(f"Component '{func.__name__}' source file is excluded by its code ignore rules.")
                command = self._source_command(source, func.__name__, inputs + data_outputs, is_dynamic, return_type)
                if arguments_in_command:
                    command += " " + arguments_in_command

            job = CommandJob(
                command=command,
                code=None if code_dir is None else code_dir.name,
                environment_image_reference=image or (_DYNAMIC_IMAGE if source is not None else self.image),
                compute=self.compute_id,
                user_assigned_identity_id=self.identity,
                resources=(
                    None
                    if self.instance_type is None
                    else JobResourceConfiguration({"instanceType": self.instance_type})
                ),
                inputs=bound_inputs,
                outputs={
                    port.name: _JobOutput(type=port.type, asset_name=port.name, mode=port.mode) for port in data_outputs
                },
            )
            node = PipelineJob._command_node(name, job, self.compute_id)  # pylint: disable=protected-access
            if is_dynamic:
                node["component"]["properties"] = {_DYNAMIC_PROPERTY: "true"}
        for port in inputs:
            if port.type not in _DATA_PORT_TYPES:
                node["component"]["inputs"][port.name]["type"] = port.type
        for port in outputs:
            if port.type in _PRIMITIVE_OUTPUT_TYPES:
                spec = node["component"]["outputs"].setdefault(port.name, {"type": port.type})
                if port.is_control:
                    spec["is_control"] = True
        if display_name is not None:
            # The portal graph labels nodes by their node display name, so default it to the component's.
            node["component"]["display_name"] = display_name
            node["display_name"] = display_name
        self.jobs[name] = node
        return _Node(
            self,
            name,
            SimpleNamespace(
                **{
                    port.name: _OutputRef(
                        self,
                        name,
                        port.name,
                        port.type,
                        (port.mode or InputOutputModes.READ_WRITE_MOUNT) if port.type in _DATA_PORT_TYPES else None,
                        port.is_control,
                    )
                    for port in outputs
                }
            ),
        )

    def add_loaded(
        self,
        component_name: str,
        component_id: str,
        arguments: Dict[str, Any],
        output_types: Optional[Dict[str, str]] = None,
    ) -> "_Node":
        name = component_name
        suffix = 2
        while name in self.jobs:
            name = f"{component_name}_{suffix}"
            suffix += 1

        inputs: Dict[str, Dict[str, str]] = {}
        for input_name, value in arguments.items():
            if isinstance(value, _InputRef):
                if value.owner is not self:
                    raise ValueError(f"Component input '{input_name}' has an incompatible pipeline input.")
                serialized = f"${{{{parent.inputs.{value.name}}}}}"
            elif isinstance(value, _OutputRef):
                if value.owner is not self:
                    raise ValueError(f"Component input '{input_name}' has an incompatible node output.")
                serialized = f"${{{{parent.jobs.{value.node}.outputs.{value.name}}}}}"
            elif type(value) in _PRIMITIVES:
                serialized = str(value)
            else:
                raise TypeError(
                    f"Component input '{input_name}' needs a primitive value, pipeline input, or node output."
                )
            inputs[input_name] = {"job_input_type": "literal", "value": serialized}

        node: Dict[str, Any] = {
            "type": "command",
            "componentId": component_id,
            "inputs": inputs,
            "outputs": {},
            "identity": {"type": "managed", "msi_resource_id": self.identity},
        }
        if self.instance_type is not None:
            node["resources"] = {"instance_type": self.instance_type}
        self.jobs[name] = node
        if output_types is None:
            return _Node(self, name, _LoadedOutputs(self, name))  # type: ignore[arg-type]
        # The component's interface is known, so its outputs are declared and typed like authored ones.
        node["outputs"] = {
            output_name: {"job_output_type": output_type, "mode": InputOutputModes.READ_WRITE_MOUNT}
            for output_name, output_type in output_types.items()
        }
        return _Node(
            self,
            name,
            SimpleNamespace(
                **{
                    output_name: _OutputRef(self, name, output_name, output_type, InputOutputModes.READ_WRITE_MOUNT)
                    for output_name, output_type in output_types.items()
                }
            ),
        )


class _Node(SimpleNamespace):
    """A pipeline node returned by calling a component inside ``@pipeline``.

    Like azure-ai-ml pipeline nodes, runtime configuration is set on the node rather than passed as
    component inputs: ``node.display_name``, ``node.compute``, ``node.resources``,
    ``node.set_resources(...)``, ``node.queue_settings`` and ``node.set_queue_settings(...)``.
    """

    def __init__(self, context: _PipelineContext, name: str, outputs: SimpleNamespace) -> None:
        super().__init__(outputs=outputs)
        self._context = context
        self._name = name
        self._properties: Optional[Dict[str, Any]] = None
        self._shm_size: Optional[str] = None

    @property
    def _graph_node(self) -> Dict[str, Any]:
        return self._context.jobs[self._name]

    @property
    def inputs(self) -> SimpleNamespace:
        """Return named input references for loop feedback mappings."""
        return SimpleNamespace(
            **{name: _NodeInputRef(self._context, self._name, name) for name in self._graph_node.get("inputs", {})}
        )

    @property
    def display_name(self) -> Optional[str]:
        """Display name of this node; defaults to the component's ``display_name``, or None when unset.

        :rtype: str or None
        """
        return self._graph_node.get("display_name")

    @display_name.setter
    def display_name(self, value: Optional[str]) -> None:
        if value is None:
            self._graph_node.pop("display_name", None)
            return
        _check_display_name(value)
        self._graph_node["display_name"] = value

    @property
    def compute(self) -> str:
        """Compute resource ID for this node; defaults to the pipeline's ``default_compute``."""
        key = "computeId" if self._graph_node["type"] == "parallel" else "compute"
        return self._graph_node.get(key, self._context.compute_id)

    @compute.setter
    def compute(self, value: str) -> None:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Node compute must be a non-empty compute resource ID.")
        key = "computeId" if self._graph_node["type"] == "parallel" else "compute"
        self._graph_node[key] = value

    @property
    def resources(self) -> JobResourceConfiguration:
        """A copy of this command or parallel node's resources.

        Assign ``node.resources`` or call :meth:`set_resources` to change them; mutating the returned
        object does not update the node.
        """
        resources = self._command_resources()
        data: Dict[str, Any] = {}
        if "instance_count" in resources:
            data["instanceCount"] = resources["instance_count"]
        if "instance_type" in resources:
            data["instanceType"] = resources["instance_type"]
        if "shm_size" in resources:
            data["shmSize"] = resources["shm_size"]
        if "properties" in resources:
            data["properties"] = resources["properties"]
        return JobResourceConfiguration(data)

    @resources.setter
    def resources(self, value: JobResourceConfiguration) -> None:
        if not isinstance(value, JobResourceConfiguration):
            raise TypeError("Node resources must be a JobResourceConfiguration.")
        self._command_resources()
        unsupported = set(value.as_dict()) - {"instanceCount", "instanceType", "shmSize", "properties"}
        if unsupported:
            raise ValueError(f"Pipeline node '{self._name}' does not support resource fields {sorted(unsupported)}.")
        self._properties = value.properties
        self._shm_size = value.shm_size
        self._write_resources(value.instance_count, value.instance_type or self._context.instance_type)

    def set_resources(
        self,
        *,
        instance_count: Optional[int] = None,
        instance_type: Optional[str] = None,
        shm_size: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update the given resource fields of this command or parallel node, keeping the others.

        Values are sent to the service as given; the service decides which apply to the node's compute.
        Pass ``properties={}`` to send no properties.

        :keyword instance_count: Number of instances.
        :paramtype instance_count: int
        :keyword instance_type: Instance type, such as ``"Singularity.D4_v3"``.
        :paramtype instance_type: str
        :keyword shm_size: Size of the container's shared memory block, such as ``"2g"``.
        :paramtype shm_size: str
        :keyword properties: Additional resource properties, such as
            ``{"AISuperComputer": {"SLATier": "Premium"}}`` for a Singularity virtual cluster.
        :paramtype properties: dict[str, any]
        """
        resources = self._command_resources()
        if shm_size is not None:
            self._shm_size = shm_size
        if properties is not None:
            self._properties = properties
        self._write_resources(
            resources.get("instance_count") if instance_count is None else instance_count,
            resources.get("instance_type") if instance_type is None else instance_type,
        )

    @property
    def queue_settings(self) -> Optional[QueueSettings]:
        """A copy of this command node's queue settings, or None when unset.

        ``priority`` is not a typed attribute of :class:`~azure.ai.projects.models.QueueSettings`;
        read it with ``settings.get("priority")``.
        """
        self._command_resources()
        data = self._graph_node.get("queue_settings")
        if not data:
            return None
        mapping: Dict[str, Any] = {}
        if "job_tier" in data:
            mapping["jobTier"] = data["job_tier"]
        if "priority" in data:
            mapping["priority"] = data["priority"]
        return QueueSettings(mapping)

    @queue_settings.setter
    def queue_settings(self, value: Optional[QueueSettings]) -> None:
        self._command_resources()
        self._graph_node.pop("queue_settings", None)
        if value is None:
            return
        if not isinstance(value, QueueSettings):
            raise TypeError("Node queue_settings must be a QueueSettings.")
        self.set_queue_settings(job_tier=value.job_tier, priority=value.get("priority"))

    def set_queue_settings(self, *, job_tier: Optional[str] = None, priority: Optional[str] = None) -> None:
        """Update the given queue settings of this command node, keeping the others.

        Values are sent to the service as given, like azure-ai-ml ``set_queue_settings``.

        :keyword job_tier: Job tier, such as ``"Premium"``.
        :paramtype job_tier: str
        :keyword priority: Job priority, such as ``"high"``.
        :paramtype priority: str
        """
        self._command_resources()
        settings = dict(self._graph_node.get("queue_settings") or {})
        if job_tier is not None:
            settings["job_tier"] = job_tier
        if priority is not None:
            settings["priority"] = priority
        if settings:
            self._graph_node["queue_settings"] = settings

    def _command_resources(self) -> Dict[str, Any]:
        if self._graph_node["type"] not in ("command", "parallel"):
            raise TypeError(f"Pipeline node '{self._name}' is not a command or parallel node and has no resources.")
        return self._graph_node.get("resources", {})

    def _write_resources(self, instance_count: Optional[int], instance_type: Optional[str]) -> None:
        resources: Dict[str, Any] = {}
        if instance_count is not None:
            resources["instance_count"] = instance_count
        if instance_type is not None:
            resources["instance_type"] = instance_type
        if self._shm_size is not None:
            resources["shm_size"] = self._shm_size
        if self._properties:
            resources["properties"] = self._properties
        if resources:
            self._graph_node["resources"] = resources
        else:
            self._graph_node.pop("resources", None)


@overload
def component(
    func: Callable[..., Any],
    *,
    code: Optional[Union[str, PathLike[str]]] = None,
    display_name: Optional[str] = None,
    name: Optional[str] = None,
    version: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
    is_deterministic: Optional[bool] = None,
    resources: Optional[Union[JobResourceConfiguration, Dict[str, Any]]] = None,
    environment_image_reference: Optional[str] = None,
    environment: Any = None,
    distribution: Any = None,
) -> Callable[..., SimpleNamespace]: ...


@overload
def component(
    func: None = None,
    *,
    code: Optional[Union[str, PathLike[str]]] = None,
    display_name: Optional[str] = None,
    name: Optional[str] = None,
    version: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
    is_deterministic: Optional[bool] = None,
    resources: Optional[Union[JobResourceConfiguration, Dict[str, Any]]] = None,
    environment_image_reference: Optional[str] = None,
    environment: Any = None,
    distribution: Any = None,
) -> Callable[[Callable[..., Any]], Callable[..., SimpleNamespace]]: ...


def component(
    func: Optional[Callable[..., Any]] = None,
    *,
    code: Optional[Union[str, PathLike[str]]] = None,
    display_name: Optional[str] = None,
    name: Optional[str] = None,
    version: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
    is_deterministic: Optional[bool] = None,
    resources: Optional[Union[JobResourceConfiguration, Dict[str, Any]]] = None,
    environment_image_reference: Optional[str] = None,
    environment: Any = None,
    distribution: Any = None,
) -> Union[Callable[..., SimpleNamespace], Callable[[Callable[..., Any]], Callable[..., SimpleNamespace]]]:
    """Decorate a Python function to create a command node when invoked inside a pipeline.

    With ``code``, snapshot that directory and import the original module at runtime.
    Otherwise, package the function body as a standalone script. Code-backed components
    require the authoring SDK and their other imports in the container image.

    ``command_component`` is an alias of ``component``, matching the azure-ai-ml / mldesigner name.

    The returned node exposes ``outputs`` plus azure-ai-ml style runtime settings:
    ``node.display_name``, ``node.compute``, ``node.resources``
    (a :class:`~azure.ai.projects.models.JobResourceConfiguration`)
    and ``node.set_resources(instance_count=..., instance_type=..., properties=...)``. Unset values
    default to the enclosing ``@pipeline`` keywords.

    :param func: The Python function to decorate, or None to create a decorator.
    :type func: callable or None
    :keyword code: Source directory to include with the component.
    :paramtype code: str or os.PathLike or None
    :keyword display_name: Display name of the component, also used as the default display name of
        each node created from it. Defaults to None, which shows the node name.
    :paramtype display_name: str or None
    :keyword name: Name of the registered component. Defaults to the function name. Node names
        still default to the function name.
    :paramtype name: str or None
    :keyword version: Version of the registered component. Defaults to a version derived from the
        component's content.
    :paramtype version: str or None
    :keyword description: Description of the component. Defaults to the function's full, unmodified
        docstring when None.
    :paramtype description: str or None
    :keyword tags: Tags of the component.
    :paramtype tags: dict[str, str] or None
    :keyword is_deterministic: Whether the component is deterministic, sent as the component's
        ``is_deterministic`` field. Defaults to None, which leaves the service default.
    :paramtype is_deterministic: bool or None
    :keyword resources: Default resources of each node created from the component, applied as
        ``node.resources = resources`` for a
        :class:`~azure.ai.projects.models.JobResourceConfiguration` or as
        ``node.set_resources(**resources)`` for a dictionary. ``node.set_resources(...)`` on a node
        still overrides them.
    :paramtype resources: ~azure.ai.projects.models.JobResourceConfiguration or dict[str, any] or None
    :keyword environment_image_reference: Container image reference of the component, such as
        ``"mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04"``. Each node created from the component
        runs in this image, and the image is part of the registered component spec. Defaults to None:
        a component with ``code`` uses ``foundrysdkdocsamples.azurecr.io/foundry-sdk-preview:py311-7324e66``,
        which provides ``azure-ai-projects`` for importing its module, and an inline component uses
        ``mcr.microsoft.com/mirror/docker/library/python:3.11-slim``.
    :paramtype environment_image_reference: str or None
    :keyword environment: Not supported. Any value other than None raises ValueError; use
        ``environment_image_reference`` with a container image reference instead.
    :paramtype environment: any
    :keyword distribution: Not supported. Any value other than None raises ValueError.
    :paramtype distribution: any
    :return: A callable that adds the function as a pipeline node.
    :rtype: callable
    :raises ValueError: If ``environment_image_reference`` is not a non-empty string, or ``environment`` or
        ``distribution`` is set.
    """
    _check_display_name(display_name)
    if environment_image_reference is not None and (
        not isinstance(environment_image_reference, str) or not environment_image_reference.strip()
    ):
        raise ValueError("Component environment_image_reference must be a non-empty container image reference string.")
    if environment is not None:
        raise ValueError(
            "Component environment is not supported for Foundry command components; use "
            "environment_image_reference='<container image reference>' instead."
        )
    if distribution is not None:
        raise ValueError("Component distribution is not supported for Foundry command components.")

    def decorate(source_func: Callable[..., Any]) -> Callable[..., SimpleNamespace]:
        component_fields = {
            key: value
            for key, value in (
                ("name", name),
                ("version", version),
                ("description", source_func.__doc__ if description is None else description),
                ("tags", tags),
                ("is_deterministic", is_deterministic),
            )
            if value is not None
        }
        inputs, outputs = _component_ports(source_func)
        source = _source_for_component(source_func, code) if code is not None else None
        input_names = {port.name for port in inputs}
        input_signature = inspect.Signature(
            [
                parameter
                for parameter in inspect.signature(source_func).parameters.values()
                if parameter.name in input_names
            ]
        )

        @wraps(source_func)
        def invoke(**kwargs: Any) -> SimpleNamespace:
            context = _ACTIVE_PIPELINE.get()
            if context is None:
                raise RuntimeError(f"Component '{source_func.__name__}' must be called inside a @pipeline function.")
            bound = input_signature.bind(**kwargs)
            bound.apply_defaults()
            node = context.add(
                source_func,
                inputs,
                outputs,
                dict(bound.arguments),
                source,
                display_name=display_name,
                image=environment_image_reference,
            )
            node._graph_node["component"].update(deepcopy(component_fields))  # pylint: disable=protected-access
            if isinstance(resources, JobResourceConfiguration):
                node.resources = JobResourceConfiguration(deepcopy(resources.as_dict()))
            elif resources is not None:
                node.set_resources(**deepcopy(resources))
            return node

        return invoke

    return decorate(func) if func is not None else decorate


command_component = component

_LOADED_COMPONENT_ID = re.compile(r"/components/([^/]+)/versions/[^/]+$")


def load_component(component_id: Union[str, "PathLike[str]"]) -> Callable[..., SimpleNamespace]:
    """Load an existing command component as a pipeline step, from a registry or from a YAML file.

    With a component version ID, such as one in an Azure ML registry, calling the result inside a
    ``@pipeline`` adds a node that references the component by ``componentId`` instead of an inline
    definition, so its code, image and command come from the registered component. Pass its inputs as
    keyword arguments: primitive values, pipeline inputs or other nodes' outputs. Read its outputs by
    name from ``node.outputs``, for example ``node.outputs.greeting``, and pass them to other steps. The
    service checks the names and types against the registered component when the job is submitted, so
    an output of a loaded component cannot be returned directly as a pipeline output. When an output
    feeds an input of an authored ``@component``, the node declares that output with the input's type
    so the service links the two steps.

    With a path to an Azure ML command component YAML file (``.yml`` or ``.yaml``), the step is an
    inline component built from the file, like one authored with ``@component``: its ``code`` folder,
    resolved relative to the YAML file, is uploaded on submission, its ``command`` runs unchanged, and
    it is registered with its ``name`` and ``version``. The file supports ``name``, ``version``,
    ``display_name``, ``description``, ``tags``, ``is_deterministic``, ``inputs`` and ``outputs``,
    ``code``, ``command`` and ``environment`` with an ``image``. Inputs may be ``string``, ``integer``,
    ``number``, ``boolean``, ``uri_file`` or ``uri_folder`` with ``default`` and ``description``;
    outputs may be ``uri_file`` or ``uri_folder`` with ``mode``. A primitive input with a ``default``
    can be omitted, and the default is bound on the node. Optional inputs and ``$[[...]]`` command
    segments are not supported, because every command argument must resolve to a bound value. Its
    outputs are typed, so they can also be returned as pipeline outputs. Loading the file requires PyYAML (``pip install "pyyaml>=6.0"``).

    The node is named after the component and inherits the pipeline's compute, identity and
    instance type. Loading does not call the service.

    :param component_id: ID of the component version, such as
        ``"azureml://registries/<registry>/components/<name>/versions/<version>"``, or the path of a
        command component YAML file.
    :type component_id: str or os.PathLike
    :return: A callable that adds the component as a pipeline node.
    :rtype: callable
    :raises ValueError: If ``component_id`` is neither a YAML path nor ends with
        ``/components/<name>/versions/<version>``, or the YAML file uses an unsupported field or value.
    :raises ImportError: If a YAML file is given and PyYAML is not installed.
    """
    if isinstance(component_id, PathLike) or (
        isinstance(component_id, str) and component_id.lower().endswith((".yml", ".yaml"))
    ):
        return _yaml_step(Path(component_id))
    match = _LOADED_COMPONENT_ID.search(component_id) if isinstance(component_id, str) else None
    if match is None:
        raise ValueError(
            "component_id must be a component version ID ending with /components/<name>/versions/<version>, "
            f"got {component_id!r}."
        )
    return _loaded_step(match.group(1), component_id)


def _loaded_step(
    component_name: str, component_id: str, output_types: Optional[Dict[str, str]] = None
) -> Callable[..., SimpleNamespace]:
    def invoke(**kwargs: Any) -> SimpleNamespace:
        context = _ACTIVE_PIPELINE.get()
        if context is None:
            raise RuntimeError(f"Component '{component_name}' must be called inside a @pipeline function.")
        return context.add_loaded(component_name, component_id, kwargs, output_types)

    invoke.__name__ = component_name
    invoke.__qualname__ = component_name
    return invoke


_YAML_COMPONENT_FIELDS = frozenset(
    (
        "$schema",
        "type",
        "name",
        "version",
        "display_name",
        "description",
        "tags",
        "is_deterministic",
        "inputs",
        "outputs",
        "code",
        "command",
        "environment",
    )
)
_YAML_PRIMITIVE_CONVERSIONS = {"string": "str", "integer": "int", "number": "float", "boolean": "bool"}
_YAML_INPUT_FIELDS = frozenset(("type", "default", "description"))
_YAML_OUTPUT_FIELDS = frozenset(("type", "mode", "description"))


def _yaml_step(path: Path) -> Callable[..., SimpleNamespace]:  # pylint: disable=too-many-locals,too-many-branches
    try:
        import yaml  # type: ignore[import-untyped]  # pylint: disable=import-outside-toplevel
    except ImportError as e:
        raise ImportError(
            "PyYAML (>=6.0) is required to load components from YAML files. "
            'Install it with: pip install "pyyaml>=6.0"'  # pylint: disable=implicit-str-concat
        ) from e

    with open(path, "r", encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    if not isinstance(spec, dict):
        raise ValueError(f"Component YAML '{path}' must contain a mapping.")
    unsupported = sorted(set(spec) - _YAML_COMPONENT_FIELDS)
    if unsupported:
        raise ValueError(f"Component YAML '{path}' has unsupported fields {unsupported}.")
    if spec.get("type", "command") != "command":
        raise ValueError(
            f"Component YAML '{path}' has type {spec.get('type')!r}; only command components are supported."
        )
    name = spec.get("name")
    if not isinstance(name, str) or not name.isidentifier():
        raise ValueError(f"Component YAML '{path}' needs a name that is a valid identifier, got {name!r}.")
    command = spec.get("command")
    if not isinstance(command, str) or not command.strip():
        raise ValueError(f"Component YAML '{path}' needs a command.")
    if "$[[" in command:
        raise ValueError(f"Component YAML '{path}' command uses optional $[[...]] segments, which are not supported.")
    environment = spec.get("environment")
    if (
        not isinstance(environment, dict)
        or set(environment) != {"image"}
        or not isinstance(environment["image"], str)
        or not environment["image"].strip()
    ):
        raise ValueError(
            f"Component YAML '{path}' needs an environment with only an image, such as "
            "'environment: {image: mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu22.04}'; "
            "environment assets, conda files and builds are not supported."
        )
    code_root: Optional[Path] = None
    code = spec.get("code")
    if code is not None:
        if not isinstance(code, str) or code.startswith("azureml:"):
            raise ValueError(f"Component YAML '{path}' code must be a local folder, got {code!r}.")
        code_root = (path.resolve().parent / code).resolve()
        if not code_root.is_dir():
            raise ValueError(f"Component YAML '{path}' code must be a local folder, got {code!r}.")
    _check_display_name(spec.get("display_name"))

    inputs: List[_Port] = []
    input_specs: Dict[str, Dict[str, Any]] = {}
    defaults: Dict[str, Any] = {}
    for input_name, input_spec in (spec.get("inputs") or {}).items():
        if not isinstance(input_spec, dict) or not set(input_spec) <= _YAML_INPUT_FIELDS:
            raise ValueError(
                f"Component YAML '{path}' input '{input_name}' must be a mapping with only "
                f"{sorted(_YAML_INPUT_FIELDS)}."
            )
        input_type = input_spec.get("type")
        if input_type in _DATA_PORT_TYPES:
            conversion = "path"
        elif input_type in _YAML_PRIMITIVE_CONVERSIONS:
            conversion = _YAML_PRIMITIVE_CONVERSIONS[input_type]
        else:
            raise ValueError(f"Component YAML '{path}' input '{input_name}' has unsupported type {input_type!r}.")
        inputs.append(_Port(input_name, input_type, conversion))
        input_specs[input_name] = deepcopy(input_spec)
        if "default" in input_spec:
            default = input_spec["default"]
            if input_type in _DATA_PORT_TYPES or type(default) not in _PRIMITIVES:
                raise ValueError(f"Component YAML '{path}' input '{input_name}' has an unsupported default.")
            # Bind the default explicitly: command arguments must resolve to bound values.
            defaults[input_name] = float(default) if conversion == "float" and type(default) is int else default

    outputs: List[_Port] = []
    for output_name, output_spec in (spec.get("outputs") or {}).items():
        if (
            not isinstance(output_spec, dict)
            or not set(output_spec) <= _YAML_OUTPUT_FIELDS
            or output_spec.get("type") not in _DATA_PORT_TYPES
        ):
            raise ValueError(
                f"Component YAML '{path}' output '{output_name}' must be uri_file or uri_folder with only "
                f"{sorted(_YAML_OUTPUT_FIELDS)}."
            )
        outputs.append(_Port(output_name, output_spec["type"], "path", output_spec.get("mode")))

    component_fields = {
        key: deepcopy(spec[key])
        for key in ("name", "version", "description", "tags", "is_deterministic")
        if spec.get(key) is not None
    }
    if "version" in component_fields:
        component_fields["version"] = str(component_fields["version"])

    def step() -> None:
        """Carries the YAML component's name, which add() uses as the node name."""

    step.__name__ = step.__qualname__ = name

    def invoke(**kwargs: Any) -> SimpleNamespace:
        context = _ACTIVE_PIPELINE.get()
        if context is None:
            raise RuntimeError(f"Component '{name}' must be called inside a @pipeline function.")
        unknown = sorted(set(kwargs) - set(input_specs))
        if unknown:
            raise TypeError(f"Component '{name}' got unexpected inputs {unknown}.")
        missing = sorted(set(input_specs) - set(kwargs) - set(defaults))
        if missing:
            raise TypeError(f"Component '{name}' is missing required inputs {missing}.")
        node = context.add(
            step,
            inputs,
            outputs,
            {**defaults, **kwargs},
            None,
            display_name=spec.get("display_name"),
            image=environment["image"],
            command=command,
            code_root=code_root,
        )
        component_spec = node._graph_node["component"]  # pylint: disable=protected-access
        for input_name, input_spec in input_specs.items():
            component_spec["inputs"][input_name].update(deepcopy(input_spec))
        for output_name, output_spec in (spec.get("outputs") or {}).items():
            if "description" in output_spec:
                component_spec["outputs"][output_name]["description"] = output_spec["description"]
        component_spec.update(deepcopy(component_fields))
        return node

    invoke.__name__ = invoke.__qualname__ = name
    return invoke


def _step_from_component_resource(resource: Dict[str, Any]) -> Callable[..., SimpleNamespace]:
    """Build a pipeline step from a registered component version returned by the service.

    :param resource: Component version resource with ``id`` and ``properties.componentSpec``.
    :type resource: dict
    :return: A callable that adds the component as a pipeline node with typed outputs.
    :rtype: callable
    :raises ValueError: If the resource is not a command component version.
    """
    component_id = resource.get("id") if isinstance(resource, dict) else None
    properties = resource.get("properties") if isinstance(resource, dict) else None
    spec = properties.get("componentSpec") if isinstance(properties, dict) else None
    if not isinstance(component_id, str) or not component_id or not isinstance(spec, dict):
        raise ValueError("The service did not return a component version with an ID and specification.")
    if spec.get("type") != "command":
        raise ValueError(
            f"Component '{spec.get('name')}' is a {spec.get('type')!r} component; only command components "
            "can be used as pipeline steps."
        )
    outputs = spec.get("outputs") or {}
    output_types = {name: port["type"] for name, port in outputs.items()}
    return _loaded_step(spec["name"], component_id, output_types)


def _check_display_name(display_name: Optional[str]) -> None:
    if display_name is not None and (not isinstance(display_name, str) or not display_name.strip()):
        raise ValueError("display_name must be a non-empty string or None.")


@overload
def dynamic(func: Callable[..., Any], *, code: Union[str, PathLike[str]] = ".") -> Callable[..., SimpleNamespace]: ...


@overload
def dynamic(
    func: None = None, *, code: Union[str, PathLike[str]] = "."
) -> Callable[[Callable[..., Any]], Callable[..., SimpleNamespace]]: ...


def dynamic(
    func: Optional[Callable[..., Any]] = None, *, code: Union[str, PathLike[str]] = "."
) -> Union[Callable[..., SimpleNamespace], Callable[[Callable[..., Any]], Callable[..., SimpleNamespace]]]:
    """Decorate a Python function whose pipeline steps are decided when the pipeline runs.

    Calling it inside a ``@pipeline`` adds a dynamic command node. When that node runs, the
    function is called with the node's resolved inputs; each input's ``result()`` returns its
    value. Components the function calls become a Pipeline component that the service runs in
    place of the dynamic node. The dynamic node runs in
    ``foundrysdkdocsamples.azurecr.io/foundry-sdk-preview:py311-7324e66``, which provides
    ``azure-ai-projects``. Components it calls follow the ``@component`` image rule: their own
    ``environment_image_reference``, otherwise that SDK image for components with ``code`` and
    ``mcr.microsoft.com/mirror/docker/library/python:3.11-slim`` for inline components. They inherit
    the enclosing pipeline's compute, identity, and instance type.

    The ``code`` directory is snapshotted and must contain the function and the components it
    calls.
    Dynamic functions cannot declare outputs.

    :param func: The Python function to decorate, or None to create a decorator.
    :type func: callable or None
    :keyword code: Source directory containing the function, relative to its source file.
        Defaults to the source file's directory.
    :paramtype code: str or os.PathLike
    :return: A callable that adds the function as a dynamic pipeline node.
    :rtype: callable
    """

    def decorate(source_func: Callable[..., Any]) -> Callable[..., SimpleNamespace]:
        inputs, outputs = _component_ports(source_func)
        if outputs:
            raise TypeError(f"Dynamic function '{source_func.__name__}' cannot declare outputs.")
        source = _source_for_component(source_func, code)
        input_signature = inspect.signature(source_func)

        @wraps(source_func)
        def invoke(**kwargs: Any) -> SimpleNamespace:
            context = _ACTIVE_PIPELINE.get()
            if context is None:
                raise RuntimeError(
                    f"Dynamic function '{source_func.__name__}' must be called inside a @pipeline function."
                )
            bound = input_signature.bind(**kwargs)
            bound.apply_defaults()
            return context.add(source_func, inputs, [], dict(bound.arguments), source, is_dynamic=True)

        return invoke

    return decorate(func) if func is not None else decorate


def pipeline(  # pylint: disable=too-many-statements
    *,
    default_compute: str,
    user_assigned_identity_id: str,
    instance_type: Optional[str] = None,
    display_name: Optional[str] = None,
    description: Optional[str] = None,
    tags: Optional[Dict[str, str]] = None,
    experiment_name: Optional[str] = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorate a pipeline builder; calling it returns a native Foundry PipelineJob.

    Compute, identity, and instance type are inherited by each command and parallel node. Container images
    belong to components: see ``@component(environment_image_reference=...)``.
    Data inputs support remote ``uri_file`` and ``uri_folder`` assets.
    Resource settings are sent as given and are not inferred from the compute type.
    Calling it inside another pipeline adds a nested Pipeline component and returns
    parent-owned output references instead of a standalone job. A different nested
    compute resource ID is retained on that Pipeline node.
    Description belongs to the standalone job or nested Pipeline component. Tags
    belong to a standalone job; calling a pipeline with tags inside another pipeline
    raises ValueError rather than discarding them.

    :keyword default_compute: Default compute resource ID inherited by the pipeline nodes. A node can
        override it by setting its ``compute``.
    :paramtype default_compute: str
    :keyword user_assigned_identity_id: Identity resource ID inherited by the pipeline nodes.
    :paramtype user_assigned_identity_id: str
    :keyword instance_type: Instance type inherited by the pipeline nodes. Omit it to let the
        service choose, for example on an attached AKS cluster.
    :paramtype instance_type: str or None
    :keyword display_name: Display name of the pipeline job, or of the nested Pipeline component and its
        default node display name. Defaults to the function name for a pipeline job.
    :paramtype display_name: str or None
    :keyword description: Description of the PipelineJob or nested Pipeline component. Defaults to
        the function's full, unmodified docstring when None or empty.
    :paramtype description: str or None
    :keyword tags: Tags of the top-level PipelineJob.
    :paramtype tags: dict[str, str] or None
    :keyword experiment_name: Accepted only for Azure ML compatibility; Foundry ignores it. Set the
        experiment with create_or_update(experiment_name=...) instead.
    :paramtype experiment_name: str or None
    :return: A decorator for a pipeline builder function.
    :rtype: callable
    """
    del experiment_name  # Accepted only for Azure ML compatibility; Foundry ignores it.
    _check_display_name(display_name)

    def decorate(func: Callable[..., Any]) -> Callable[..., Any]:  # pylint: disable=too-many-statements
        signature = inspect.signature(func)
        annotations = get_type_hints(func)
        pipeline_description = description if description else func.__doc__

        @wraps(func)
        def build(  # pylint: disable=too-many-branches,too-many-statements
            *args: Any, **kwargs: Any
        ) -> Union[PipelineJob, SimpleNamespace]:
            bound = signature.bind(*args, **kwargs)
            bound.apply_defaults()
            parent = _ACTIVE_PIPELINE.get()
            if parent is not None and tags is not None:
                raise ValueError("tags are top-level PipelineJob metadata and cannot be set on a nested pipeline.")
            context = _PipelineContext(default_compute, _DEFAULT_IMAGE, user_assigned_identity_id, instance_type)
            if parent is not None:
                context.code_dirs_by_root.update(parent.code_dirs_by_root)
            job_inputs: Dict[str, Input] = {}
            input_ports: List[_Port] = []
            references: Dict[str, _InputRef] = {}
            for name, value in bound.arguments.items():
                annotation = annotations.get(name, signature.parameters[name].annotation)
                if isinstance(annotation, Input):
                    if annotation.type not in _DATA_PORT_TYPES or (
                        parent is None and (not isinstance(value, Input) or value.type != annotation.type)
                    ):
                        raise TypeError(f"Pipeline input '{name}' requires Input(type='{annotation.type}', path=...).")
                    if parent is None:
                        if not value.path or "://" not in value.path:
                            raise ValueError(
                                f"Pipeline input '{name}' requires a remote URI; local files are not supported."
                            )
                        job_inputs[name] = value
                    port_type: str = annotation.type
                    conversion = "str"
                elif annotation in _PRIMITIVES and (
                    parent is not None or type(value) is annotation  # pylint: disable=unidiomatic-typecheck
                ):
                    if parent is None:
                        job_inputs[name] = Input(type=AssetTypes.LITERAL, value=str(value))
                    port_type, conversion = _PRIMITIVES[annotation]
                else:
                    raise TypeError(f"Pipeline input '{name}' needs a matching primitive or uri_file Input value.")
                input_ports.append(_Port(name, port_type, conversion))
                references[name] = _InputRef(context, name, port_type)

            token = _ACTIVE_PIPELINE.set(context)
            job: Optional[Union[PipelineJob, SimpleNamespace]] = None
            try:
                try:
                    result = func(**references)
                finally:
                    _ACTIVE_PIPELINE.reset(token)
                job_outputs: Dict[str, Dict[str, Any]] = {}
                output_ports: List[_Port] = []
                if result is not None:
                    if not isinstance(result, dict):
                        raise TypeError("Pipeline outputs must be returned as a dictionary of node outputs.")
                    for name, value in result.items():
                        if not isinstance(value, _OutputRef) or value.owner is not context:
                            raise TypeError(f"Pipeline output '{name}' must reference an output from this pipeline.")
                        if value.type is None:
                            raise TypeError(
                                f"Pipeline output '{name}' cannot reference '{value.node}.{value.name}', an output "
                                "of a loaded component; pass it to another step instead."
                            )
                        node_outputs = context.jobs[value.node]["outputs"]
                        node_output = node_outputs.get(value.name, {})
                        if "path" in node_output or "value" in node_output:
                            raise ValueError(
                                f"Node output '{value.node}.{value.name}' cannot bind to multiple pipeline outputs."
                            )
                        binding = f"${{{{parent.outputs.{name}}}}}"
                        if parent is None and value.type not in _PRIMITIVE_OUTPUT_TYPES:
                            node_output["path"] = binding
                        else:
                            node_outputs[value.name] = {"job_output_type": AssetTypes.LITERAL, "value": binding}
                        job_outputs[name] = {"jobOutputType": value.type}
                        if value.mode is not None:
                            job_outputs[name]["mode"] = value.mode
                        output_ports.append(_Port(name, value.type, "str", value.mode, value.is_control))

                if parent is None:
                    job = PipelineJob(
                        display_name=display_name or func.__name__,
                        description=pipeline_description,
                        tags=tags,
                        compute_id=default_compute,
                        settings={"default_compute": default_compute, "force_rerun": True},
                        inputs=job_inputs,
                        outputs=job_outputs,
                        jobs=context.jobs,
                    )
                    job._component_code_dirs = context.code_dirs  # pylint: disable=protected-access
                else:
                    node = parent.add(
                        func,
                        input_ports,
                        output_ports,
                        dict(bound.arguments),
                        None,
                        pipeline_context=context,
                        display_name=display_name,
                    )
                    if pipeline_description is not None:
                        component_spec = node._graph_node["component"]  # pylint: disable=protected-access
                        component_spec["description"] = pipeline_description
                    parent.code_dirs.extend(context.code_dirs)
                    parent.code_dirs_by_root.update(context.code_dirs_by_root)
                    job = node
                return job
            finally:
                if job is None:
                    for directory in context.code_dirs:
                        directory.cleanup()

        return build

    return decorate


def do_while(  # pylint: disable=protected-access
    *,
    body: SimpleNamespace,
    condition: Optional[_OutputRef] = None,
    mapping: Optional[Mapping[Union[str, _OutputRef], Union[_NodeInputRef, List[_NodeInputRef]]]] = None,
    max_iteration_count: int,
) -> None:
    """Repeat a command or nested pipeline node in the current pipeline.

    The body runs at least once. After each iteration, a false condition stops the loop.
    Other nodes can read the final iteration's results from ``body.outputs``.

    :keyword body: A command or nested pipeline node created in the current pipeline.
    :keyword condition: A boolean control output of the body, such as ``body.outputs.output``.
        Omit to run until the iteration limit.
    :keyword mapping: Body output names or references mapped to one or more ``body.inputs``
        references. These outputs supply the mapped inputs in the next iteration.
    :keyword max_iteration_count: Required maximum number of iterations, from 1 to 1000.
    :raises RuntimeError: If called outside a ``@pipeline`` function.
    :raises ValueError: If the loop body, condition, mapping, or iteration limit is invalid.
    """
    context = _ACTIVE_PIPELINE.get()
    if context is None:
        raise RuntimeError("do_while must be called inside a @pipeline function.")
    if (
        not isinstance(body, _Node)
        or body._context is not context
        or body._graph_node["type"]
        not in (
            "command",
            "pipeline",
        )
    ):
        raise ValueError("do_while body must be a command or pipeline node from the current pipeline.")
    if (
        not isinstance(max_iteration_count, int)
        or isinstance(max_iteration_count, bool)
        or not 1 <= max_iteration_count <= 1000
    ):
        raise ValueError("do_while max_iteration_count must be an integer from 1 to 1000.")

    body_binding = f"${{{{parent.jobs.{body._name}}}}}"
    if any(job.get("type") == "do_while" and job["body"] == body_binding for job in context.jobs.values()):
        raise ValueError("A node cannot be the body of more than one do_while loop.")
    if condition is not None and (
        not isinstance(condition, _OutputRef)
        or condition.owner is not context
        or condition.node != body._name
        or condition.type != "boolean"
        or not condition.is_control
    ):
        raise ValueError("do_while condition must be a boolean control output of its body.")

    bindings: Dict[str, List[str]] = {}
    mapped_inputs = set()
    if mapping is not None and not isinstance(mapping, Mapping):
        raise ValueError("do_while mapping must map body outputs to body inputs.")
    for output, inputs in (mapping or {}).items():
        output_ref = getattr(body.outputs, output, None) if isinstance(output, str) else output
        if not isinstance(output_ref, _OutputRef) or output_ref.owner is not context or output_ref.node != body._name:
            raise ValueError("do_while mapping keys must be outputs of its body.")
        input_refs = inputs if isinstance(inputs, list) else [inputs]
        if not input_refs:
            raise ValueError("do_while mapping values must include at least one input of its body.")
        for input_ref in input_refs:
            if (
                not isinstance(input_ref, _NodeInputRef)
                or input_ref.owner is not context
                or input_ref.node != body._name
            ):
                raise ValueError("do_while mapping values must be inputs of its body.")
            if input_ref.name in mapped_inputs:
                raise ValueError(f"do_while maps body input '{input_ref.name}' more than once.")
            mapped_inputs.add(input_ref.name)
            bindings.setdefault(output_ref.name, []).append(input_ref.name)

    loop: Dict[str, Any] = {
        "type": "do_while",
        "body": body_binding,
        "mapping": bindings,
        "limits": {"max_iteration_count": max_iteration_count},
    }
    if condition is not None:
        loop["condition"] = condition.name
    name = f"{body._name}_loop"
    suffix = 2
    while name in context.jobs:
        name = f"{body._name}_loop_{suffix}"
        suffix += 1
    context.jobs[name] = loop


# Imported last: the module adds nodes through the pipeline context defined above.
from . import _programmed_training as programmed_training  # pylint: disable=wrong-import-position
