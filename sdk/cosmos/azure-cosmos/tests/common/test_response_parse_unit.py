# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for turning a service response into the value returned to the caller.

``process_backend_response`` reads a response and either returns a CosmosDict or
raises an error. These tests use hand-built responses and check that:

* a successful response with a JSON body becomes a CosmosDict with that content;
* a successful response with an empty body becomes an empty CosmosDict;
* response headers are saved on the client, and each copy (the result, the client's
  saved headers, and the response hook's headers) is independent, so changing one
  does not change the others;
* the response hook is called once after a success, and its errors reach the caller;
* an error status raises the matching error after the headers are saved, and the
  hook is not called;
* a hook that turns out to be async when it is called raises ``TypeError``.

Successful statuses are 2xx and 304 (not modified). A body that is not valid JSON
raises an error and the hook is not called.
"""
import json
import threading
import unittest
from typing import Any, cast

import pytest
from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._cosmos_responses import CosmosDict
from azure.cosmos._helpers._response_parse import (
    call_response_hook, complete_item_response, process_backend_response, process_delete_response,
)
from azure.cosmos._helpers._client_context import ClientLastResponseHeaders
from azure.cosmos.exceptions import (
    CosmosHttpResponseError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)


def _make_response(*, status_code=200, sub_status=0, headers=None, body=b"", diagnostics=None):
    """Tiny ``BackendResponse`` factory so the test bodies stay readable."""
    return BackendResponse(
        status_code=status_code,
        sub_status=sub_status,
        headers=CaseInsensitiveDict(headers or {}),
        body=body,
        diagnostics=diagnostics,
    )


@pytest.mark.parametrize("body", [b"", b'{"id":"order-42"}'])
def test_completion_uses_retained_response_after_later_publication_rust(body):
    """The hook sees the first response's headers and body, even if a later response
    has replaced the client's saved headers. The hook's return value is ignored and
    the original result is returned.
    """
    state = ClientLastResponseHeaders()
    result = process_backend_response(
        _make_response(status_code=201, body=body, headers={"x-ms-request-charge": "5"}),
        response_state=state,
    )
    process_backend_response(
        _make_response(headers={"x-ms-request-charge": "1"}), response_state=state,
    )
    charges = []

    def hook(headers, snapshot):
        charges.append(float(headers["x-ms-request-charge"]))
        assert snapshot == result
        assert float(snapshot.get_response_headers()["x-ms-request-charge"]) == 5
        return {"replacement": True}

    assert complete_item_response(result, hook, None) is result
    assert charges == [5]
    assert float(result.get_response_headers()["x-ms-request-charge"]) == 5
    assert float(state.last_response_headers["x-ms-request-charge"]) == 1


@pytest.mark.parametrize("hook_fails", [False, True])
@pytest.mark.parametrize("with_state", [False, True])
def test_delete_hook_receives_none_after_headers_are_published_rust(with_state, hook_fails):
    """A delete calls the hook with the headers and a body of None, after the client's
    headers are saved. Changes the hook makes to its headers do not reach the
    response or the saved headers, and an error from the hook reaches the caller.
    """
    state = ClientLastResponseHeaders() if with_state else None
    response = _make_response(
        status_code=204, headers={"etag": "original", "x-ms-request-charge": "1"}, diagnostics="delete-diagnostics"
    )
    calls = []
    failure = ValueError("customer hook failure")

    def hook(headers, body):
        calls.append(body)
        assert body is None
        assert headers["x-ms-request-charge"] == "1"
        assert headers["x-ms-cosmos-sdk-diagnostics"] == "delete-diagnostics"
        if state is not None:
            assert state.last_response_headers == headers
        headers["etag"] = "changed"
        if hook_fails:
            raise failure

    if hook_fails:
        with pytest.raises(ValueError) as caught:
            process_delete_response(response, response_state=state, response_hook=hook)
        assert caught.value is failure
    else:
        assert process_delete_response(response, response_state=state, response_hook=hook) is None
    assert calls == [None]
    assert response.headers["etag"] == "original"
    if state is not None:
        assert state.last_response_headers["etag"] == "original"


def test_delete_failure_publishes_headers_without_calling_hook_rust():
    """A failed delete raises the matching error and still saves the headers, but does
    not call the hook.
    """
    state = ClientLastResponseHeaders()
    response = _make_response(status_code=404, headers={"x-ms-request-charge": "1"}, diagnostics="delete-diagnostics")
    calls = []
    with pytest.raises(CosmosResourceNotFoundError) as caught:
        process_delete_response(response, response_state=state, response_hook=lambda *args: calls.append(args))
    assert not calls
    assert caught.value.status_code == 404
    assert state.last_response_headers["x-ms-cosmos-sdk-diagnostics"] == "delete-diagnostics"


def test_wire_string_headers_do_not_need_deepcopy_rust(monkeypatch):
    """Plain string header values are reused without a deep copy, and each saved copy
    stays independent.
    """
    from types import SimpleNamespace
    from azure.cosmos._helpers import _response_parse as parser

    def unexpected_deepcopy(value):
        raise AssertionError("string-valued headers must not be deep-copied")

    monkeypatch.setattr(parser, "deepcopy", unexpected_deepcopy)
    state = ClientLastResponseHeaders()
    response = _make_response(headers={"ETag": "original", "x-ms-request-charge": "1.5"}, body=b"{}")

    def hook(headers, body):
        headers["etag"] = "hook"

    result = process_backend_response(
        response, response_state=state, response_hook=hook
    )
    assert state.last_response_headers["etag"] == "original"
    assert result.get_response_headers()["etag"] == "original"
    assert response.headers["etag"] == "original"


def test_header_snapshot_does_not_build_an_intermediate_mapping_rust(monkeypatch):
    """Copying headers creates one new mapping and fills it directly, with no extra
    temporary mapping.
    """
    from azure.cosmos._helpers import _response_parse as parser

    received = []

    def build_snapshot(entries=None):
        assert entries is None
        received.append(entries)
        return CaseInsensitiveDict(entries)

    monkeypatch.setattr(parser, "CaseInsensitiveDict", build_snapshot)
    result = parser._copy_response_headers({"ETag": "original"})
    assert result["etag"] == "original"
    assert len(received) == 1


@pytest.mark.parametrize("mapping_type", [dict, CaseInsensitiveDict])
def test_header_snapshot_preserves_case_collisions_and_nested_isolation_rust(mapping_type):
    """When two header names differ only in case, the copy keeps the last value. Nested
    values are deep-copied, so changes on either side do not affect the other.
    """
    from azure.cosmos._helpers import _response_parse as parser

    incoming = mapping_type({"ETag": "first", "etag": "last", "Nested": {"values": [1]}})
    result = parser._copy_response_headers(incoming)
    assert list(result.items()) == [("etag", "last"), ("Nested", {"values": [1]})]
    incoming["Nested"]["values"].append(2)
    assert result["nested"] == {"values": [1]}
    result["NESTED"]["values"].append(3)
    assert incoming["Nested"] == {"values": [1, 2]}


def test_header_snapshot_copies_string_subclass_state_rust():
    """A value of a str subclass is copied too, because it can carry its own changeable
    data.
    """
    from azure.cosmos._helpers import _response_parse as parser

    class HeaderValue(str):
        pass

    value = HeaderValue("original")
    value.metadata = {"values": [1]}
    result = parser._copy_response_headers({"etag": value})
    assert result["ETAG"] == value
    assert result["etag"] is not value
    value.metadata["values"].append(2)
    assert result["etag"].metadata == {"values": [1]}


def test_header_snapshot_failure_does_not_publish_partial_headers_rust():
    """If a header value cannot be copied, the error is raised and the client's saved
    headers stay as they were.
    """
    class Uncopyable:
        def __deepcopy__(self, memo):
            raise ValueError("header cannot be copied")

    state = ClientLastResponseHeaders()
    previous = CaseInsensitiveDict({"etag": "previous"})
    state.last_response_headers = previous
    response = _make_response(headers={"etag": "new", "nested": Uncopyable()}, body=b"{}")
    with pytest.raises(ValueError, match="header cannot be copied"):
        process_backend_response(response, response_state=state)
    assert state.last_response_headers is previous
    assert response.headers["etag"] == "new"


# ---------------------------------------------------------------------------
# Success: 2xx with a JSON body
# ---------------------------------------------------------------------------


class TestSuccessWithBody(unittest.TestCase):
    """A 2xx response with a JSON body: the parsed result, its headers, the headers
    saved on the client, and the response hook.
    """

    def test_returns_cosmos_dict_with_parsed_body_rust(self):
        """A 2xx response with a JSON body returns a CosmosDict holding the parsed
        body.
        """
        body = b'{"id":"order-42","total":99.5}'
        result = process_backend_response(
            _make_response(status_code=201, body=body),
        )
        self.assertIsInstance(result, CosmosDict)
        self.assertEqual(dict(result), {"id": "order-42", "total": 99.5})

    def test_response_headers_attached_to_cosmos_dict_rust(self):
        """The response headers can be read with ``result.get_response_headers()``."""
        body = b'{"id":"x"}'
        result = process_backend_response(
            _make_response(
                status_code=201,
                body=body,
                headers={"etag": "\"00000\"", "x-ms-request-charge": "1.0"},
            ),
        )
        self.assertEqual(result.get_response_headers()["etag"], "\"00000\"")
        self.assertEqual(result.get_response_headers()["x-ms-request-charge"], "1.0")

    def test_last_response_headers_updated_on_client_state_rust(self):
        """The response headers are saved on
        ``response_state.last_response_headers``.
        """
        cc = ClientLastResponseHeaders()
        process_backend_response(
            _make_response(
                status_code=201,
                body=b'{"id":"x"}',
                headers={"x-ms-request-charge": "2.43"},
            ),
            response_state=cc,
        )
        self.assertEqual(cc.last_response_headers["x-ms-request-charge"], "2.43")

    def test_response_hook_invoked_once_on_success_rust(self):
        """On success, ``response_hook(headers, parsed)`` is called exactly once with
        the headers and parsed body.
        """
        captured = []

        def hook(headers, parsed):
            captured.append((dict(headers), parsed))

        process_backend_response(
            _make_response(
                status_code=201,
                body=b'{"id":"x","v":1}',
                headers={"etag": "\"00000\""},
            ),
            response_hook=hook,
        )
        self.assertEqual(len(captured), 1)
        captured_headers, captured_body = captured[0]
        self.assertEqual(captured_headers["etag"], "\"00000\"")
        self.assertEqual(captured_body, {"id": "x", "v": 1})

    def test_no_response_hook_supplied_does_not_raise_rust(self):
        """The response hook is optional; leaving it out does not raise."""
        process_backend_response(_make_response(status_code=201, body=b'{"id":"x"}'))

    def test_concurrent_publication_and_hook_mutation_do_not_change_result_headers_rust(self):
        """Another call saving new headers while the hook runs, and the hook changing
        its own headers, do not change the result's headers or the incoming headers.
        """
        state = ClientLastResponseHeaders()
        incoming = CaseInsensitiveDict({"etag": "first", "nested": {"value": "original"}})

        def hook(headers, body):
            other_call = threading.Thread(
                target=process_backend_response,
                args=(_make_response(headers={"etag": "second"}),),
                kwargs={"response_state": state},
            )
            other_call.start()
            other_call.join(2)
            self.assertFalse(other_call.is_alive())
            self.assertEqual(headers["etag"], "first")
            headers["nested"]["value"] = "hook mutation"
            headers["etag"] = "hook mutation"

        result = process_backend_response(
            BackendResponse(status_code=200, headers=incoming, body=b"{}"),
            response_state=state,
            response_hook=hook,
        )
        self.assertEqual(state.last_response_headers["etag"], "second")
        self.assertEqual(result.get_response_headers()["etag"], "first")
        self.assertEqual(result.get_response_headers()["nested"]["value"], "original")
        self.assertEqual(incoming["nested"]["value"], "original")

    def test_diagnostic_header_mutation_does_not_change_retained_result_rust(self):
        """Changing the client's saved headers afterwards does not change the result's
        headers.
        """
        state = ClientLastResponseHeaders()
        result = process_backend_response(
            _make_response(headers={"etag": "first", "nested": {"value": "original"}}),
            response_state=state,
        )
        state.last_response_headers["etag"] = "diagnostic mutation"
        state.last_response_headers["nested"]["value"] = "diagnostic mutation"
        self.assertEqual(result.get_response_headers()["etag"], "first")
        self.assertEqual(result.get_response_headers()["nested"]["value"], "original")

    def test_diagnostics_are_exposed_via_response_headers_rust(self):
        """Response diagnostics appear in the result's headers, the client's saved
        headers and the hook's headers.
        """
        cc = ClientLastResponseHeaders()
        captured = []
        diagnostics = (
            "activity=abc duration=8ms requests=2 charge=1RU status=200"
        )

        def hook(headers, parsed):
            captured.append((headers, parsed))

        result = process_backend_response(
            _make_response(
                status_code=201,
                body=b'{"id":"x"}',
                diagnostics=diagnostics,
            ),
            response_state=cc,
            response_hook=hook,
        )
        response_headers = result.get_response_headers()
        self.assertEqual(response_headers["x-ms-cosmos-sdk-diagnostics"], diagnostics)
        self.assertEqual(cc.last_response_headers["x-ms-cosmos-sdk-diagnostics"], diagnostics)
        self.assertEqual(captured[0][0]["x-ms-cosmos-sdk-diagnostics"], diagnostics)


# ---------------------------------------------------------------------------
# Success: empty body
# ---------------------------------------------------------------------------


class TestSuccessWithEmptyBody(unittest.TestCase):
    """A successful response with an empty body returns an empty CosmosDict instead of
    trying to parse it as JSON. The hook is still called, so callers can read the
    headers. A nonempty body that is not valid JSON raises.
    """

    def test_204_with_empty_body_returns_empty_cosmos_dict_rust(self):
        """A 204 with an empty body returns an empty CosmosDict; it does not raise and
        does not return None.
        """
        result = process_backend_response(_make_response(status_code=204, body=b""))
        self.assertIsInstance(result, CosmosDict)
        self.assertEqual(dict(result), {})

    def test_200_with_empty_body_also_returns_empty_dict_rust(self):
        """A 200 with an empty body is treated like a 204 and returns an empty
        CosmosDict.
        """
        result = process_backend_response(_make_response(status_code=200, body=b""))
        self.assertEqual(dict(result), {})

    def test_201_with_empty_body_preserves_response_headers_rust(self):
        """A create response with no body still exposes the request charge."""
        result = process_backend_response(_make_response(
            status_code=201, body=b"", headers={"x-ms-request-charge": "5.0"},
        ))
        self.assertIsInstance(result, CosmosDict)
        self.assertEqual(dict(result), {})
        self.assertEqual(float(result.get_response_headers()["x-ms-request-charge"]), 5.0)

    def test_response_hook_receives_empty_dict_for_no_body_path_rust(self):
        """On a 204 with no body, the hook is still called and receives an empty body.
        """
        captured = []
        process_backend_response(
            _make_response(status_code=204, body=b""),
            response_hook=lambda headers, parsed: captured.append(parsed),
        )
        self.assertEqual(captured, [{}])

    def test_2xx_with_malformed_body_raises_jsondecodeerror_rust(self):
        """A 2xx with a body that is not valid JSON raises ``JSONDecodeError`` and the
        hook is not called.
        """
        captured = []
        with self.assertRaises(json.JSONDecodeError):
            process_backend_response(
                _make_response(status_code=200, body=b"not-valid-json{"),
                response_hook=lambda headers, parsed: captured.append(parsed),
            )
        self.assertEqual(captured, [])


# ---------------------------------------------------------------------------
# Failure: error status codes
# ---------------------------------------------------------------------------


class TestFailurePath(unittest.TestCase):
    """An error status raises the matching error, saves the headers first, and does not
    call the hook.

    The full status-to-error mapping is tested in ``test_exceptions_unit.py``. These
    tests check only that the parser raises the right error, the error carries the
    response details, and the headers are saved before raising.
    """

    def test_409_raises_resource_exists_error_rust(self):
        """A 409 raises ``CosmosResourceExistsError``."""
        with self.assertRaises(CosmosResourceExistsError):
            process_backend_response(
                _make_response(
                    status_code=409,
                    body=b'{"code":"Conflict","message":"already exists"}',
                ),
            )

    def test_404_raises_resource_not_found_rust(self):
        """A 404 raises ``CosmosResourceNotFoundError``."""
        with self.assertRaises(CosmosResourceNotFoundError):
            process_backend_response(_make_response(status_code=404))

    def test_500_raises_base_cosmos_http_response_error_rust(self):
        """A 500 raises ``CosmosHttpResponseError``."""
        with self.assertRaises(CosmosHttpResponseError):
            process_backend_response(_make_response(status_code=500))

    def test_exception_carries_status_and_response_adapter_rust(self):
        """The raised error's ``response`` carries the status code and headers."""
        try:
            process_backend_response(
                _make_response(
                    status_code=409,
                    headers={"x-ms-x": "1"},
                    body=b'{"message":"dup"}',
                ),
            )
        except CosmosResourceExistsError as exc:
            response = cast(Any, exc.response)
            self.assertEqual(exc.response.status_code, 409)
            self.assertEqual(response.headers["x-ms-x"], "1")
        else:
            self.fail("expected CosmosResourceExistsError")

    def test_failure_headers_and_typed_sub_status_survive_to_exception_rust(self):
        """The error keeps the response headers and the sub-status code."""
        try:
            process_backend_response(
                _make_response(
                    status_code=429,
                    sub_status=3200,
                    headers={
                        "x-ms-activity-id": "act-429",
                        "x-ms-retry-after-ms": "150",
                    },
                    body=b'{"message":"retry later"}',
                ),
            )
        except CosmosHttpResponseError as exc:
            response = cast(Any, exc.response)
            self.assertEqual(exc.status_code, 429)
            self.assertEqual(exc.sub_status, 3200)
            self.assertEqual(response.headers["x-ms-activity-id"], "act-429")
            self.assertEqual(response.headers["x-ms-retry-after-ms"], "150")
        else:
            self.fail("expected CosmosHttpResponseError")

    def test_response_hook_not_invoked_on_failure_rust(self):
        """The response hook is not called when the response is an error."""
        captured = []

        def hook(*_):
            captured.append(True)

        with self.assertRaises(CosmosResourceExistsError):
            process_backend_response(
                _make_response(status_code=409, body=b'{"message":"dup"}'),
                response_hook=hook,
            )
        self.assertEqual(captured, [])

    def test_last_response_headers_updated_even_on_failure_rust(self):
        """The headers are saved on the client before the error is raised, so
        ``except`` blocks can read them.
        """
        cc = ClientLastResponseHeaders()
        with self.assertRaises(CosmosResourceExistsError):
            process_backend_response(
                _make_response(status_code=409, headers={"x-ms-x": "1"}, body=b""),
                response_state=cc,
            )
        self.assertIsNotNone(cc.last_response_headers)
        self.assertEqual(cc.last_response_headers["x-ms-x"], "1")

    def test_last_response_headers_keep_failed_call_metadata_rust(self):
        """Headers such as the activity id and retry-after time are saved before the
        error is raised.
        """
        cc = ClientLastResponseHeaders()
        with self.assertRaises(CosmosHttpResponseError):
            process_backend_response(
                _make_response(
                    status_code=429,
                    headers={
                        "x-ms-activity-id": "act-429",
                        "x-ms-retry-after-ms": "200",
                    },
                    body=b'{"message":"retry later"}',
                ),
                response_state=cc,
            )
        self.assertEqual(cc.last_response_headers["x-ms-activity-id"], "act-429")
        self.assertEqual(cc.last_response_headers["x-ms-retry-after-ms"], "200")

    def test_diagnostics_are_available_on_failure_headers_rust(self):
        """On failure, diagnostics appear in both the error's headers and the client's
        saved headers.
        """
        cc = ClientLastResponseHeaders()
        try:
            process_backend_response(
                _make_response(
                    status_code=409,
                    body=b'{"message":"dup"}',
                    diagnostics="activity=abc duration=8ms requests=1 charge=1RU status=409",
                ),
                response_state=cc,
            )
        except CosmosResourceExistsError as exc:
            response = cast(Any, exc.response)
            self.assertEqual(
                response.headers["x-ms-cosmos-sdk-diagnostics"],
                "activity=abc duration=8ms requests=1 charge=1RU status=409",
            )
        else:
            self.fail("expected CosmosResourceExistsError")
        self.assertEqual(
            cc.last_response_headers["x-ms-cosmos-sdk-diagnostics"],
            "activity=abc duration=8ms requests=1 charge=1RU status=409",
        )


# ---------------------------------------------------------------------------
# Header normalization
# ---------------------------------------------------------------------------


class TestHeaderNormalization(unittest.TestCase):
    """Response headers are always returned in the same form: names can be looked up in
    any case, missing headers give an empty mapping, and a numeric request charge is
    turned into a string.
    """

    def test_mixed_case_header_name_can_be_read_in_any_case_rust(self):
        """A header sent with a mixed-case name can be read with a lower-case name."""
        response = BackendResponse(
            status_code=201,
            headers=CaseInsensitiveDict({"X-MS-Request-Charge": "1.0"}),
            body=b"{}",
        )
        result = process_backend_response(response)
        self.assertEqual(result.get_response_headers()["x-ms-request-charge"], "1.0")

    def test_none_headers_input_does_not_crash_rust(self):
        """A response with no headers gives an empty header mapping."""
        response = BackendResponse(status_code=201, headers=None, body=b"{}")
        result = process_backend_response(response)
        self.assertEqual(dict(result.get_response_headers()), {})

    def test_numeric_request_charge_is_stringified_rust(self):
        """A numeric request charge is turned into a string."""
        response = BackendResponse(
            status_code=201,
            headers=CaseInsensitiveDict({"x-ms-request-charge": 1.43}),
            body=b"{}",
        )
        result = process_backend_response(response)
        self.assertEqual(result.get_response_headers()["x-ms-request-charge"], "1.43")

    def test_string_request_charge_is_left_alone_rust(self):
        """A request charge that is already a string is kept exactly as received."""
        response = BackendResponse(
            status_code=201,
            headers=CaseInsensitiveDict({"x-ms-request-charge": "2.50"}),
            body=b"{}",
        )
        result = process_backend_response(response)
        # Kept exactly as received, including the trailing zero.
        self.assertEqual(result.get_response_headers()["x-ms-request-charge"], "2.50")

    def test_case_insensitive_input_is_not_shared_with_client_diagnostics_rust(self):
        """The client's saved headers are a separate copy, so changing them does not
        change the incoming headers.
        """
        incoming = CaseInsensitiveDict({"x-ms-request-charge": "1.0"})
        cc = ClientLastResponseHeaders()
        process_backend_response(
            BackendResponse(status_code=201, headers=incoming, body=b"{}"),
            response_state=cc,
        )
        self.assertIsNot(cc.last_response_headers, incoming)
        cc.last_response_headers["x-ms-request-charge"] = "99"
        self.assertEqual(incoming["x-ms-request-charge"], "1.0")

    def test_numeric_charge_fix_does_not_leak_into_a_plain_mapping_caller_rust(self):
        """When headers arrive as a plain dict, turning the request charge into a
        string does not change the caller's dict.
        """
        incoming = {"x-ms-request-charge": 1.43}
        result = process_backend_response(
            # The field expects a CaseInsensitiveDict; a plain dict is passed
            # on purpose, so the type checker warning is silenced.
            BackendResponse(status_code=201, headers=incoming, body=b"{}"),  # type: ignore[arg-type]
        )
        # The result has the charge as a string ...
        self.assertEqual(result.get_response_headers()["x-ms-request-charge"], "1.43")
        # ... and the caller's dict is unchanged.
        self.assertEqual(incoming["x-ms-request-charge"], 1.43)


def test_hook_that_returns_async_work_raises_rust():
    """A hook that looks synchronous but returns a coroutine or an async generator
    raises ``TypeError``, because that work would never run. A hook that returns
    any other value is fine.
    """
    calls = []

    async def coroutine_hook(headers, body):
        calls.append(body)

    async def generator_hook(headers, body):
        calls.append(body)
        yield

    for hook in (coroutine_hook, generator_hook):
        with pytest.raises(TypeError, match="returned a coroutine"):
            call_response_hook(lambda headers, body, hook=hook: hook(headers, body), {}, "body")
    call_response_hook(lambda headers, body: calls.append(body) or "ignored", {}, "body")
    assert calls == ["body"]


if __name__ == "__main__":
    unittest.main()
