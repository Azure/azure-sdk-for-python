# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Compile a @dynamic node's subgraph at job runtime and hand it to the pipeline service.

The service runs this module as the dynamic node's command. It calls the user function with the
node's resolved inputs, registers the resulting graph as a Pipeline component in the job's Foundry
project, and records that component ID on the node's run so the service can expand the subgraph.
"""

import base64
import hashlib
import importlib
import json
import os
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote

from ._component_runner import _CONVERSIONS
from .dsl import _ACTIVE_PIPELINE, _DynamicInputRef, _PipelineContext, _Port, _component_ports
from .operations._job_helper import _version_submission_components

_SUB_PIPELINE_PROPERTY = "azureml.pipelines.dynamicSubPipelineComponentId"
_COMPONENT_HASH_PROPERTY = "client_component_hash"
_FOUNDRY_FEATURES = {"Foundry-Features": "Jobs=V1Preview"}
_SETTING_NAMES = ("compute_id", "identity", "image", "instance_type")


def _decode_settings(value: str) -> Dict[str, str]:
    settings = json.loads(base64.urlsafe_b64decode(value.encode("ascii")).decode("utf-8"))
    if not isinstance(settings, dict) or sorted(settings) != sorted(_SETTING_NAMES):
        raise ValueError("Dynamic node settings are malformed.")
    return settings


def _project_endpoint() -> str:
    parts = os.environ.get("AZUREML_ARM_WORKSPACE_NAME", "").split("@")
    if len(parts) != 3 or parts[2] != "AML" or not parts[0] or not parts[1]:
        raise RuntimeError(
            "Dynamic pipelines require a Foundry project job; AZUREML_ARM_WORKSPACE_NAME must be "
            "'<account>@<project>@AML'."
        )
    return f"https://{parts[0]}.services.ai.azure.com/api/projects/{quote(parts[1], safe='')}"


def _compile(
    function: Callable[..., Any], ports: List[_Port], values: List[str], settings: Dict[str, str]
) -> Tuple[Dict[str, Any], _PipelineContext]:
    """Call a dynamic function and return the Pipeline component spec it creates.

    :param function: The undecorated dynamic function.
    :type function: callable
    :param ports: Input ports of the dynamic function.
    :type ports: list
    :param values: Resolved input values from the command line, in port order.
    :type values: list[str]
    :param settings: Compute, image, identity, and instance type inherited by created nodes.
    :type settings: dict[str, str]
    :return: The Pipeline component spec and the context owning its staged code directories.
    :rtype: tuple[dict[str, Any], _PipelineContext]
    """
    if len(ports) != len(values):
        raise ValueError(f"Dynamic function '{function.__name__}' expected {len(ports)} inputs, got {len(values)}.")
    context = _PipelineContext(
        settings["compute_id"], settings["image"], settings["identity"], settings["instance_type"]
    )
    references = {
        port.name: _DynamicInputRef(context, port.name, port.type, _CONVERSIONS[port.conversion](value))
        for port, value in zip(ports, values)
    }
    token = _ACTIVE_PIPELINE.set(context)
    try:
        try:
            result = function(**references)
        finally:
            _ACTIVE_PIPELINE.reset(token)
        if result is not None:
            raise TypeError(f"Dynamic function '{function.__name__}' cannot return outputs.")
        if not context.jobs:
            raise ValueError(f"Dynamic function '{function.__name__}' did not create any pipeline nodes.")
        nested = sorted(name for name, node in context.jobs.items() if node.get("type") != "command")
        if nested:
            raise ValueError(f"Dynamic function '{function.__name__}' can create only command nodes, not {nested}.")
    except BaseException:
        for directory in context.code_dirs:
            directory.cleanup()
        raise
    spec = {
        "type": "pipeline",
        "inputs": {port.name: {"type": port.type} for port in ports},
        "jobs": context.jobs,
    }
    return spec, context


def _register(jobs_operations: Any, spec: Dict[str, Any], run_id: str) -> str:
    """Register a compiled subgraph under a content-derived name and return its component ID.

    :param jobs_operations: The project's jobs operations.
    :type jobs_operations: ~azure.ai.projects.operations.JobsOperations
    :param spec: The Pipeline component spec with resolved code.
    :type spec: dict[str, Any]
    :param run_id: ID of the dynamic node's run.
    :type run_id: str
    :return: The registered Pipeline component ID.
    :rtype: str
    """
    spec_hash = hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    name = "mldyn-" + hashlib.sha256(f"{run_id}\0{spec_hash}".encode("utf-8")).hexdigest()[:32]
    registered = (
        jobs_operations._component_registration._register_command_component(  # pylint: disable=protected-access
            name=name,
            version="1",
            component={
                "properties": {
                    "componentSpec": {**spec, "name": name, "version": "1"},
                    "isAnonymous": True,
                    "properties": {_COMPONENT_HASH_PROPERTY: spec_hash},
                }
            },
            headers=dict(_FOUNDRY_FEATURES),
        )
    )
    component_id = (registered or {}).get("id")
    if not isinstance(component_id, str) or not component_id.lower().endswith(f"/components/{name}/versions/1"):
        raise RuntimeError(f"Pipeline component {name}/1 registration returned an invalid component ID.")
    return component_id


def _write_run_history(properties: Dict[str, str]) -> None:
    """Add properties to this node's run through the job's MLflow tracking credentials.

    :param properties: Run properties to add.
    :type properties: dict[str, str]
    """
    try:
        import mlflow  # type: ignore  # pylint: disable=import-outside-toplevel
        from mlflow.tracking import MlflowClient  # type: ignore  # pylint: disable=import-outside-toplevel
        from mlflow.utils.rest_utils import http_request  # type: ignore  # pylint: disable=import-outside-toplevel
    except ImportError as error:
        raise ImportError(
            "Dynamic pipeline nodes need MLflow to record their compiled subgraph; "
            "install 'azure-ai-projects[dynamic]' in the job image."
        ) from error

    run = mlflow.active_run() or mlflow.start_run()
    credentials = MlflowClient()._tracking_client.store.get_host_creds()  # pylint: disable=protected-access
    credentials.host = credentials.host.replace("mlflow/v2.0", "mlflow/v1.0").replace("mlflow/v1.0", "history/v1.0")
    response = http_request(
        host_creds=credentials,
        endpoint=f"/experimentids/{run.info.experiment_id}/runs/{run.info.run_id}",
        method="PATCH",
        json={"runId": run.info.run_id, "properties": properties},
    )
    if response.status_code != 200:
        raise RuntimeError(f"Failed to record the compiled subgraph on the run: HTTP {response.status_code}.")


def _create_client() -> Any:
    from azure.identity import ManagedIdentityCredential  # pylint: disable=import-outside-toplevel
    from ._patch import AIProjectClient  # pylint: disable=import-outside-toplevel

    client_id = os.environ.get("DEFAULT_IDENTITY_CLIENT_ID")
    if not client_id:
        raise RuntimeError(
            "Dynamic pipeline nodes require a user-assigned managed identity (DEFAULT_IDENTITY_CLIENT_ID)."
        )
    return AIProjectClient(endpoint=_project_endpoint(), credential=ManagedIdentityCredential(client_id=client_id))


def main(argv: Optional[List[str]] = None) -> None:
    arguments = sys.argv[1:] if argv is None else argv
    settings, module_name, function_name = _decode_settings(arguments[0]), arguments[1], arguments[2]
    if os.getcwd() not in sys.path:
        sys.path.insert(0, os.getcwd())
    function = getattr(getattr(importlib.import_module(module_name), function_name), "__wrapped__", None)
    if function is None:
        raise TypeError(f"'{module_name}.{function_name}' is not decorated with @dynamic.")
    ports, _ = _component_ports(function)
    spec, context = _compile(function, ports, arguments[3:], settings)

    run_id = os.environ.get("AZUREML_RUN_ID")
    if not run_id:
        for directory in context.code_dirs:
            directory.cleanup()
        print(json.dumps(spec, indent=2, sort_keys=True))
        return

    with _create_client() as client:
        jobs_operations = client.beta.jobs
        jobs_operations._resolve_graph_code(  # pylint: disable=protected-access
            f"{function_name}-dynamic", spec["jobs"], context.code_dirs
        )
        # Inline Commands stay inside the registered subgraph, so they keep the default version.
        _version_submission_components(spec["jobs"], {})
        component_id = _register(jobs_operations, spec, run_id)
    print(f"Registered dynamic subgraph component: {component_id}")
    _write_run_history({_SUB_PIPELINE_PROPERTY: component_id})


if __name__ == "__main__":
    main()
