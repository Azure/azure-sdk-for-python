# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Adapters for executing prepared Cosmos DB requests.

A call uses its remaining deadline and never falls back to another backend after failure. Closing
a client releases its driver handle without interrupting other clients or in-flight operations.
"""
