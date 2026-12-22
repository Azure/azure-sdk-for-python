# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from contextlib import contextmanager

import pytest

from azure.cosmos import exceptions, http_constants


INVALID_IDS = [
    ("ID_with/slash", "/"),
    ("ID_with\\backslash", "\\"),
    ("ID_with_question?_mark", "?"),
    ("ID_with_#pound", "#"),
    ("ID_with_tab\t", "\t"),
    ("ID\r_with_return_carriage", "\r"),
    ("ID_with_newline\n", "\n"),
    ("ID_with_newline\n2", "\n"),
    ("ID_with_trailing_spaces   ", " "),
]


@contextmanager
def invalid_id(kind, resource_id, character):
    with pytest.raises(ValueError) as caught:
        yield
    if kind == "item":
        expected = "Id ends with a space or newline." if resource_id.endswith((" ", "\n")) else "Id contains illegal chars."
    else:
        reason = "ends with a space" if character == " " else f"contains {character!r}"
        expected = f"The {kind} ID is not valid because it {reason}."
    assert str(caught.value) == expected


@contextmanager
def oversized_id(limit):
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        yield
    assert caught.value.status_code == http_constants.StatusCodes.BAD_REQUEST
    assert f"Ensure to provide a unique non-empty string less than '{limit}' characters." in caught.value.message
