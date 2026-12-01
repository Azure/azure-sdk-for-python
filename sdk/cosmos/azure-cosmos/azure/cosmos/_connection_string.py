# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Connection-string parsing shared by the sync and async clients."""


def parse_connection_string(conn_str: str) -> dict[str, str]:
    """Split a connection string into its settings.

    Return all values as written, including any ``=`` in a value. If a name
    appears more than once, its last value wins. The endpoint and key must be
    present and nonblank; they are not checked against the service.

    :param str conn_str: Settings in "name=value" form, separated by semicolons.
    :return: Setting names mapped to their values.
    :rtype: dict[str, str]
    :raises TypeError: conn_str is not a string.
    :raises ValueError: A setting has no "=", or AccountEndpoint or AccountKey is missing or blank.
    """
    if not isinstance(conn_str, str):
        raise TypeError("Connection string must be a string.")

    settings: dict[str, str] = {}
    for setting in conn_str.rstrip(";").split(";"):
        name, separator, value = setting.partition("=")
        if not separator:
            raise ValueError(
                "Connection string settings must use 'name=value' format, separated by semicolons."
            )
        # The last value wins, as earlier SDK versions did.
        settings[name] = value

    for name in ("AccountEndpoint", "AccountKey"):
        if name not in settings:
            raise ValueError(f"Connection string missing setting '{name}'.")
    for name in ("AccountEndpoint", "AccountKey"):
        if not settings[name].strip():
            raise ValueError(f"Connection string setting '{name}' must not be empty.")
    return settings
