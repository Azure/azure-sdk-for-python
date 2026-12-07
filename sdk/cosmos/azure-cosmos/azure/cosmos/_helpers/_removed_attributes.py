# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Clear error messages for public members that were removed from the SDK.

Looking up a removed member still raises ``AttributeError``, as for any missing
attribute, but the message also says why the member is gone and what to use
instead. Misspelled names get Python's usual message with nothing added.
"""

from typing import Mapping

_USERS_REMOVED = "Cosmos DB users and permissions are not supported in this version of the SDK."
_OFFER_REMOVED = "It was removed in this version of the SDK. Use get_throughput() instead."
_CONFLICTS_NOT_AVAILABLE = (
    "Conflict APIs are not available in this preview. They are planned for general availability."
)

REMOVED_CLIENT_ATTRIBUTES: Mapping[str, str] = {
    "get_database_account": (
        "Account settings are not part of this client. Read them through the Azure "
        "management API, for example with the azure-mgmt-cosmosdb package."
    ),
}

REMOVED_DATABASE_ATTRIBUTES: Mapping[str, str] = {
    "read_offer": _OFFER_REMOVED,
    "get_user_client": _USERS_REMOVED,
    "list_users": _USERS_REMOVED,
    "query_users": _USERS_REMOVED,
    "create_user": _USERS_REMOVED,
    "upsert_user": _USERS_REMOVED,
    "replace_user": _USERS_REMOVED,
    "delete_user": _USERS_REMOVED,
}

REMOVED_CONTAINER_ATTRIBUTES: Mapping[str, str] = {
    "scripts": (
        "Stored procedures, triggers, and user-defined functions are not supported in this "
        "version of the SDK."
    ),
    "is_system_key": (
        "Containers with a system-defined partition key are not supported in this version "
        "of the SDK. To check a container, use "
        'container.read()["partitionKey"].get("systemKey", False).'
    ),
    "read_offer": _OFFER_REMOVED,
    "list_conflicts": _CONFLICTS_NOT_AVAILABLE,
    "query_conflicts": _CONFLICTS_NOT_AVAILABLE,
    "get_conflict": _CONFLICTS_NOT_AVAILABLE,
    "delete_conflict": _CONFLICTS_NOT_AVAILABLE,
}

# The async client must await read(), so its example differs.
REMOVED_ASYNC_CONTAINER_ATTRIBUTES: Mapping[str, str] = {
    **REMOVED_CONTAINER_ATTRIBUTES,
    "is_system_key": (
        "Containers with a system-defined partition key are not supported in this version "
        "of the SDK. To check a container, use "
        '(await container.read())["partitionKey"].get("systemKey", False).'
    ),
}


def missing_attribute(owner: object, name: str, removed: Mapping[str, str]) -> AttributeError:
    """Build the error for a missing attribute, explaining it if the member was removed.

    :param object owner: The object the attribute was looked up on.
    :param str name: The attribute name.
    :param removed: The removed members of the owner's class, with the reason for each.
    :type removed: Mapping[str, str]
    :returns: The error to raise.
    :rtype: AttributeError
    """
    message = f"'{type(owner).__name__}' object has no attribute '{name}'"
    reason = removed.get(name)
    if reason:
        # Leaving out ``name`` stops Python from adding a "Did you mean" hint,
        # which would point at an unrelated member.
        return AttributeError(f"{message}. {reason}", obj=owner)
    return AttributeError(message, name=name, obj=owner)
