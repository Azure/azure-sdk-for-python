# --------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for license information.
# --------------------------------------------------------------------------

from typing import Optional


class GroupMember:
    """Represents a member in a group.

    :param connection_id: A unique identifier of a connection.
    :type connection_id: str
    :param user_id: The user ID of the connection. A user can have multiple connections.
    :type user_id: str or None
    """

    def __init__(self, *, connection_id: str, user_id: Optional[str] = None) -> None:
        self._connection_id = connection_id
        self._user_id = user_id

    @property
    def connection_id(self) -> str:
        """Gets the connection ID.

        :return: The connection ID.
        :rtype: str
        """
        return self._connection_id

    @property
    def user_id(self) -> Optional[str]:
        """Gets the user ID.

        :return: The user ID.
        :rtype: str or None
        """
        return self._user_id

    def __repr__(self) -> str:
        return f"GroupMember(connection_id={self._connection_id!r}, user_id={self._user_id!r}, id={id(self)})"[:1024]
