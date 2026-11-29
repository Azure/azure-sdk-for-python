# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Offline tests for the helpers that put a known container resource ID (RID) on a
request.

The tests check which value is used when several are given, and that the caller's
options are not changed. They do not check what the service does with the ID.
"""
from copy import deepcopy
import inspect
import pytest

from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._helpers._request_settings import stamp_container_rid
from azure.cosmos._helpers._request_item import build_read_item_request

RID_HEADER = "x-ms-cosmos-intended-collection-rid"


@pytest.mark.parametrize("existing", [None, "", "customer-rid"])
def test_existing_container_rid_option_is_kept_even_when_empty_rust(existing):
    """A container RID that is already in the options is never replaced, even when it
    is empty.

    Three existing values are covered: a real RID, an empty string and ``None``. All
    three are kept, because the helper checks whether the key is present, not
    whether its value is empty. Other options are not changed.
    """
    options = {Constants.ContainerRID: existing, "other": "untouched"}
    assert stamp_container_rid(options, "resolved-rid") is None
    assert options == {Constants.ContainerRID: existing, "other": "untouched"}


def test_container_rid_helper_takes_the_id_and_does_not_overwrite_rust():
    """The helper takes only two arguments: the options and a RID that is already
    known. It does not look the RID up itself.

    Calling it a second time with a different RID changes nothing, because the first
    value is already set.
    """
    assert tuple(inspect.signature(stamp_container_rid).parameters) == ("options", "container_rid")
    options = {"other": "untouched"}
    stamp_container_rid(options, "resolved-rid")
    stamp_container_rid(options, "later-rid")
    assert options == {"other": "untouched", Constants.ContainerRID: "resolved-rid"}


@pytest.mark.parametrize("resolved", [None, "", "resolved-rid"])
@pytest.mark.parametrize("options,expected", [
    ({"containerRID": "option"}, "option"),
    ({"initialHeaders": {RID_HEADER: "customer"}}, "customer"),
    ({"containerRID": "option", "initialHeaders": {RID_HEADER: "customer"}}, "customer"),
    ({"initialHeaders": {RID_HEADER: "customer"}, "containerRID": "option"}, "option"),
    ({RID_HEADER: "wire", "containerRID": "option"}, "option"),
])
def test_resolved_container_rid_wins_and_options_are_not_changed_rust(resolved, options, expected):
    """A known container RID passed to the request builder is always used, and the
    caller's options are not changed.

    Whenever a known RID is passed, it is used instead of any RID in the options or
    headers, even when it is an empty string. Only when no RID is passed (``None``)
    does the builder use the value from the options.

    In that case, when both the ``containerRID`` option and the header are set, the
    one added last is used. When the header name is used as a plain option key next
    to ``containerRID``, the ``containerRID`` value is used.

    In every case, ``containerRID`` never appears as a request header, and the
    caller's options, including nested headers, come back unchanged.
    """
    before = deepcopy(options)
    request = build_read_item_request(
        container_link="dbs/d/colls/c", item_id="item", partition_key_value="p",
        container_rid=resolved, request_options=options,
    )
    actual = request.settings.resource.container_rid
    if actual is None:
        actual = request.headers[RID_HEADER]
    else:
        assert RID_HEADER not in request.headers
    assert actual == (expected if resolved is None else resolved)
    assert "containerRID" not in request.headers
    assert options == before
