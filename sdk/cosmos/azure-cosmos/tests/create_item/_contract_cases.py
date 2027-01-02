# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Invalid ids and text cases used by the create tests."""

import json
import uuid

import pytest

# The strings keep their original text: "back/slash" contains a forward slash
# and "forward_slashes" contains a backslash. Each id names the character the
# string really contains.
INVALID_IDS = [
    pytest.param("ID_with_back/slash", id="slash"),
    pytest.param("ID_\\with_forward_slashes", id="backslash"),
    pytest.param("ID_with_question?_mark", id="question"),
    pytest.param("ID_with_#pound", id="pound"),
    pytest.param("ID_with_tab\t", id="tab"),
    pytest.param("ID\r_with_return_carriage", id="carriage-return"),
    pytest.param("ID_with_newline\n", id="trailing-newline"),
    pytest.param("ID_with_newline\n2", id="embedded-newline"),
    pytest.param("ID_with_more_than_255" + "_add" * 255, id="too-long-1041-chars"),
    pytest.param("ID_with_more_than_255" + "_added" * 255, id="too-long-1551-chars"),
    pytest.param("ID_with_trailing_spaces   ", id="trailing-spaces"),
]

EMOJI_CASES = [
    pytest.param(False, "celebration \U0001f389\U0001f38a \u2014 caf\u00e9 \u65e5\u672c \U0001f30d", id="point-read"),
    pytest.param(True, "query \U0001f389 \u2014 caf\u00e9 \u65e5\u672c", id="query"),
]
COMPACT_CONTENT = "create caf\u00e9 \u65e5\u672c \U0001f389"
AAD_CONTENT = "\u65e5\u672c\U0001f389"
MEBIBYTE = 1024 * 1024


def assert_create_body(create_call, body, *, compact):
    """Check the request body the SDK prepared for the create call.

    There must be one call, the bytes must parse to ``body``, and they must equal
    compact ``json.dumps`` output. With ``compact=True`` non-ASCII characters are
    written as they are; otherwise they are written as ``\\uXXXX`` escapes.
    """
    create_call.assert_called_once()
    prepared = create_call.call_args.args[1]
    assert isinstance(prepared.body_bytes, bytes)
    assert json.loads(prepared.body_bytes) == body
    expected = json.dumps(body, separators=(",", ":"), ensure_ascii=not compact).encode("utf-8")
    assert prepared.body_bytes == expected


def large_cjk_body():
    return {"id": "large-cjk-" + uuid.uuid4().hex, "pk": "pk", "content": "\u65e5" * 400000}


def assert_stored_sequence(stored, original, created, explicit):
    assert len(stored) == 3, "The suppressed create must also persist exactly one item"
    ids = {item["id"] for item in stored}
    assert len(ids) == 3
    assert created["id"] in ids and explicit["id"] in ids
    assert created["id"] != explicit["id"]
    for item in stored:
        for key, value in original.items():
            assert item[key] == value
