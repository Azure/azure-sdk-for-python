# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Asynchronous adapters for prepared requests and single-page fetches.

Calls use the remaining deadline and do not retry through another backend. Closing a client
releases its resources without closing the caller's credential or interrupting in-flight work.
"""
