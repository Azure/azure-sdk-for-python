# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for how an error reply from the service becomes a Python exception.

No network or emulator is needed. The tests check:

* Which exception class each status code gives: 409 is
  ``CosmosResourceExistsError``, 404 is ``CosmosResourceNotFoundError``, 412 is
  ``CosmosAccessConditionFailedError``, and every other failure is
  ``CosmosHttpResponseError``.
* That the exception carries the reply's status code, sub-status code, headers, body
  and message.
* That ``http_error_message`` is the whole error body, as in earlier SDK versions,
  and that reading it never raises.
* That ``is_success_status`` treats exactly the 2xx range as success.
* That ``e.response`` offers ``status_code``, ``headers``, ``text()`` and
  ``body()``, and never raises on unusual body bytes.

The 409 mapping matters most: callers can catch ``CosmosResourceExistsError`` to
detect that an item with the same id already exists.
"""
import json
import unittest

from azure.core.utils import CaseInsensitiveDict

from azure.cosmos._backend.contracts import BackendResponse
from azure.cosmos._helpers._exceptions import (
    _ResponseAdapter,
    error_message_from_body,
    is_success_status,
    map_backend_response_to_exception,
)
from azure.cosmos.exceptions import (
    CosmosAccessConditionFailedError,
    CosmosHttpResponseError,
    CosmosResourceExistsError,
    CosmosResourceNotFoundError,
)


def _make_response(*, status_code, sub_status=0, headers=None, body=b""):
    """Tiny ``BackendResponse`` factory so the test bodies stay readable."""
    return BackendResponse(
        status_code=status_code,
        sub_status=sub_status,
        headers=CaseInsensitiveDict(headers or {}),
        body=body,
    )


class TestStatusToExceptionMapping(unittest.TestCase):
    """Cover the status-code → typed-exception table.

    These four mappings are the contract customer code relies on.
    The first three are the "named" failures with dedicated subclass
    handlers; the rest of the 4xx/5xx range falls back to the base
    ``CosmosHttpResponseError`` plus the ``sub_status`` field for
    finer-grained discrimination.
    """

    def test_409_maps_to_resource_exists_rust(self):
        """409 → ``CosmosResourceExistsError`` (the duplicate-id contract customers ``except`` on)."""
        exc = map_backend_response_to_exception(_make_response(status_code=409))
        self.assertIsInstance(exc, CosmosResourceExistsError)

    def test_404_maps_to_resource_not_found_rust(self):
        """404 → ``CosmosResourceNotFoundError``."""
        exc = map_backend_response_to_exception(_make_response(status_code=404))
        self.assertIsInstance(exc, CosmosResourceNotFoundError)

    def test_412_maps_to_access_condition_failed_rust(self):
        """412 → ``CosmosAccessConditionFailedError`` (etag / If-Match precondition)."""
        exc = map_backend_response_to_exception(_make_response(status_code=412))
        self.assertIsInstance(exc, CosmosAccessConditionFailedError)

    def test_429_falls_back_to_base_class_rust(self):
        """429 has no dedicated subclass today; it must be the base ``CosmosHttpResponseError``.

        If someone later adds a ``CosmosThrottlingError`` subclass,
        this test will fail and force a deliberate review of whether
        existing customer ``except`` handlers still catch it.
        """
        exc = map_backend_response_to_exception(_make_response(status_code=429))
        self.assertIsInstance(exc, CosmosHttpResponseError)
        # Also check it was not mapped to one of the more specific classes.
        self.assertNotIsInstance(exc, CosmosResourceExistsError)
        self.assertNotIsInstance(exc, CosmosResourceNotFoundError)

    def test_500_falls_back_to_base_class_rust(self):
        """500 (and any other unmapped status) → base ``CosmosHttpResponseError``."""
        exc = map_backend_response_to_exception(_make_response(status_code=500))
        self.assertIsInstance(exc, CosmosHttpResponseError)


class TestUnsupportedAggregateFormatting(unittest.TestCase):
    """Only one known aggregate-query error gets clearer wording.

    The service may reject an aggregate query with status 400, sub-status 1004, and
    a message telling the caller to upgrade the SDK. The SDK replaces that line with
    its own message saying this SDK does not support the query. Every other error
    keeps the service's wording.
    """

    def test_unrelated_service_errors_keep_their_wording_rust(self):
        """Errors that do not match all the conditions keep the service's message and
        body.

        The cases are a ``Distinct`` rejection, a 400 without sub-status 1004, and a
        500 with sub-status 1004.
        """
        cases = ((400, 1004, "Distinct"), (400, 0, "Aggregate"), (500, 1004, "Aggregate"))
        for status, sub_status, feature in cases:
            with self.subTest(status=status, sub_status=sub_status, feature=feature):
                message = (
                    "Query contains 1 or more unsupported features. "
                    "Upgrade your SDK to a version that does support the requested features:\r\n"
                    f"Query contained {feature}, which the calling client does not support."
                )
                body = json.dumps({"code": "BadRequest", "message": message}).encode()
                error = map_backend_response_to_exception(
                    _make_response(status_code=status, sub_status=sub_status, body=body)
                )
                self.assertEqual(error.error.message, message)
                self.assertEqual(error.response.body(), body)

    def test_header_substatus_and_additional_feature_details_are_preserved_rust(self):
        """The aggregate rejection gets the SDK's explanation instead of the upgrade
        advice.

        The sub-status here comes from the ``x-ms-substatus`` header. Other lines in
        the message, such as the ``GroupBy`` line, are kept, and the reply body is
        not changed.
        """
        message = (
            "Query contains 1 or more unsupported features. "
            "Upgrade your SDK to a version that does support the requested features:\r\n"
            "Query contained Aggregate, which the calling client does not support.\r\n"
            "Query contained GroupBy, which the calling client does not support."
        )
        body = json.dumps({"error": {"code": "BadRequest", "message": message}}).encode()
        error = map_backend_response_to_exception(
            _make_response(status_code=400, headers={"x-ms-substatus": "1004"}, body=body)
        )
        self.assertIn(
            "This aggregate query is not supported by this SDK for the requested query scope.", str(error)
        )
        self.assertNotIn("Upgrade your SDK", str(error))
        self.assertIn("Query contained GroupBy", str(error))
        self.assertEqual(error.sub_status, 1004)
        self.assertEqual(error.response.body(), body)


class TestExceptionMetadataIsCopiedAcross(unittest.TestCase):
    """The exception carries the reply's status, sub-status, headers, body and message.

    Caller code reads these from the exception (``e.status_code``, ``e.sub_status``,
    ``e.response.headers``, ``e.response.text()`` and ``str(e)``), and earlier SDK
    versions always filled them in.
    """

    def test_status_code_is_propagated_rust(self):
        """``BackendResponse.status_code`` → ``exc.status_code``."""
        exc = map_backend_response_to_exception(_make_response(status_code=409))
        self.assertEqual(exc.status_code, 409)

    def test_sub_status_from_typed_field_is_propagated_rust(self):
        """The reply's sub-status is used even when the headers do not include it.

        The reply can carry the sub-status as its own field rather than in the
        ``x-ms-substatus`` header, so the exception must read that field.
        """
        exc = map_backend_response_to_exception(
            _make_response(status_code=429, sub_status=3200)
        )
        self.assertEqual(exc.sub_status, 3200)

    def test_response_adapter_exposes_status_code_and_headers_rust(self):
        """``e.response.status_code`` and ``e.response.headers`` mirror the underlying response."""
        exc = map_backend_response_to_exception(
            _make_response(status_code=409, headers={"x-ms-x": "1"})
        )
        self.assertEqual(exc.response.status_code, 409)
        self.assertEqual(exc.response.headers["x-ms-x"], "1")

    def test_response_adapter_text_decodes_body_as_utf8_rust(self):
        """``e.response.text()`` returns the body decoded as UTF-8 (the documented surface)."""
        exc = map_backend_response_to_exception(
            _make_response(status_code=400, body=b'{"message":"bad"}')
        )
        self.assertEqual(exc.response.text(), '{"message":"bad"}')

    def test_response_adapter_body_returns_raw_bytes_rust(self):
        """``e.response.body()`` returns the raw bytes, undecoded."""
        exc = map_backend_response_to_exception(
            _make_response(status_code=400, body=b"raw")
        )
        self.assertEqual(exc.response.body(), b"raw")

    def test_message_is_used_in_exception_text_rust(self):
        """A ``message=`` argument shows up in ``str(exc)`` (used by logs and tracebacks)."""
        exc = map_backend_response_to_exception(
            _make_response(status_code=409),
            message="duplicate id detected",
        )
        # CosmosHttpResponseError formats as "Status code: NNN\n<message>".
        self.assertIn("duplicate id detected", str(exc))


class TestRequestEntityTooLargeFormatting(unittest.TestCase):
    """A 413 error keeps its ``RequestEntityTooLarge`` code, and the raw reply is not
    changed.

    Some 413 replies have only a list of messages under ``Errors`` and no error
    code. The SDK then fills in the code and joins the messages, but leaves the
    reply body as it was.
    """

    def test_errors_list_body_keeps_413_code_and_response_rust(self):
        """A 413 with only an ``Errors`` list gets the ``RequestEntityTooLarge`` code.

        The message starts with ``(RequestEntityTooLarge)``. The status, sub-status,
        headers, body and ``http_error_message`` all match the reply, and the reply
        body itself is not changed.
        """
        body = b'{"Errors":["Request size is too large"]}'
        response = _make_response(
            status_code=413,
            sub_status=1001,
            body=body,
            headers={"x-ms-activity-id": "activity", "x-ms-request-charge": "2.5"},
        )
        message = error_message_from_body(body, 413)
        exc = map_backend_response_to_exception(response, message=message)
        self.assertEqual(exc.status_code, 413)
        self.assertEqual(exc.sub_status, 1001)
        self.assertTrue(exc.message.startswith("(RequestEntityTooLarge)"))
        self.assertTrue(str(exc).startswith("(RequestEntityTooLarge)"))
        self.assertEqual(exc.error.code, "RequestEntityTooLarge")
        self.assertEqual(exc.error.message, "Request size is too large")
        self.assertEqual(exc.http_error_message, message)
        self.assertEqual(exc.response.body(), body)
        self.assertEqual(exc.response.text(), body.decode("utf-8"))
        self.assertEqual(exc.headers, response.headers)
        self.assertEqual(response.body, body)

    def test_all_errors_and_unicode_are_kept_rust(self):
        """Every message in the ``Errors`` list is kept, one per line, including non-
        ASCII text.
        """
        messages = ["Request size is too large", "Payload: caf\u00e9"]
        body = json.dumps({"Errors": messages}).encode("utf-8")
        exc = map_backend_response_to_exception(
            _make_response(status_code=413, body=body)
        )
        self.assertEqual(exc.error.message, "\n".join(messages))
        self.assertEqual(exc.response.body(), body)

    def test_explicit_service_codes_and_messages_are_preserved_rust(self):
        """A code and message sent by the service are kept rather than replaced.

        This holds whether they are at the top level of the body or inside an
        ``error`` object.
        """
        bodies = [
            {
                "code": "SpecificLimit",
                "message": "Specific server explanation",
                "Errors": ["detail"],
            },
            {
                "error": {
                    "code": "SpecificLimit",
                    "message": "Specific server explanation",
                },
                "Errors": ["detail"],
            },
        ]
        for payload in bodies:
            with self.subTest(payload=payload):
                body = json.dumps(payload).encode("utf-8")
                exc = map_backend_response_to_exception(
                    _make_response(status_code=413, body=body)
                )
                self.assertEqual(exc.error.code, "SpecificLimit")
                self.assertEqual(exc.error.message, "Specific server explanation")
                self.assertTrue(exc.message.startswith("(SpecificLimit)"))
                self.assertEqual(exc.response.body(), body)

    def test_errors_list_body_keeps_explicit_message_rust(self):
        """When the body has both an ``Errors`` list and a ``message``, the ``message``
        is used.
        """
        body = b'{"Errors":["detail"],"message":"Server summary"}'
        exc = map_backend_response_to_exception(
            _make_response(status_code=413, body=body)
        )
        self.assertEqual(exc.error.code, "RequestEntityTooLarge")
        self.assertEqual(exc.error.message, "Server summary")

    def test_other_statuses_do_not_acquire_413_code_rust(self):
        """The same ``Errors`` body on any status other than 413 does not get the
        ``RequestEntityTooLarge`` code.
        """
        body = b'{"Errors":["Request size is too large"]}'
        for status in (400, 404, 409, 429, 500):
            with self.subTest(status=status):
                exc = map_backend_response_to_exception(
                    _make_response(status_code=status, body=body),
                    message=error_message_from_body(body, status),
                )
                self.assertEqual(exc.status_code, status)
                self.assertIsNone(exc.error)
                self.assertFalse(exc.message.startswith("(RequestEntityTooLarge)"))

    def test_unrecognized_bodies_keep_existing_error_format_rust(self):
        """A 413 whose body is not a usable ``Errors`` list is formatted exactly as
        before.

        The cases include an empty body, text that is not JSON, invalid UTF-8, an
        empty list, a non-list, a list of numbers, and a body with only a message.
        """
        for body in (
            b"",
            b"not json",
            b"\xff",
            b"[]",
            b"null",
            b'{"Errors":[]}',
            b'{"Errors":"not an array"}',
            b'{"Errors":[123]}',
            b'{"message":"Unstructured message"}',
        ):
            with self.subTest(body=body):
                response = _make_response(status_code=413, body=body)
                message = error_message_from_body(body, 413)
                original = CosmosHttpResponseError(
                    status_code=413,
                    message=message,
                    response=_ResponseAdapter(response),
                )
                actual = map_backend_response_to_exception(response, message=message)
                self.assertEqual(actual.message, original.message)
                self.assertEqual(actual.http_error_message, original.http_error_message)
                self.assertEqual(actual.response.body(), body)


class TestErrorMessageFromBody(unittest.TestCase):
    """``http_error_message`` is the whole decoded error body, as in earlier SDK
    versions.

    Caller code may call ``json.loads(e.http_error_message)``. Building the message
    must never raise, because that would hide the real error.
    """

    def test_json_body_with_message_field_keeps_whole_body_rust(self):
        """The whole JSON body is returned, not just its ``message`` field, so it can
        still be parsed as JSON.
        """
        body = b'{"code":"BadRequest","message":"Message: {\\"Errors\\":[\\"bad\\"]}"}'
        message = error_message_from_body(body, 400)
        self.assertEqual(message, body.decode("utf-8"))
        self.assertEqual(json.loads(message)["code"], "BadRequest")

    def test_exception_http_error_message_is_whole_body_rust(self):
        """The exception's ``http_error_message`` is the whole error body."""
        body = b'{"code":"NotFound","message":"Resource Not Found"}'
        exc = map_backend_response_to_exception(
            _make_response(status_code=404, body=body),
            message=error_message_from_body(body, 404),
        )
        self.assertEqual(exc.http_error_message, body.decode("utf-8"))

    def test_empty_body_returns_empty_string_rust(self):
        """An empty body gives an empty string."""
        self.assertEqual(error_message_from_body(b"", 400), "")

    def test_invalid_utf8_body_uses_replacement_characters_rust(self):
        """A body that is not valid UTF-8 is decoded with replacement characters
        instead of raising.
        """
        result = error_message_from_body(b"\xff\xfe invalid utf8", 400)
        self.assertEqual(result, b"\xff\xfe invalid utf8".decode("utf-8", errors="replace"))


