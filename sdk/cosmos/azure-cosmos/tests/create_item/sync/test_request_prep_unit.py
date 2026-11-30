# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for preparing a ``create_item`` request. No request is sent.

``prepare_create_item_request`` (a test helper in ``tests/common``) runs the SDK's
real preparation and returns the finished request. Preparation:

* checks keyword arguments and rejects unknown ones and trigger settings;
* adds the container's resource id, so the service can tell if the container was
  deleted and recreated with the same name;
* adds a random id when the body has none and generation is on;
* stores the partition key value (the tests use a helper to write it as JSON array
  text, such as ``["customerA"]``, so it is easy to compare);
* converts the body to compact JSON bytes.

These tests check that the fields of the result agree with each other; for
example, a generated id is the same in the request, the body bytes and the
returned value.
"""
from common.typed_requests import partition_key_header_text
from common.typed_requests import wire_headers, settings_options, settings_from_options
import json
import re
import unittest
import uuid

from azure.cosmos._backend.contracts import PreparedRequest
from common.request_preparation import (
    prepare_create_item_request,
)
from common.typed_requests import flatten_options_to_headers
from azure.cosmos.partition_key import _Empty, _Undefined

_UUID4_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


class TestHappyPathComposition(unittest.TestCase):
    """The common case: a simple body, a scalar partition key, and only
    keyword arguments the prep recognises.

    These three tests show that the prep returns a fully-formed
    ``PreparedRequest``, that it rejects unknown keywords without changing
    the caller's dictionary, and that the
    body bytes parse cleanly back into the dict the body now carries.
    """

    def test_returns_prepared_request_and_id_rust(self):
        """A normal call returns a ``PreparedRequest`` with every field filled in."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/orders",
            body={"id": "order-42", "pk": "customerA", "total": 99.5},
            partition_key_value="customerA",
            container_rid="rid-orders-1",
            kwargs={"priority": "High"},
        )
        item_id = prepared.item_id

        # The returned object is the backend-facing PreparedRequest.
        self.assertIsInstance(prepared, PreparedRequest)
        # The container link passes straight through.
        self.assertEqual(prepared.container_link, "dbs/db/colls/orders")
        # The id comes from the body (nothing was generated; the body had one).
        self.assertEqual(item_id, "order-42")
        # The id is also set on item_id, so it's passed to azure.cosmos._rust
        # separately from the body.
        self.assertEqual(prepared.item_id, "order-42")
        # The body bytes are the compact JSON form.
        self.assertEqual(
            prepared.body_bytes,
            b'{"id":"order-42","pk":"customerA","total":99.5}',
        )
        # The partition-key header holds the single string value.
        self.assertEqual(partition_key_header_text(prepared), '["customerA"]')
        # priority= becomes the x-ms-cosmos-priority-level header.
        self.assertEqual(wire_headers(prepared)["x-ms-cosmos-priority-level"], "High")
        # The container's resource id becomes the x-ms-cosmos-intended-collection-rid header.
        self.assertEqual(wire_headers(prepared)["x-ms-cosmos-intended-collection-rid"], "rid-orders-1")

    def test_unknown_kwargs_rejected_without_mutating_input_rust(self):
        """Unknown settings fail without modifying the caller's options."""
        kwargs = {
            "priority": "High",
            "extra_unknown": "left-alone",
        }
        with self.assertRaisesRegex(TypeError, "create_item.*extra_unknown"):
            prepare_create_item_request(
                container_link="dbs/db/colls/c",
                body={"id": "x"},
                partition_key_value="pk",
                container_rid="rid",
                kwargs=kwargs,
            )
        self.assertEqual(kwargs, {"priority": "High", "extra_unknown": "left-alone"})

    def test_body_bytes_are_json_round_trippable_rust(self):
        """The serialised body bytes parse back into the dict the body now
        carries (after the id is generated)."""
        body = {"v": 1}  # No id, so one is generated.
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body=body,
            partition_key_value="pk",
            container_rid="rid",
        )
        item_id = prepared.item_id
        round_tripped = json.loads(prepared.body_bytes)
        self.assertEqual(round_tripped, {**body, "id": item_id})
        self.assertNotIn("id", body)
        self.assertEqual(round_tripped["id"], item_id)


