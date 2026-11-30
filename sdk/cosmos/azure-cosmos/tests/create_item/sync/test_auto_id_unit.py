# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Offline tests for ``ensure_item_id``, the helper that fills in a missing item id.

When ``create_item`` runs with automatic id generation on and the body has
no usable ``id``, the SDK adds a random UUID4 before sending. These tests
check each case: id present, id missing, id empty or falsy, and generation
off. No request is sent.
"""
import re
import unittest
import uuid

from azure.cosmos._base import GenerateGuidId
from azure.cosmos._helpers._document import ensure_item_id

# Standard UUID4 string shape: 8-4-4-4-12 hex with the version nibble
# fixed to 4 and the variant nibble in [8,9,a,b].
_UUID4_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


class TestEnsureItemIdWhenIdAlreadyPresent(unittest.TestCase):
    """A truthy id from the caller is returned unchanged, and the body is not changed."""

    def test_existing_string_id_is_returned_rust(self):
        """A normal string id is returned as-is and the body is not mutated."""
        body = {"id": "order-42", "total": 99.5}
        returned = ensure_item_id(body)
        self.assertEqual(returned, "order-42")
        self.assertEqual(body, {"id": "order-42", "total": 99.5})

    def test_existing_id_is_returned_even_when_generate_is_false_rust(self):
        """``generate=False`` does not strip an id that the caller already supplied."""
        body = {"id": "order-42"}
        returned = ensure_item_id(body, generate=False)
        self.assertEqual(returned, "order-42")
        self.assertEqual(body, {"id": "order-42"})

    def test_existing_non_string_truthy_id_passed_through_unchanged_rust(self):
        """A truthy id that isn't a string (an ``int``) is returned unchanged.

        This helper doesn't check the id's type. ``create_item`` does that
        separately and raises ``TypeError`` before anything is sent.
        """
        body = {"id": 123}
        returned = ensure_item_id(body)
        self.assertEqual(returned, 123)
        self.assertEqual(body, {"id": 123})


class TestEnsureItemIdWhenIdMissing(unittest.TestCase):
    """A missing or falsy id is replaced with a new id, unless generation is off.

    A missing key, ``None``, ``""``, ``0`` and ``False`` all count as "no id".
    With ``generate=False`` the helper returns ``None`` and leaves the body
    unchanged.
    """

    def test_missing_id_is_generated_and_added_to_body_rust(self):
        """No ``id`` key at all: a UUID4 is generated, written into the body, and returned."""
        body = {"total": 99.5}
        returned = ensure_item_id(body)
        self.assertIsNotNone(returned)
        # Returned value is exactly what got written into the body.
        self.assertEqual(body["id"], returned)
        # Other fields are preserved untouched.
        self.assertEqual(body["total"], 99.5)
        # The generated id is a UUID4 string in canonical form.
        self.assertIsInstance(returned, str)
        self.assertRegex(returned, _UUID4_PATTERN)
        self.assertEqual(uuid.UUID(returned).version, 4)

    def test_empty_string_id_is_replaced_with_generated_id_rust(self):
        """``id=""`` is falsy, so it is replaced with a freshly generated UUID4."""
        body = {"id": "", "v": 1}
        returned = ensure_item_id(body)
        self.assertNotEqual(returned, "")
        self.assertEqual(body["id"], returned)
        self.assertRegex(returned, _UUID4_PATTERN)

    def test_none_id_is_replaced_with_generated_id_rust(self):
        """``id=None`` is falsy, so it is replaced with a freshly generated UUID4."""
        body = {"id": None, "v": 1}
        returned = ensure_item_id(body)
        self.assertIsNotNone(returned)
        self.assertEqual(body["id"], returned)
        self.assertRegex(returned, _UUID4_PATTERN)

    def test_zero_id_is_replaced_with_generated_id_rust(self):
        """``id=0`` is falsy in Python and is therefore replaced with a UUID4."""
        body = {"id": 0}
        returned = ensure_item_id(body)
        self.assertIsNotNone(returned)
        self.assertEqual(body["id"], returned)

    def test_false_id_is_replaced_with_generated_id_rust(self):
        """``id=False`` is falsy and is therefore replaced with a UUID4."""
        body = {"id": False}
        returned = ensure_item_id(body)
        self.assertIsNotNone(returned)
        self.assertEqual(body["id"], returned)

    def test_missing_id_with_generate_false_returns_none_and_no_mutation_rust(self):
        """``generate=False`` + missing id: returns ``None`` and adds no ``id`` key.

        This is the "I'll supply the id myself, don't generate one for me" path.
        """
        body = {"total": 99.5}
        returned = ensure_item_id(body, generate=False)
        self.assertIsNone(returned)
        self.assertEqual(body, {"total": 99.5})

    def test_falsy_id_with_generate_false_returns_none_and_no_mutation_rust(self):
        """``generate=False`` + falsy id: returns ``None`` and leaves the falsy id in place."""
        body = {"id": "", "v": 1}
        returned = ensure_item_id(body, generate=False)
        self.assertIsNone(returned)
        # The falsy id is left as-is: not overwritten, not removed.
        self.assertEqual(body, {"id": "", "v": 1})


class TestEnsureItemIdProperties(unittest.TestCase):
    """A generated id is a standard lowercase UUID4 string, and every call gives a new value."""

    def test_two_calls_generate_different_ids_rust(self):
        """Two empty bodies must end up with two different generated ids."""
        first = ensure_item_id({})
        second = ensure_item_id({})
        self.assertNotEqual(first, second)

    def test_generated_id_is_a_version_4_uuid_rust(self):
        """The generated id parses back as a UUID with version == 4."""
        minted = ensure_item_id({})
        self.assertEqual(uuid.UUID(minted).version, 4)


class TestParityWithLegacyGenerator(unittest.TestCase):
    """Cross-check ``ensure_item_id`` against the legacy id-generation branch.

    The legacy code (still in ``_base.GenerateGuidId`` + the inline
    check on the create_item path) does this::

        if not document.get("id") and not options.get("disableAutomaticIdGeneration"):
            document["id"] = base.GenerateGuidId()

    The new helper must be a drop-in replacement for that block: same
    falsy-trigger rule, same key (``"id"``), same shape of value
    (lowercase UUID4 string). This class re-implements the legacy
    branch inline and asserts both paths agree on a representative
    set of inputs.
    """

    @staticmethod
    def _legacy_mint_if_needed(document, generate):
        """Inline reproduction of the legacy id-generation branch, kept identical to the original."""
        if not document.get("id") and generate:
            document["id"] = GenerateGuidId()
            return document["id"]
        return document.get("id") if document.get("id") else None

    def test_helper_and_core_python_produce_same_shape_for_each_input_rust(self):
        """For preset / empty / None / missing ids, helper and legacy agree on shape."""
        inputs = [
            {"id": "preset"},
            {"id": "", "v": 1},
            {"id": None},
            {"v": 1},
        ]
        for body in inputs:
            with self.subTest(body=body):
                helper_body = dict(body)
                legacy_body = dict(body)
                helper_id = ensure_item_id(helper_body)
                legacy_id = self._legacy_mint_if_needed(legacy_body, generate=True)
                # Both paths agree on whether an id is now present.
                self.assertEqual(
                    "id" in helper_body and bool(helper_body["id"]),
                    "id" in legacy_body and bool(legacy_body["id"]),
                )
                # Both produce a non-None id (preset or generated).
                self.assertIsNotNone(helper_id)
                self.assertIsNotNone(legacy_id)
                # When the input had no truthy id, both ids must be UUID4.
                if not body.get("id"):
                    self.assertEqual(uuid.UUID(helper_id).version, 4)
                    self.assertEqual(uuid.UUID(legacy_id).version, 4)


if __name__ == "__main__":
    unittest.main()
