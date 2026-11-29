# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for normalize_response_headers, which copies response headers into a case-
insensitive mapping.

The function does not add, rename or remove headers. In particular, it does not add
extra LSN header names such as x-ms-llsn.
"""
from __future__ import annotations

from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend._binding_conversions import normalize_response_headers


# --- Empty / None inputs -------------------------------------------------

def test_returns_none_for_none_input_rust():
    """No headers gives None."""
    assert normalize_response_headers(None) is None


def test_returns_none_for_empty_mapping_rust():
    """An empty header mapping also gives None, the same as no headers."""
    assert normalize_response_headers({}) is None


# --- Passthrough for unrelated headers ----------------------------------

def test_unrelated_headers_flow_through_unchanged_rust():
    """Ordinary headers keep their names and values, and nothing is added."""
    headers = {
        "etag": '"abc"',
        "x-ms-request-charge": "5.71",
        "x-ms-session-token": "1:8#42=-1",
    }
    result = normalize_response_headers(headers)
    assert isinstance(result, CaseInsensitiveDict)
    assert result["etag"] == '"abc"'
    assert result["x-ms-request-charge"] == "5.71"
    assert result["x-ms-session-token"] == "1:8#42=-1"
    assert len(result) == 3


def test_result_is_case_insensitive_rust():
    """Headers can be read with any letter case."""
    headers = {"ETag": '"abc"'}
    result = normalize_response_headers(headers)
    # Whatever case the caller wrote, lookups in any case must hit.
    assert result["etag"] == '"abc"'
    assert result["ETAG"] == '"abc"'


# --- LSN headers: names pass through and no extra names are added -------

def test_lsn_family_passes_through_without_inventing_aliases_rust():
    """LSN headers keep their names and values, and no extra LSN names such as x-ms-
    llsn or x-ms-item-llsn are added.
    """
    headers = {
        "x-ms-cosmos-llsn": "42",
        "x-ms-cosmos-item-llsn": "41",
        "x-ms-cosmos-quorum-acked-llsn": "39",
        "x-ms-item-lsn": "42",
        "lsn": "42",
    }
    result = normalize_response_headers(headers)
    # Names are kept exactly.
    assert result["x-ms-cosmos-llsn"] == "42"
    assert result["x-ms-cosmos-item-llsn"] == "41"
    assert result["x-ms-cosmos-quorum-acked-llsn"] == "39"
    assert result["x-ms-item-lsn"] == "42"
    assert result["lsn"] == "42"
    # No extra LSN names are added.
    assert "x-ms-llsn" not in result
    assert "x-ms-item-llsn" not in result
    assert "x-ms-quorum-acked-llsn" not in result
    # Same key count as the input -- nothing added.
    assert len(result) == 5

