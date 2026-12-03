# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Own replacement-test databases through setup, assertions and cleanup."""

from common.throughput_fixtures import owned_database, owned_database_async

__all__ = ["owned_database", "owned_database_async"]
