# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
"""Let the harness measure a pure-Python SDK checkout (no Rust binding), such as the legacy main branch.

The checkout is pure Python when it has no ``azure_cosmos_rust`` directory. Only then do the
backend helpers answer core-python and the Rust build fields read "none"; a checkout
with the binding keeps every original check. Importing this module does not import the SDK.
"""

import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PURE_PYTHON_SDK = not (PACKAGE_ROOT / "azure_cosmos_rust").is_dir()
CORE_PYTHON = "core-python"
RUST = "rust"
# Runtime label for a client that has no backend object (accepted as core-python by perf_results).
PURE_PYTHON_RUNTIME = "PurePythonClient"


def resolve_backend_name(explicit):
    """Return the only backend this checkout has: core-python (pure-Python SDK) or rust (binding checkout)."""
    only = CORE_PYTHON if PURE_PYTHON_SDK else RUST
    requested = (explicit or os.environ.get("COSMOS_BACKEND") or only).strip().lower()
    if requested != only:
        raise ValueError(f"Backend {requested!r} requested, but this SDK checkout has only {only}")
    return only


def core_python_client_kwargs():
    """Keyword arguments that pin a client to core-python (the pure-Python SDK has no choice to make)."""
    if PURE_PYTHON_SDK:
        return {}
    raise RuntimeError("This SDK checkout has no core-python backend")


def diagnostics_logging_kwargs(enabled):
    """Only legacy Python v4 accepts this switch. v5 uses the logger's level."""
    return {"enable_diagnostics_logging": enabled} if PURE_PYTHON_SDK else {}


def cross_partition_query_kwargs():
    """Keyword arguments a SYNC query_items call needs to read across partitions.

    Legacy Python v4 sync query_items needs enable_cross_partition_query=True
    for a query without a partition key. v5 Python reads across partitions by default
    and rejects that keyword with TypeError. Async calls never pass it: legacy
    Python v4 async sends it on to the HTTP transport, and v5 Python rejects it.
    """
    return {"enable_cross_partition_query": True} if PURE_PYTHON_SDK else {}
