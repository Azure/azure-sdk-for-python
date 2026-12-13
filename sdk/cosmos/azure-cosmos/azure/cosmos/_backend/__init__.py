# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Internal code that prepares Cosmos DB requests and sends them for the public clients.

It covers items, batches, multi-item reads, databases, containers and throughput, and it also
checks credentials and client settings before any request is sent. The synchronous and
asynchronous clients both use this package. It is not part of the public API.
"""
