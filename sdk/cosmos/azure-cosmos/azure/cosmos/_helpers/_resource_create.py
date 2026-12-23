# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
from collections.abc import Mapping


def partition_key_paths(partition_key):
    """Check a container's partition key and return its paths.

    :param partition_key: The partition key definition supplied by the app.
    :type partition_key: ~azure.cosmos.PartitionKey or dict
    :return: The partition key paths as a list.
    :rtype: list[str]
    :raises TypeError: The partition key isn't a mapping.
    :raises ValueError: The partition key doesn't list any paths.
    """
    example = 'For example, use PartitionKey(path="/customerId").'
    if partition_key is None:
        raise TypeError(f"partition_key cannot be None. {example}")
    if not isinstance(partition_key, Mapping):
        raise TypeError(f"partition_key must be a PartitionKey object or a partition key dictionary. {example}")
    paths = partition_key.get("paths")
    if (not isinstance(paths, (list, tuple)) or not paths
            or not all(isinstance(path, str) for path in paths)):
        raise ValueError(f"partition_key must list at least one path. {example}")
    return list(paths)