class TestAutoIdGeneration(unittest.TestCase):
    """A missing id is added when generation is on; with generation off, ``ValueError`` is raised.

    ``disableAutomaticIdGeneration`` is never sent.
    """

    def test_missing_id_is_generated_without_changing_input_body_rust(self):
        """Generate an id in the prepared request and its encoded body.

        The caller's original dictionary remains without an id.
        """
        body = {"total": 99.5}
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body=body,
            partition_key_value="pk",
            container_rid="rid",
        )
        item_id = prepared.item_id
        self.assertRegex(item_id, _UUID4_PATTERN)
        self.assertNotIn("id", body)
        self.assertEqual(json.loads(prepared.body_bytes)["id"], item_id)
        self.assertIn(f'"id":"{item_id}"', prepared.body_bytes.decode())
        # The generated id is also set on item_id.
        self.assertEqual(prepared.item_id, item_id)

    def test_disabled_id_generation_rejects_missing_id_rust(self):
        """With generation off, a body without an id raises ``ValueError`` and is not changed."""
        body = {"total": 99.5}
        with self.assertRaisesRegex(ValueError, "non-empty 'id'"):
            prepare_create_item_request(
                container_link="dbs/db/colls/c", body=body, partition_key_value="pk",
                container_rid="rid", enable_automatic_id_generation=False,
            )
        self.assertEqual(body, {"total": 99.5})

    def test_disabled_generation_flag_is_not_sent_rust(self):
        """With ``enable_automatic_id_generation=False``, ``disableAutomaticIdGeneration``
        is not sent as a header or a setting."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
            enable_automatic_id_generation=False,
        )
        self.assertNotIn("disableAutomaticIdGeneration", wire_headers(prepared))
        self.assertNotIn("disableAutomaticIdGeneration", settings_options(prepared))

    def test_enabled_generation_flag_is_not_sent_rust(self):
        """With ``enable_automatic_id_generation=True``, ``disableAutomaticIdGeneration``
        is not sent as a header or a setting."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
            enable_automatic_id_generation=True,
        )
        self.assertNotIn("disableAutomaticIdGeneration", wire_headers(prepared))
        self.assertNotIn("disableAutomaticIdGeneration", settings_options(prepared))


class TestPartitionKeyShapes(unittest.TestCase):
    """How preparation writes the partition key: a single value, a hierarchical list,
    ``_Undefined`` and ``_Empty``."""

    def test_scalar_pk_renders_as_one_element_array_rust(self):
        """A scalar integer partition key becomes ``"[42]"`` in the partition-key header."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value=42,
            container_rid="rid",
        )
        self.assertEqual(partition_key_header_text(prepared), "[42]")

    def test_hierarchical_pk_renders_in_order_rust(self):
        """A hierarchical partition-key list becomes a JSON array in the order given."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value=["t1", "r1"],
            container_rid="rid",
        )
        self.assertEqual(partition_key_header_text(prepared), '["t1","r1"]')

    def test_undefined_pk_renders_reserved_shape_rust(self):
        """An ``_Undefined`` partition key becomes the reserved ``"[{}]"`` shape."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value=_Undefined(),
            container_rid="rid",
        )
        self.assertEqual(partition_key_header_text(prepared), "[{}]")

    def test_empty_pk_renders_reserved_shape_rust(self):
        """An ``_Empty`` partition key becomes ``"[]"``. ``_Empty`` is the value for
        containers created without a partition key."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value=_Empty(),
            container_rid="rid",
        )
        self.assertEqual(partition_key_header_text(prepared), "[]")


class TestContainerRidOptional(unittest.TestCase):
    """The container's resource id header, including when no resource id is given.

    With ``container_rid=None``, preparation leaves the header out instead of
    making up a value.
    """

    def test_unresolved_container_resource_id_omits_internal_option_header_rust(self):
        """With no resource id, the ``x-ms-cosmos-intended-collection-rid`` header is not sent."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid=None,
        )
        self.assertNotIn("x-ms-cosmos-intended-collection-rid", wire_headers(prepared))

    def test_supplied_rid_lands_in_headers_under_constant_key_rust(self):
        """A given resource id is sent as the ``x-ms-cosmos-intended-collection-rid`` header."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid-abc",
        )
        self.assertEqual(wire_headers(prepared)["x-ms-cosmos-intended-collection-rid"], "rid-abc")


