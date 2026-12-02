# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Self-contained DISTINCT helpers copied from tests/test_config.py."""

import collections
from contextlib import contextmanager
import traceback

import pytest

from azure.core.exceptions import AzureError
from azure.cosmos._backend.errors import UnsupportedQueryError


@contextmanager
def distinct_query_diagnostics(query):
    """Put the actual query error first so CI cannot hide it behind wrapper frames."""
    try:
        yield
    except (AzureError, UnsupportedQueryError, TimeoutError) as error:
        pytest.fail(
            f"DISTINCT query failed: {type(error).__name__}: {error}\n"
            f"Query: {query}\n"
            "Partition key: not specified\n\n"
            f"Original traceback:\n{traceback.format_exc()}",
            pytrace=False,
        )


class DistinctConfig:
    @classmethod
    async def _validate_distinct_on_different_types_and_field_orders(cls, collection, query, expected_results):
        # Source helper: tests/test_config.py::TestConfig._validate_distinct_on_different_types_and_field_orders
        query_iterable = collection.query_items(query)
        results = [item async for item in query_iterable]
        for i in range(len(expected_results)):
            assert results[i] in expected_results

    @classmethod
    async def _validate_distinct_offset_limit(cls, created_collection, query, results):
        # Source helper: tests/test_config.py::TestConfig._validate_distinct_offset_limit
        query_iterable = created_collection.query_items(query=query)
        assert list(map(lambda doc: doc['value'], [item async for item in query_iterable])) == results

    @classmethod
    async def _validate_offset_limit(cls, created_collection, query, results):
        # Source helper: tests/test_config.py::TestConfig._validate_offset_limit
        query_iterable = created_collection.query_items(query=query)
        assert list(map(lambda doc: doc['pk'], [item async for item in query_iterable])) == results

    @classmethod
    def _get_query_result_string(cls, query_result, fields):
        if type(query_result) is not dict:
            return str(query_result)
        res = str(query_result[fields[0]] if fields[0] in query_result else None)
        if len(fields) == 2:
            res = res + "," + str(query_result[fields[1]] if fields[1] in query_result else None)

        return res

    @classmethod
    async def _validate_distinct(cls, created_collection, query, results, is_select, fields):
        query_iterable = created_collection.query_items(query=query)
        query_results = [item async for item in query_iterable]

        assert len(results) == len(query_results)
        query_results_strings = []
        result_strings = []
        for i in range(len(results)):
            query_results_strings.append(cls._get_query_result_string(query_results[i], fields))
            result_strings.append(str(results[i]))
        if is_select:
            query_results_strings = sorted(query_results_strings)
            result_strings = sorted(result_strings)
        assert result_strings == query_results_strings

    @classmethod
    def _pad_with_none(cls, documents_param, field):
        for doc in documents_param:
            if field not in doc:
                doc[field] = None
        return documents_param

    @classmethod
    def _get_distinct_docs(cls, documents_param, field1, field2, is_order_by_or_value):
        if field2 is None:
            res = collections.OrderedDict.fromkeys(doc[field1] for doc in documents_param)
            if is_order_by_or_value:
                res = filter(lambda x: False if x is None else True, res)
        else:
            res = collections.OrderedDict.fromkeys(str(doc[field1]) + "," + str(doc[field2]) for doc in documents_param)
        return list(res)


def check_mixed_distinct(case, created_collection, **scope):
    payloads = [
        {'f1': 1, 'f2': 'value', 'f3': 100000000000000000, 'f4': [1, 2, '3'], 'f5': {'f6': {'f7': 2}}},
        {'f2': '\'value', 'f4': [1.0, 2, '3'], 'f5': {'f6': {'f7': 2.0}}, 'f1': 1.0, 'f3': 100000000000000000.00},
        {'f3': 100000000000000000.0, 'f5': {'f6': {'f7': 2}}, 'f2': '\'value', 'f1': 1, 'f4': [1, 2.0, '3']}
    ]
    for i, body in enumerate(payloads):
        created_collection.create_item(dict(body, id=str(i), pk="test"))
    for field, expected in (("f1", [1]), ("f2", ["value", "'value"]), ("f3", [100000000000000000]),
                            ("f4", [[1, 2, "3"]]), ("f5.f6", [{"f7": 2}])):
        rows = list(created_collection.query_items(f"SELECT DISTINCT VALUE c.{field} FROM c", **scope))
        case.assertCountEqual(rows, expected)
    rows = list(created_collection.query_items("SELECT DISTINCT VALUE c.f2 FROM c ORDER BY c.f2", **scope))
    case.assertEqual(rows, ["'value", "value"])
    for order_by in ("", " ORDER BY c.f1"):
        rows = list(created_collection.query_items("SELECT DISTINCT c.f1, c.f2, c.f3 FROM c" + order_by, **scope))
        case.assertCountEqual(rows, [{k: d[k] for k in ("f1", "f2", "f3")} for d in payloads[:2]])
