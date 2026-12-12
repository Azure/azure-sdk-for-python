# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Execute Python components and publish primitive outputs."""

import importlib
import json
import os
import re
import sys
from typing import Callable, Dict, Tuple
from urllib.error import HTTPError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen


def _boolean(value: str) -> bool:
    return value == "True"


_CONVERSIONS: Dict[str, Callable[[str], object]] = {
    "str": str,
    "int": int,
    "float": float,
    "bool": _boolean,
}
_PRIMITIVE_OUTPUT_TYPES = {
    "boolean": (bool,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
}


def _run_history_url() -> Tuple[str, str]:
    parsed = urlparse(os.environ.get("MLFLOW_TRACKING_URI", ""))
    path = re.sub(r"^/mlflow/v[12]\.0/", "/history/v1.0/", parsed.path)
    run_id = os.environ.get("MLFLOW_RUN_ID") or os.environ.get("AZUREML_RUN_ID")
    experiment_id = os.environ.get("MLFLOW_EXPERIMENT_ID")
    if not parsed.netloc or not path.startswith("/history/v1.0/") or not run_id or not experiment_id:
        raise RuntimeError(
            "Run History needs MLFLOW_TRACKING_URI, MLFLOW_EXPERIMENT_ID, and MLFLOW_RUN_ID or AZUREML_RUN_ID."
        )
    experiment, run = quote(experiment_id, safe=""), quote(run_id, safe="")
    return f"https://{parsed.netloc}{path}/experimentids/{experiment}/runs/{run}", run_id


def _write_run_history(properties: Dict[str, str]) -> None:
    token = os.environ.get("MLFLOW_TRACKING_TOKEN") or os.environ.get("AZUREML_RUN_TOKEN")
    if not token:
        raise RuntimeError("Run History needs the job's run token (MLFLOW_TRACKING_TOKEN or AZUREML_RUN_TOKEN).")
    url, run_id = _run_history_url()
    request = Request(
        url,
        data=json.dumps({"runId": run_id, "properties": properties}).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="PATCH",
    )
    try:
        with urlopen(request, timeout=60) as response:  # nosec B310 - URL is the job's Run History endpoint.
            status = response.status
    except HTTPError as error:
        raise RuntimeError(f"Failed to write Run History properties: HTTP {error.code}.") from error
    if status != 200:
        raise RuntimeError(f"Failed to write Run History properties: HTTP {status}.")


def _write_primitive_output(output_type: str, value: object) -> None:
    if type(value) not in _PRIMITIVE_OUTPUT_TYPES[output_type]:
        raise TypeError(f"Component declared a {output_type} output but returned {type(value).__name__}.")
    _write_run_history({"azureml.pipeline.control": json.dumps({"output": value}, allow_nan=False)})


def main() -> None:
    arguments = sys.argv[1:]
    return_type = None
    if arguments[0] == "--return-type":
        return_type = arguments[1]
        arguments = arguments[2:]
    module_name, function_name, port_spec = arguments[:3]
    ports = [] if port_spec == "-" else [port.split(":", 1) for port in port_spec.split(",")]
    values = arguments[3:]
    if len(ports) != len(values):
        raise ValueError(f"Component '{function_name}' expected {len(ports)} arguments, got {len(values)}.")

    wrapped = getattr(importlib.import_module(module_name), function_name)
    function = getattr(wrapped, "__wrapped__", None)
    if function is None:
        raise TypeError(f"Component '{module_name}.{function_name}' is not decorated with @component.")
    result = function(**{name: _CONVERSIONS[conversion](value) for (name, conversion), value in zip(ports, values)})
    if return_type is not None:
        _write_primitive_output(return_type, result)


if __name__ == "__main__":
    main()
