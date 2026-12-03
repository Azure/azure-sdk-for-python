# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Backend name and test-only settings."""

#: Name of the Rust request path, which uses azure.cosmos._rust.
BACKEND_NAME_RUST = "rust"

#: Test-only switch. ``_fault_injection_rules`` is refused unless this is ``"1"``.
#: It also needs a build made with ``--features test-probes``; release builds do
#: not include fault injection.
FAULT_INJECTION_ENV_VAR = "COSMOS_ENABLE_FAULT_INJECTION"
