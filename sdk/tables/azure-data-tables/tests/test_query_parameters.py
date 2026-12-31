# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------
from datetime import datetime, timedelta, timezone

from azure.data.tables._decoder import TableEntityDecoder
from azure.data.tables._encoder import TableEntityEncoder
from azure.data.tables._serialize import _parameter_filter_substitution


class TestQueryParameterUnitTests:
    def test_filter_preserves_service_datetime_precision(self):
        entity = TableEntityDecoder()(
            {
                "Timestamp": "2025-03-01T12:00:00.1234567Z",
                "Created@odata.type": "Edm.DateTime",
                "Created": "2025-03-01T12:00:00.1234561Z",
            }
        )
        parameters = {"last": entity.metadata["timestamp"], "created": entity["Created"]}

        query = _parameter_filter_substitution(parameters, "Timestamp gt @last and Created eq @created")

        assert query == (
            "Timestamp gt datetime'2025-03-01T12:00:00.1234567Z' "
            "and Created eq datetime'2025-03-01T12:00:00.1234561Z'"
        )
        assert TableEntityEncoder()({"Created": entity["Created"]})["Created"] == "2025-03-01T12:00:00.1234561Z"

    def test_filter_formats_modified_and_local_datetimes_in_utc(self):
        entity = TableEntityDecoder()({"Timestamp": "2025-03-01T12:00:00.1234567Z"})
        timestamp = entity.metadata["timestamp"]
        offset = timezone(timedelta(hours=2))

        for value, expected in (
            (timestamp.replace(microsecond=654321), "2025-03-01T12:00:00.654321Z"),
            (timestamp + timedelta(microseconds=1), "2025-03-01T12:00:00.123457Z"),
            (timestamp.astimezone(offset), "2025-03-01T12:00:00.123456Z"),
            (datetime(2025, 3, 1, 14, tzinfo=offset), "2025-03-01T12:00:00.000000Z"),
        ):
            query = _parameter_filter_substitution({"last": value}, "Timestamp gt @last")
            assert query == f"Timestamp gt datetime'{expected}'"
