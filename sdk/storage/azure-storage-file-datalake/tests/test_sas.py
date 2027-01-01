# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

from base64 import b64encode
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs

import pytest

from azure.storage.filedatalake import (
    ResourceTypes,
    UserDelegationKey,
    generate_account_sas,
    generate_file_sas,
)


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
def test_generate_file_sas_expiry(expiry, expected):
    sas = generate_file_sas(
        account_name="account",
        file_system_name="filesystem",
        directory_name="directory",
        file_name="file",
        credential=b64encode(b"fake-account-key").decode("ascii"),
        permission="r",
        expiry=expiry,
    )
    assert parse_qs(sas)["se"] == [expected]


@pytest.mark.parametrize("field", ["account_name", "permission", "start", "ip", "encryption_scope"])
def test_generate_account_sas_rejects_newline(field):
    kwargs = {
        "account_name": "account",
        "account_key": "a2V5",
        "resource_types": ResourceTypes(object=True),
        "permission": "r",
        "expiry": "2026-10-13T12:34:56Z",
        field: "a\nb",
    }
    with pytest.raises(ValueError, match="newline"):
        generate_account_sas(**kwargs)


@pytest.mark.parametrize(
    "override",
    [
        {"account_name": "a\nb"},
        {"file_system_name": "a\nb"},
        {"directory_name": "a\nb"},
        {"file_name": "a\nb"},
        {"permission": "a\nb"},
        {"policy_id": "a\nb"},
        {"ip": "a\nb"},
        {"cache_control": "a\nb"},
    ],
)
def test_generate_file_sas_rejects_newline(override):
    kwargs = {
        "account_name": "account",
        "file_system_name": "filesystem",
        "directory_name": "directory",
        "file_name": "file",
        "credential": "a2V5",
        "permission": "r",
        "expiry": "2026-10-13T12:34:56Z",
        **override,
    }
    with pytest.raises(ValueError, match="newline"):
        generate_file_sas(**kwargs)


@pytest.mark.parametrize(
    "signed_oid, override",
    [
        ("a\nb", {}),
        ("oid", {"user_delegation_oid": "a\nb"}),
        ("oid", {"request_headers": {"a\nb": "value"}}),
        ("oid", {"request_headers": {"name": "a\nb"}}),
        ("oid", {"request_query_params": {"a\nb": "value"}}),
        ("oid", {"request_query_params": {"name": "a\nb"}}),
    ],
)
def test_generate_file_sas_user_delegation_rejects_newline(signed_oid, override):
    key = UserDelegationKey()
    key.signed_oid = signed_oid
    key.signed_tid = "tid"
    key.signed_start = "2026-10-13T11:34:56Z"
    key.signed_expiry = "2026-10-13T12:34:56Z"
    key.signed_service = "b"
    key.signed_version = "2026-12-06"
    key.value = "a2V5"

    kwargs = {
        "account_name": "account",
        "file_system_name": "filesystem",
        "directory_name": "directory",
        "file_name": "file",
        "credential": key,
        "permission": "r",
        "expiry": "2026-10-13T12:34:56Z",
        **override,
    }
    with pytest.raises(ValueError, match="newline"):
        generate_file_sas(**kwargs)