class TestIndexingDirective(unittest.TestCase):
    """``indexing_directive`` is sent as the ``x-ms-indexing-directive`` header only when
    it is given and not zero."""

    def test_indexing_directive_lands_when_supplied_rust(self):
        """``indexing_directive=1`` is sent as ``x-ms-indexing-directive: 1``."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
            indexing_directive=1,
        )
        self.assertEqual(wire_headers(prepared)["x-ms-indexing-directive"], '1')

    def test_indexing_directive_omitted_when_not_supplied_rust(self):
        """Left at the default (``None``), no ``x-ms-indexing-directive`` header is sent."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
        )
        self.assertNotIn("x-ms-indexing-directive", wire_headers(prepared))

    def test_indexing_directive_default_zero_omitted_rust(self):
        """``indexing_directive=0`` (``IndexingDirective.Default``) sends no header.

        "Default" means "use the container's indexing policy", which is the same
        as sending no directive at all.
        """
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
            indexing_directive=0,
        )
        self.assertNotIn("x-ms-indexing-directive", wire_headers(prepared))


class TestThroughputBucketGate(unittest.TestCase):
    """``throughput_bucket`` is sent as the ``x-ms-cosmos-throughput-bucket`` header,
    except when it is zero."""

    def test_throughput_bucket_zero_omitted_rust(self):
        """``throughput_bucket=0`` sends no ``x-ms-cosmos-throughput-bucket`` header."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
            kwargs={"throughput_bucket": 0},
        )
        self.assertNotIn("x-ms-cosmos-throughput-bucket", wire_headers(prepared))

    def test_throughput_bucket_nonzero_emitted_rust(self):
        """``throughput_bucket=3`` is sent as ``x-ms-cosmos-throughput-bucket: 3``."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
            kwargs={"throughput_bucket": 3},
        )
        self.assertEqual(wire_headers(prepared)["x-ms-cosmos-throughput-bucket"], '3')


class TestPreparedRequestImmutability(unittest.TestCase):
    """The returned ``PreparedRequest`` is a frozen dataclass; the caller cannot change it."""

    def test_assigning_to_field_raises_rust(self):
        """Assigning to any field on the returned ``PreparedRequest`` raises (it is frozen)."""
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body={"id": "x"},
            partition_key_value="pk",
            container_rid="rid",
        )
        with self.assertRaises(Exception):  # FrozenInstanceError
            prepared.container_link = "dbs/db/colls/other"  # type: ignore[misc]


class TestGeneratedIdConsistency(unittest.TestCase):
    """The prepared request and encoded body agree on the generated id."""

    def test_generated_id_matches_request_body_without_changing_input_rust(self):
        """Check the generated id's format and equality across request fields.

        The encoded body contains the id; the caller's dictionary does not.
        """
        body = {"pk": "customerA", "total": 99.5}
        prepared = prepare_create_item_request(
            container_link="dbs/db/colls/c",
            body=body,
            partition_key_value="customerA",
            container_rid="rid",
        )
        item_id = prepared.item_id
        self.assertIsInstance(item_id, str)
        self.assertNotIn("id", body)
        self.assertEqual(json.loads(prepared.body_bytes)["id"], item_id)
        decoded = json.loads(prepared.body_bytes)
        self.assertEqual(decoded["id"], item_id)
        self.assertEqual(uuid.UUID(item_id).version, 4)


class TestTriggerIncludeRejection(unittest.TestCase):
    """``create_item`` refuses trigger settings instead of sending them."""

    def test_trigger_inputs_are_rejected_instead_of_serialized_rust(self):
        """``pre_trigger_include`` and ``post_trigger_include`` raise ``TypeError`` for every value,
        including ``None`` and an empty list."""
        for key in ("pre_trigger_include", "post_trigger_include"):
            for value in ("validateOrder", ["t1", "t2"], ("a", "b"), ["only"], None, []):
                with self.subTest(key=key, value=value):
                    with self.assertRaisesRegex(TypeError, key):
                        prepare_create_item_request(
                            container_link="dbs/db/colls/c",
                            body={"id": "x"},
                            partition_key_value="pk",
                            container_rid="rid",
                            kwargs={key: value},
                        )


