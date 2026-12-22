# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

from base64 import b64encode
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs

import pytest

from azure.storage.blob import generate_blob_sas, generate_container_sas


@pytest.mark.parametrize(
    "expiry, expected",
    [
        (datetime(2026, 10, 13, 12, 34, 56), "2026-10-13T12:34:56Z"),
        (datetime(2026, 10, 13, 12, 34, 56, tzinfo=timezone.utc), "2026-10-13T12:34:56Z"),
        (
            datetime(2026, 10, 13, 12, 34, 56, tzinfo=timezone(timedelta(hours=5, minutes=30))),
            "2026-10-13T07:04:56Z",
        ),
        (
            datetime(2026, 10, 13, 12, 34, 56, tzinfo=timezone(timedelta(hours=-7))),
            "2026-10-13T19:34:56Z",
        ),
        (datetime(2026, 1, 1, 1, tzinfo=timezone(timedelta(hours=2))), "2025-12-31T23:00:00Z"),
        (datetime(2026, 12, 31, 23, tzinfo=timezone(timedelta(hours=-2))), "2027-01-01T01:00:00Z"),
        (datetime(2026, 10, 13, 12, 34, 56, 123456, tzinfo=timezone.utc), "2026-10-13T12:34:56Z"),
        (date(2026, 10, 13), "2026-10-13T00:00:00Z"),
    ],
)
def test_generate_blob_sas_expiry(expiry, expected):
    sas = generate_blob_sas(
        account_name="account",
        container_name="container",
        blob_name="blob",
        account_key=b64encode(b"fake-account-key").decode("ascii"),
        permission="r",
        expiry=expiry,
    )
    assert parse_qs(sas)["se"] == [expected]


@pytest.mark.parametrize(
    "generator, args",
    [
        (generate_blob_sas, ("account", "container", "blob")),
        (generate_container_sas, ("account", "container")),
    ],
)
@pytest.mark.parametrize(
    "bindings",
    [
        {"request_headers": {"h": "v"}},
        {"request_query_params": {"q": ""}},
    ],
)
def test_sas_request_bindings_require_user_delegation_key(generator, args, bindings):
    with pytest.raises(ValueError):
        generator(*args, account_key="a2V5", permission="r", expiry=datetime.utcnow() + timedelta(hours=1), **bindings)


def test_sas_empty_request_bindings_with_account_key():
    token = generate_blob_sas(
        "account",
        "container",
        "blob",
        account_key="a2V5",
        permission="r",
        expiry=datetime.utcnow() + timedelta(hours=1),
        request_headers={},
        request_query_params=None,
    )
    assert "sig=" in token
