# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

import json
from datetime import datetime, timedelta
from math import ceil
from time import sleep
from unittest.mock import Mock, patch

import pytest

from devtools_testutils import recorded_by_proxy
from devtools_testutils.storage import StorageRecordedTestCase
from settings.testcase import ChangeFeedPreparer

# To run these tests locally in PyCharm, ensure the following directories are set a "Sources Root":
#    azure-storage-blob
#    azure-storage-blob-changefeed
#    azure-storage-blob-changefeed/azure/storage/blob
#    azure-storage-blob-changefeed/azure/storage/blob/changefeed
# Then uncomment this import and comment out the other.
# from changefeed import ChangeFeedClient
from azure.storage.blob.changefeed import ChangeFeedClient
from azure.storage.blob.changefeed._models import ChangeFeed, Chunk


def _build_change_feed(blob_names):
    """Build a ChangeFeed backed by a mock client, skipping the network-bound _initialize()."""
    blobs = [Mock() for _ in blob_names]
    for blob, name in zip(blobs, blob_names):
        blob.name = name
    client = Mock()
    client.list_blobs.return_value = blobs
    with patch.object(ChangeFeed, "_initialize"):
        return ChangeFeed(client, page_size=100)


def _avro_long(n):
    n = (n << 1) ^ (n >> 63)
    out = bytearray()
    while n & ~0x7F:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def _avro_bytes(b):
    return _avro_long(len(b)) + b


def _avro_encode(schema, value):
    if isinstance(schema, list):  # ["null", X] union; always write the non-null branch
        return _avro_long(1) + _avro_encode(schema[1], value)
    t = schema if isinstance(schema, str) else schema["type"]
    if t == "long":
        return _avro_long(value)
    if t == "string":
        return _avro_bytes(value.encode("utf-8"))
    if t == "enum":
        return _avro_long(schema["symbols"].index(value))
    if t == "record":
        return b"".join(_avro_encode(f["type"], value[f["name"]]) for f in schema["fields"])
    raise NotImplementedError(t)


def _build_avro_file(schema, record):
    sync = b"\x00" * 16
    header = b"Obj\x01" + _avro_long(1) + _avro_bytes(b"avro.schema") + _avro_bytes(json.dumps(schema).encode())
    header += _avro_long(0) + sync
    data = _avro_encode(schema, record)
    return header + _avro_long(1) + _avro_long(len(data)) + data + sync


# schema version: (new event type, new api, new data fields, values for the new fields)
_SCHEMA_VERSION_CASES = {
    6: (
        "AppendBlobDataUpdated",
        "AppendBlock",
        [{"name": "contentOffset", "type": ["null", "long"]}, {"name": "creationTime", "type": ["null", "string"]}],
        {"contentOffset": 512, "creationTime": "2026-12-08T00:00:00.0000000Z"},
    ),
    7: (
        "BlobLastAccessTimeUpdated",
        "UpdateLastAccessTime",
        [{"name": "lastAccessTime", "type": ["null", "string"]}],
        {"lastAccessTime": "2026-12-08T00:00:00.0000000Z"},
    ),
    8: (
        "ContainerCreated",
        "RestoreContainer",
        [{"name": "restoredContainerVersion", "type": ["null", "string"]}],
        {"restoredContainerVersion": "01D64EB1D0C3B2A0"},
    ),
}