class TestFlattenOptionsToHeaders(unittest.TestCase):
    """Tests of how the SDK turns options into request headers, using the
    ``flatten_options_to_headers`` test helper."""

    def test_trigger_list_is_rejected_rust(self):
        """Trigger options raise ``TypeError`` instead of becoming headers."""
        with self.assertRaisesRegex(TypeError, "triggers are excluded"):
            flatten_options_to_headers(
                {"preTriggerInclude": ["t1", "t2"], "postTriggerInclude": ["p1"]}
            )

    def test_initial_headers_are_real_headers_rust(self):
        """Customer headers are actual top-level HTTP headers, never nested options."""
        headers = flatten_options_to_headers(
            {"initialHeaders": {"x-ms-foo": "bar", "x-ms-baz": "qux"}}
        )
        self.assertEqual(headers, {"x-ms-foo": "bar", "x-ms-baz": "qux"})
        self.assertNotIn("initialHeaders", headers)

    def test_access_condition_becomes_if_match_rust(self):
        """``accessCondition`` IfMatch becomes an ``If-Match`` header; the raw key is dropped."""
        headers = flatten_options_to_headers(
            {"accessCondition": {"type": "IfMatch", "condition": '"abc"'}}
        )
        self.assertEqual(headers["if-match"], '"abc"')
        self.assertNotIn("accessCondition", headers)

    def test_access_condition_becomes_if_none_match_rust(self):
        """``accessCondition`` IfNoneMatch becomes an ``If-None-Match`` header."""
        headers = flatten_options_to_headers(
            {"accessCondition": {"type": "IfNoneMatch", "condition": '"abc"'}}
        )
        self.assertEqual(headers["if-none-match"], '"abc"')

    def test_cache_staleness_truthy_emits_wire_header_rust(self):
        """A truthy ``maxIntegratedCacheStaleness`` becomes ``x-ms-dedicatedgateway-max-age``."""
        headers = flatten_options_to_headers({"maxIntegratedCacheStaleness": 5000})
        self.assertEqual(headers["x-ms-dedicatedgateway-max-age"], "5000")

    def test_cache_staleness_zero_is_noop_rust(self):
        """``maxIntegratedCacheStaleness=0`` sends no ``x-ms-dedicatedgateway-max-age`` header."""
        headers = flatten_options_to_headers({"maxIntegratedCacheStaleness": 0})
        self.assertNotIn("x-ms-dedicatedgateway-max-age", headers)

    def test_indexing_directive_zero_omitted_rust(self):
        """``indexingDirective=0`` (Default) is dropped, so no header is sent."""
        self.assertNotIn("x-ms-indexing-directive", flatten_options_to_headers({"indexingDirective": 0}))

    def test_indexing_directive_nonzero_emitted_rust(self):
        """A non-zero ``indexingDirective`` (Exclude=1 / Include=2) is emitted."""
        self.assertEqual(flatten_options_to_headers({"indexingDirective": 1})["x-ms-indexing-directive"], "1")
        self.assertEqual(flatten_options_to_headers({"indexingDirective": 2})["x-ms-indexing-directive"], "2")

    def test_throughput_bucket_zero_omitted_rust(self):
        """``throughputBucket=0`` is dropped, so no header is sent."""
        self.assertNotIn("x-ms-cosmos-throughput-bucket", flatten_options_to_headers({"throughputBucket": 0}))

    def test_throughput_bucket_nonzero_emitted_rust(self):
        """A real ``throughputBucket`` value is emitted unchanged."""
        self.assertEqual(flatten_options_to_headers({"throughputBucket": 3})["x-ms-cosmos-throughput-bucket"], "3")

    def test_priority_level_becomes_header_rust(self):
        """``priorityLevel`` is sent as the ``x-ms-cosmos-priority-level`` header."""
        headers = flatten_options_to_headers({"priorityLevel": "High"})
        self.assertEqual(headers["x-ms-cosmos-priority-level"], "High")


if __name__ == "__main__":
    unittest.main()
