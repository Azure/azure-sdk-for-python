# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Backend names and private test controls. Clients use the native backend by default."""
from typing import Any

#: Name of the older pure-Python request path. Tests only.
BACKEND_NAME_CORE_PYTHON = "core-python"

#: Name of the default request path, which uses azure.cosmos._rust.
BACKEND_NAME_RUST = "rust"

#: Names the private test selector accepts.
VALID_BACKEND_NAMES = (BACKEND_NAME_CORE_PYTHON, BACKEND_NAME_RUST)

#: The path used when no test selection is given.
DEFAULT_BACKEND_NAME = BACKEND_NAME_RUST

#: Private test control. A ``_backend=`` argument wins; otherwise this environment
#: variable decides; otherwise ``DEFAULT_BACKEND_NAME`` is used.
BACKEND_ENV_VAR = "COSMOS_BACKEND"

#: Test-only switch. ``_fault_injection_rules`` is refused unless this is ``"1"``.
#: It also needs a build made with ``--features test-probes``; release builds do
#: not include fault injection.
FAULT_INJECTION_ENV_VAR = "COSMOS_ENABLE_FAULT_INJECTION"


def is_rust_backend(backend: Any) -> bool:
    """Return whether the client uses the native backend.

    :param backend: Backend candidate whose name is inspected.
    :type backend: typing.Any
    :return: Whether the backend uses the default request path.
    :rtype: bool
    """
    return getattr(backend, "name", None) == BACKEND_NAME_RUST