@pytest.mark.playback_test_only
class TestStorageChangeFeed(StorageRecordedTestCase):

    @pytest.mark.parametrize(
        "segment_path",
        [
            "idx/segments/2026/02/20/0827/meta.json",
            "idx/segments/2022/11/28/2300/meta.json",
            "idx/segments/1601/01/01/0000/meta.json",
        ],
    )
    def test_valid_segment_path_is_accepted(self, segment_path):
        assert ChangeFeed._is_valid_segment_path(segment_path) is True

    @pytest.mark.parametrize(
        "segment_path",
        [
            "idx/segments/2026/02/20",  # day-level directory marker (the reported crash)
            "idx/segments/2026/02/20/0000",  # minute-level directory marker
            "idx/segments/2026/02",  # month-level directory marker
            "idx/segments/2026",  # year-level directory marker
            "idx/segments",  # prefix only
            "idx/segments/2026/02/20/0000/",  # trailing slash -> empty file token
        ],
    )
    def test_directory_marker_or_malformed_path_is_rejected(self, segment_path):
        assert ChangeFeed._is_valid_segment_path(segment_path) is False

    def test_parse_datetime_from_valid_segment_path(self):
        assert ChangeFeed._parse_datetime_from_segment_path("idx/segments/2026/02/20/0000/meta.json") == datetime(
            2026, 2, 20, 0
        )

    def test_get_segment_paths_skips_directory_markers(self):
        blob_names = [
            "idx/segments/2026/02/20",  # day-level marker
            "idx/segments/2026/02/20/0000",  # minute-level marker
            "idx/segments/2026/02/20/0000/meta.json",  # real segment
            "idx/segments/2026/02/20/0100/meta.json",  # real segment
        ]
        change_feed = _build_change_feed(blob_names)

        results = list(change_feed._get_segment_paths(start_year=""))

        # The generator yields a trailing None sentinel to signal "no more segments".
        assert results[-1] is None
        yielded_segments = [path for path in results if path is not None]
        assert yielded_segments == [
            "idx/segments/2026/02/20/0000/meta.json",
            "idx/segments/2026/02/20/0100/meta.json",
        ]

    def test_get_segment_paths_does_not_raise_on_directory_markers(self):
        blob_names = ["idx/segments/2026/02/20", "idx/segments/2026/02/20/0000/meta.json"]
        change_feed = _build_change_feed(blob_names)

        yielded_segments = [path for path in change_feed._get_segment_paths(start_year="") if path]
        assert yielded_segments == ["idx/segments/2026/02/20/0000/meta.json"]

    # --Test cases for change feed -----------------------------------------
    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_get_change_feed_events_by_page(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)
        results_per_page = 10
        change_feed = cf_client.list_changes(results_per_page=results_per_page).by_page()

        # get first page of events
        change_feed_page1 = next(change_feed)
        events_per_page1 = list(change_feed_page1)

        # get second page of events
        change_feed_page2 = next(change_feed)
        events_per_page2 = list(change_feed_page2)

        # Assert
        assert len(events_per_page1) == results_per_page
        assert len(events_per_page2) == results_per_page
        assert events_per_page1[results_per_page - 1]["id"] != events_per_page2[0]["id"]

        # Merge the two small pages into one
        events_per_page1.extend(events_per_page2)
        merged_two_pages = events_per_page1

        # get a page with the size of merged pages
        change_feed = cf_client.list_changes(results_per_page=2 * results_per_page).by_page()
        one_page = list(next(change_feed))

        # Assert
        # getting two pages separately gives the same result as getting the big page at once
        for i, one_page_event in enumerate(one_page):
            assert merged_two_pages[i].get("id") == one_page_event["id"]

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_get_all_change_feed_events(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)
        change_feed = cf_client.list_changes()
        all_events = list(change_feed)
        total_events = len(all_events)

        assert len(all_events) > 0

        results_per_page = 500
        change_feed_by_page = cf_client.list_changes(results_per_page=results_per_page).by_page()
        pages = list(change_feed_by_page)
        event_number_in_all_pages = 0
        for page in pages:
            page_size = len(list(page))
            event_number_in_all_pages += page_size

        assert ceil(len(all_events) * 1.0 / results_per_page) == len(pages)
        assert total_events == event_number_in_all_pages

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_get_change_feed_events_with_continuation_token(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)
        # To get the total events number
        start_time = datetime(2022, 11, 15)
        end_time = datetime(2022, 11, 18)
        change_feed = cf_client.list_changes(start_time=start_time, end_time=end_time)
        all_events = list(change_feed)
        total_events = len(all_events)

        # To start read events and get continuation token
        change_feed = cf_client.list_changes(start_time=start_time, end_time=end_time, results_per_page=180).by_page()
        change_feed_page1 = next(change_feed)
        events_per_page1 = list(change_feed_page1)
        token = change_feed.continuation_token

        # restart to read using the continuation token
        rest_events = []
        change_feed2 = cf_client.list_changes().by_page(continuation_token=token)
        for page in change_feed2:
            rest_events.extend(list(page))

        # Assert the
        assert total_events == len(events_per_page1) + len(rest_events)

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_get_change_feed_events_in_a_time_range(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)
        start_time = datetime(2022, 11, 15)
        end_time = datetime(2022, 11, 18)
        change_feed = cf_client.list_changes(start_time=start_time, end_time=end_time, results_per_page=2).by_page()

        # print first page of events
        page1 = next(change_feed)
        events = list(page1)

        assert len(events) != 0

    @ChangeFeedPreparer()
    def test_change_feed_does_not_fail_on_empty_event_stream(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)
        start_time = datetime(2300, 1, 1)
        change_feed = cf_client.list_changes(start_time=start_time)

        events = list(change_feed)
        assert len(events) == 0

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_read_change_feed_tail_where_3_shards_have_data(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)

        start_time = datetime(2022, 11, 27)
        end_time = datetime(2022, 11, 29)

        change_feed = cf_client.list_changes(start_time=start_time, end_time=end_time).by_page()

        events = []
        for page in change_feed:
            for event in page:
                events.append(event)
        token = change_feed.continuation_token

        dict_token = json.loads(token)
        assert len(events) > 0
        assert dict_token["CursorVersion"] == 1
        assert dict_token["UrlHost"] is not None
        assert len(dict_token["CurrentSegmentCursor"]["ShardCursors"]) == 3
        assert dict_token["CurrentSegmentCursor"]["SegmentPath"] is not None
        assert dict_token["CurrentSegmentCursor"]["CurrentShardPath"] is not None

        if self.is_live:
            sleep(120)
        print("continue printing events")

        # restart using the continuation token after waiting for 2 minutes
        change_feed2 = cf_client.list_changes(results_per_page=6).by_page(continuation_token=token)
        change_feed_page2 = next(change_feed2)
        events2 = []
        for event in change_feed_page2:
            events2.append(event)

        assert events2 != 0

        if self.is_live:
            sleep(120)
        print("continue printing events")

        # restart using the continuation token which has Non-zero EventIndex for 3 shards
        token2 = change_feed2.continuation_token
        dict_token2 = json.loads(token2)
        assert len(dict_token2["CurrentSegmentCursor"]["ShardCursors"]) == 3
        assert dict_token2["CurrentSegmentCursor"]["ShardCursors"][0]["EventIndex"] != 0
        assert dict_token2["CurrentSegmentCursor"]["ShardCursors"][1]["EventIndex"] != 0
        assert dict_token2["CurrentSegmentCursor"]["ShardCursors"][2]["EventIndex"] != 0

        change_feed3 = cf_client.list_changes(results_per_page=57).by_page(continuation_token=token2)
        change_feed_page3 = next(change_feed3)
        events3 = []
        for event in change_feed_page3:
            events3.append(event)
        assert events2 != 0

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_read_change_feed_tail_where_only_1_shard_has_data(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)

        start_time = datetime(2022, 11, 27)
        end_time = datetime(2022, 11, 29)

        change_feed = cf_client.list_changes(start_time=start_time, end_time=end_time, results_per_page=3).by_page()

        page = next(change_feed)
        events_on_first_page = []
        for event in page:
            events_on_first_page.append(event)

        token = change_feed.continuation_token
        dict_token = json.loads(token)

        assert len(events_on_first_page) == 3
        assert dict_token["CursorVersion"] == 1
        assert dict_token["UrlHost"] is not None
        assert len(dict_token["CurrentSegmentCursor"]["ShardCursors"]) == 3
        assert dict_token["CurrentSegmentCursor"]["SegmentPath"] is not None
        assert dict_token["CurrentSegmentCursor"]["CurrentShardPath"] is not None

        print("continue printing events")

        change_feed2 = cf_client.list_changes(results_per_page=5).by_page(continuation_token=token)
        events2 = []
        for page in change_feed2:
            for event in page:
                events2.append(event)

        assert len(events2) != 0

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_read_change_feed_with_3_shards_in_a_time_range(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)

        # to get continuation token
        start_time = datetime(2022, 11, 27)
        end_time = datetime(2022, 11, 29)
        change_feed = cf_client.list_changes(start_time=start_time, end_time=end_time, results_per_page=16).by_page()

        page = next(change_feed)
        events = list(page)
        assert len(events) == 16

        token = change_feed.continuation_token

        dict_token = json.loads(token)
        assert dict_token["CursorVersion"] == 1
        assert dict_token["EndTime"] is not None
        assert dict_token["UrlHost"] is not None
        assert len(dict_token["CurrentSegmentCursor"]["ShardCursors"]) == 3
        assert dict_token["CurrentSegmentCursor"]["SegmentPath"] is not None
        assert dict_token["CurrentSegmentCursor"]["CurrentShardPath"] is not None

        change_feed2 = cf_client.list_changes().by_page(continuation_token=token)
        events = list(next(change_feed2))

        end_time_str = (end_time + timedelta(hours=1)).isoformat()
        assert events[len(events) - 1]["eventTime"] < end_time_str

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_read_3_shards_change_feed_during_a_time_range_in_multiple_times_gives_same_result_as_reading_all(
        self, **kwargs
    ):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")
        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)

        # to read until the end
        start_time = datetime(2022, 11, 27)
        end_time = datetime(2022, 11, 29)

        all_events = list(cf_client.list_changes(start_time=start_time, end_time=end_time))
        change_feed = cf_client.list_changes(start_time=start_time, end_time=end_time, results_per_page=50).by_page()

        events = []
        for _ in (0, 2):
            page = next(change_feed)
            for event in page:
                events.append(event)
        token = change_feed.continuation_token

        dict_token = json.loads(token)
        assert len(events) > 0
        assert dict_token["CursorVersion"] == 1
        assert dict_token["UrlHost"] is not None
        assert len(dict_token["CurrentSegmentCursor"]["ShardCursors"]) == 3
        assert dict_token["CurrentSegmentCursor"]["SegmentPath"] is not None
        assert dict_token["CurrentSegmentCursor"]["CurrentShardPath"] is not None

        # make sure end_time and continuation_token are mutual exclusive
        with pytest.raises(ValueError):
            cf_client.list_changes(results_per_page=50, end_time=datetime.now()).by_page(continuation_token=token)
        # make sure start_time and continuation_token are mutual exclusive
        with pytest.raises(ValueError):
            cf_client.list_changes(results_per_page=50, start_time=datetime.now()).by_page(continuation_token=token)

        change_feed2 = cf_client.list_changes(results_per_page=50).by_page(continuation_token=token)
        events2 = []
        for _ in (0, 2):
            page = next(change_feed2)
            for event in page:
                events2.append(event)

        assert events2 != 0

        # restart using the continuation token which has Non-zero EventIndex for 3 shards
        token2 = change_feed2.continuation_token
        dict_token2 = json.loads(token2)
        assert len(dict_token2["CurrentSegmentCursor"]["ShardCursors"]) == 3

        change_feed3 = cf_client.list_changes(results_per_page=50).by_page(continuation_token=token2)
        events3 = []
        for page in change_feed3:
            for event in page:
                events3.append(event)

        token3 = change_feed3.continuation_token
        dict_token3 = json.loads(token3)

        assert events3 != 0
        assert len(dict_token3["CurrentSegmentCursor"]["ShardCursors"]) == 3
        assert len(events) + len(events2) + len(events3) == len(all_events)

    @ChangeFeedPreparer()
    @recorded_by_proxy
    def test_list_3_shards_events_works_with_1_shard_cursor(self, **kwargs):
        storage_account_name = kwargs.pop("storage_account_name")
        storage_account_key = kwargs.pop("storage_account_key")

        cf_client = ChangeFeedClient(self.account_url(storage_account_name, "blob"), storage_account_key.secret)
        start_time = datetime(2022, 11, 27)
        end_time = datetime(2022, 11, 29)
        change_feed = cf_client.list_changes(results_per_page=1, start_time=start_time, end_time=end_time).by_page()
        next(change_feed)
        token_with_1_shard = change_feed.continuation_token

        change_feed = cf_client.list_changes(results_per_page=50).by_page(continuation_token=token_with_1_shard)
        events = []
        for _ in range(0, 2):
            page = next(change_feed)
            for event in page:
                events.append(event)
        dict_token = json.loads(change_feed.continuation_token)
        dict_token_with_1_shard = json.loads(token_with_1_shard)
        assert len(dict_token_with_1_shard["CurrentSegmentCursor"]["ShardCursors"]) == 1
        assert len(dict_token["CurrentSegmentCursor"]["ShardCursors"]) == 3

    @pytest.mark.parametrize("schema_version", sorted(_SCHEMA_VERSION_CASES))
    def test_change_feed_event_schema_versions_are_parsed(self, schema_version):
        event_type, api, new_fields, new_values = _SCHEMA_VERSION_CASES[schema_version]
        event_type_enum = {"type": "enum", "name": "EventTypeEnum", "symbols": ["BlobCreated", event_type]}
        api_enum = {"type": "enum", "name": "ApiEnum", "symbols": ["PutBlob", api]}
        data_fields = [{"name": "api", "type": api_enum}] + new_fields
        schema = {
            "type": "record",
            "name": "BlobChangeEvent",
            "fields": [
                {"name": "schemaVersion", "type": "long"},
                {"name": "eventType", "type": event_type_enum},
                {"name": "data", "type": {"type": "record", "name": "BlobChangeEventData", "fields": data_fields}},
            ],
        }
        event = {"schemaVersion": schema_version, "eventType": event_type, "data": {"api": api, **new_values}}
        file_bytes = _build_avro_file(schema, event)
        blob_client = Mock()
        blob_client.get_blob_properties.return_value.size = len(file_bytes)
        blob_client.download_blob.side_effect = lambda offset=0, length=None: Mock(
            chunks=lambda: iter([file_bytes[offset : offset + length]])
        )
        client = Mock()
        client.get_blob_client.return_value = blob_client

        events = list(Chunk(client, "log/00/2026/12/08/0000/00000.avro"))

        assert events == [event]
