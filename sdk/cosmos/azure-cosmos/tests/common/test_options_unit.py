# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Unit tests for how SDK keyword arguments become request options.

SDK methods accept keyword arguments such as `priority=`, `no_response=` and
`session_token=`. Before a request is sent, these are turned into an options
dictionary that uses the names the service expects, such as `"priorityLevel"`,
`"responsePayloadOnWriteDisabled"` and `"sessionToken"`.

Two pieces do this work:

* `COMMON_OPTIONS` maps each keyword name to its option name.
* `compose_options_from_kwargs(kwargs)` takes the known keywords out of `kwargs` and
  returns a new options dictionary.

If either piece changes by mistake, an option could be silently dropped or sent with
the wrong name. These tests check:

* The mapping has exactly the expected entries. The trigger options are left out of
  this check because the current request path rejects them.
* `compose_options_from_kwargs` maps keywords correctly, removes known keywords from
  the input, leaves unknown keywords alone, and lets a keyword override the same
  entry in a `request_options` dictionary.
* The mapping step gives the same result as the one in the older
  `_base.build_options` function.
"""

import unittest

from azure.cosmos import _base
from azure.cosmos._constants import _Constants as Constants
from azure.cosmos._helpers._request_settings import COMMON_OPTIONS, compose_options_from_kwargs, get_common_options


class TestCommonOptionsTableContent(unittest.TestCase):
    """Tests for the keyword-to-option mapping table.

    A typo in a keyword name would drop the option from the request. A typo in an
    option name would make the service ignore it. Listing the expected entries here
    means any change to the table must also change this test.
    """

    EXPECTED_ENTRIES = {
        "utf8_decoding_mode": "utf8DecodingMode",
        "initial_headers": "initialHeaders",
        "access_condition": "accessCondition",
        "session_token": "sessionToken",
        "offer_enable_ru_per_minute_throughput": "offerEnableRUPerMinuteThroughput",
        "disable_ru_per_minute_usage": "disableRUPerMinuteUsage",
        "continuation": "continuation",
        "content_type": "contentType",
        "is_query_plan_request": "isQueryPlanRequest",
        "supported_query_features": "supportedQueryFeatures",
        "query_version": "queryVersion",
        "priority": "priorityLevel",
        "no_response": "responsePayloadOnWriteDisabled",
        "retry_write": Constants.Kwargs.RETRY_WRITE,
        "max_item_count": "maxItemCount",
        "throughput_bucket": "throughputBucket",
        "excluded_locations": Constants.Kwargs.EXCLUDED_LOCATIONS,
        "availability_strategy": Constants.Kwargs.AVAILABILITY_STRATEGY,
        # This option becomes the ``x-ms-dedicatedgateway-max-age`` header. The header is
        # only sent when the value is truthy, so ``0`` sends no header.
        "max_integrated_cache_staleness_in_ms": "maxIntegratedCacheStaleness",
    }

    def test_table_has_exactly_the_documented_supported_entries_rust(self):
        """The table has exactly the expected entries, apart from the two trigger
        options.
        """
        supported = {
            key: value
            for key, value in COMMON_OPTIONS.items()
            if key not in ("pre_trigger_include", "post_trigger_include")
        }
        self.assertEqual(supported, self.EXPECTED_ENTRIES)

    def test_compatibility_alias_in_base_module_is_the_same_object_rust(self):
        """`_base._COMMON_OPTIONS` is the same dictionary object, not a separate copy."""
        self.assertIs(_base._COMMON_OPTIONS, COMMON_OPTIONS)

    def test_get_common_options_returns_the_canonical_mapping_rust(self):
        """`get_common_options()` returns the mapping itself, not a copy."""
        self.assertIs(get_common_options(), COMMON_OPTIONS)


class TestComposeOptionsFromKwargs(unittest.TestCase):
    """Tests for `compose_options_from_kwargs`.

    They cover empty input, a single keyword, removing known keywords from the input
    so they are not passed on twice, leaving unknown keywords alone, several
    keywords at once, a starting `request_options` dictionary, and returning a new
    dictionary each time.
    """

    def test_empty_kwargs_returns_empty_options_rust(self):
        """Empty input gives empty options, and the input is not changed."""
        kwargs = {}
        self.assertEqual(compose_options_from_kwargs(kwargs), {})
        self.assertEqual(kwargs, {})

    def test_known_kwarg_is_translated_to_internal_key_rust(self):
        """A known keyword appears in the result under its option name."""
        kwargs = {"priority": "High"}
        options = compose_options_from_kwargs(kwargs)
        self.assertEqual(options, {"priorityLevel": "High"})

    def test_known_kwarg_is_popped_out_of_kwargs_rust(self):
        """A known keyword is removed from the input.

        The remaining keywords are passed on to azure-core. If the known keyword
        stayed in the input, it would be sent twice: once as an option and once as
        an azure-core keyword.
        """
        kwargs = {"priority": "High", "extra": 1}
        compose_options_from_kwargs(kwargs)
        self.assertNotIn("priority", kwargs)
        # Unknown keywords are left alone.
        self.assertEqual(kwargs, {"extra": 1})

    def test_unknown_kwarg_is_left_in_kwargs_and_not_in_options_rust(self):
        """An unknown keyword stays in the input and does not appear in the options."""
        kwargs = {"some_brand_new_kwarg": "x"}
        options = compose_options_from_kwargs(kwargs)
        self.assertEqual(options, {})
        self.assertEqual(kwargs, {"some_brand_new_kwarg": "x"})

    def test_multiple_known_kwargs_all_translated_rust(self):
        """With several known keywords, as in a typical `create_item` call, all are
        mapped and removed from the input.
        """
        kwargs = {
            "priority": "High",
            "throughput_bucket": 2,
            "no_response": True,
            "session_token": "1:8#42=-1",
        }
        options = compose_options_from_kwargs(kwargs)
        self.assertEqual(
            options,
            {
                "priorityLevel": "High",
                "throughputBucket": 2,
                "responsePayloadOnWriteDisabled": True,
                "sessionToken": "1:8#42=-1",
            },
        )
        self.assertEqual(kwargs, {})

    def test_request_options_seed_is_consumed_and_overridden_rust(self):
        """A `request_options` dictionary is used as the starting point, and a matching
        keyword overrides its entry.

        This lets a caller combine their own options dictionary with keyword
        arguments in the same call.
        """
        kwargs = {
            "request_options": {"priorityLevel": "Low", "extra_seed": 1},
            "priority": "High",
        }
        options = compose_options_from_kwargs(kwargs)
        self.assertEqual(
            options,
            {"priorityLevel": "High", "extra_seed": 1},
        )
        # The request_options key itself is consumed too.
        self.assertNotIn("request_options", kwargs)

    def test_request_options_seed_with_no_kwarg_overrides_rust(self):
        """Without any matching keyword, the `request_options` dictionary is returned
        unchanged.
        """
        kwargs = {"request_options": {"customKey": "customValue"}}
        options = compose_options_from_kwargs(kwargs)
        self.assertEqual(options, {"customKey": "customValue"})

    def test_returns_a_fresh_dict_each_call_rust(self):
        """Each call returns a new dictionary, so calls do not share state."""
        first = compose_options_from_kwargs({"priority": "High"})
        second = compose_options_from_kwargs({"priority": "Low"})
        self.assertEqual(first, {"priorityLevel": "High"})
        self.assertEqual(second, {"priorityLevel": "Low"})
        self.assertIsNot(first, second)


class TestMatchesOldBuildOptions(unittest.TestCase):
    """Checks that the keyword mapping gives the same result as the older
    `_base.build_options`.

    `build_options` also does other work: it records the operation start time,
    copies `timeout`, and sets the match conditions. This class only compares the
    keyword mapping step, which must give exactly the same result.
    """

    KWARG_INPUTS = [
        {},
        {"priority": "High"},
        {
            "priority": "High",
            "throughput_bucket": 2,
            "no_response": True,
        },
        {"some_unrecognized": "value"},
    ]

    def _compose_options_old_way(self, kwargs):
        """Copy of only the keyword mapping step of `_base.build_options`.

        Calling `build_options` directly would also run its other steps, so the
        results could not be compared directly.
        """
        options = dict(kwargs.pop("request_options", {}) or {})
        for kwarg, opt_key in COMMON_OPTIONS.items():
            if kwarg in kwargs:
                options[opt_key] = kwargs.pop(kwarg)
        return options

    def test_kwarg_mapping_matches_old_build_options_rust(self):
        """For each input, both give the same options and remove the same keywords from
        the input.
        """
        for inputs in self.KWARG_INPUTS:
            with self.subTest(kwargs=inputs):
                helper_in = dict(inputs)
                old_in = dict(inputs)
                self.assertEqual(
                    compose_options_from_kwargs(helper_in),
                    self._compose_options_old_way(old_in),
                )
                # Both took the same keywords out of the input.
                self.assertEqual(helper_in, old_in)


if __name__ == "__main__":
    unittest.main()