class TestIsSuccessStatus(unittest.TestCase):
    """Cover the success-status range used by the helper.

    The whole 2xx range counts as success; everything else is a
    failure. 3xx in particular is *not* treated as success today —
    Cosmos operations don't use it as a normal-path response.
    """

    def test_200_is_success_rust(self):
        """200 OK → success."""
        self.assertTrue(is_success_status(200))

    def test_204_is_success_rust(self):
        """204 No Content → success."""
        self.assertTrue(is_success_status(204))

    def test_299_is_success_rust(self):
        """The whole 2xx range is success, including the upper edge."""
        self.assertTrue(is_success_status(299))

    def test_300_is_not_success_rust(self):
        """3xx is not treated as success."""
        self.assertFalse(is_success_status(300))

    def test_404_is_not_success_rust(self):
        """404 Not Found → failure."""
        self.assertFalse(is_success_status(404))

    def test_500_is_not_success_rust(self):
        """500 Internal Server Error → failure."""
        self.assertFalse(is_success_status(500))


class TestResponseAdapterDirectly(unittest.TestCase):
    """``e.response`` gives caller code the reply's details and never raises.

    Caller code reads ``status_code``, ``headers``, ``text()`` and ``body()`` from
    ``e.response``. These must work even with missing headers, a body that is not
    valid UTF-8, or an unknown encoding name. ``text()`` always returns a string, so
    it cannot hide the real Cosmos DB error inside the caller's error handler.
    """

    def test_adapter_status_code_matches_inner_response_rust(self):
        """``adapter.status_code`` mirrors the inner ``BackendResponse.status_code``."""
        adapter = _ResponseAdapter(_make_response(status_code=200))
        self.assertEqual(adapter.status_code, 200)

    def test_adapter_headers_default_to_empty_dict_when_none_rust(self):
        """A response with no headers still exposes a usable headers mapping (no ``AttributeError``)."""
        empty = BackendResponse(status_code=409)
        adapter = _ResponseAdapter(empty)
        self.assertEqual(dict(adapter.headers), {})

    def test_adapter_text_falls_back_on_invalid_utf8_bytes_rust(self):
        """``text()`` on invalid UTF-8 bytes returns a string (replacement chars), never raises.

        If this method raised inside a customer's
        ``except CosmosHttpResponseError`` handler, the original
        Cosmos error would be masked by a confusing
        ``UnicodeDecodeError`` and the handler would crash.
        """
        bad_bytes = b"\xff\xfe\xfd not valid utf-8"
        adapter = _ResponseAdapter(BackendResponse(status_code=500, body=bad_bytes))
        text = adapter.text()
        self.assertIsInstance(text, str)
        # The decodable substring round-trips so the body isn't lost entirely.
        self.assertIn("not valid utf-8", text)

    def test_adapter_text_falls_back_on_invalid_encoding_name_rust(self):
        """An unknown ``encoding=`` name still returns a string instead of raising."""
        adapter = _ResponseAdapter(BackendResponse(status_code=500, body=b"hello"))
        text = adapter.text(encoding="not-a-real-encoding")
        self.assertIsInstance(text, str)

    def test_adapter_text_returns_empty_string_when_body_is_empty_rust(self):
        """Empty body → empty string from ``text()``."""
        adapter = _ResponseAdapter(BackendResponse(status_code=204))
        self.assertEqual(adapter.text(), "")


if __name__ == "__main__":
    unittest.main()
