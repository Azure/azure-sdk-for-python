# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Request and response records shared by the client adapters.

Request headers and query data are immutable snapshots. Response headers and cursor progress
remain mutable. Pass the absolute deadline separately from the request.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar, Mapping, Optional, Union

from azure.core.utils import CaseInsensitiveDict
from .request_settings import RequestSettings, _ValidatedSettings, validate_utf8_decoding_mode
from .partition_key_input import BindingPartitionKey
from ._immutable import freeze_headers, freeze_json

if TYPE_CHECKING:
    from azure.cosmos._rust import _ItemFeedCursor


@dataclass(frozen=True)
class ContainerMetadata:
    """A container's service-assigned resource ID and partition-key definition.

    Empty paths and no kind indicate an absent definition. A system-key flag of None means
    unknown, not False.
    """

    rid: str
    partition_key_paths: tuple[str, ...] = ()
    partition_key_kind: Optional[str] = None
    system_key: Optional[bool] = None


@dataclass(frozen=True)
class ReadManyItem:
    """An item ID and its full partition key for a read-many request."""

    protocol_version: ClassVar[int] = 3

    item_id: str
    partition_key: BindingPartitionKey

    def __post_init__(self) -> None:
        if not isinstance(self.item_id, str) or not self.item_id:
            raise ValueError("ReadManyItem requires a nonempty item ID")
        if not isinstance(self.partition_key, BindingPartitionKey) or self.partition_key.kind != "components":
            raise TypeError("ReadManyItem requires explicit partition-key components")


@dataclass(frozen=True)
class PreparedRequest:
    """Inputs for one operation or page fetch, which may still require a metadata lookup."""

    protocol_version: ClassVar[int] = 3

    #: One of the ``OP_*`` constants in :mod:`~azure.cosmos._backend.operations`.
    op: str

    #: e.g. ``"dbs/{db}/colls/{coll}"``.
    container_link: str

    #: Request body, already turned into JSON bytes. Empty for operations that
    #: send no body, such as ``delete_item``.
    body_bytes: bytes

    #: Supplied partition-key values, or an instruction such as extracting the
    #: key from the item. BindingPartitionKey keeps those cases distinct.
    partition_key: BindingPartitionKey

    #: Actual HTTP request headers only, including customer headers.
    headers: Mapping[str, str] = field(default_factory=dict)

    #: Named operation settings, separate from raw header overrides.
    settings: RequestSettings = field(default_factory=RequestSettings)

    #: Target name, such as an item id or a database name. For create and upsert,
    #: this also holds the id already read from the body when it is a non-empty
    #: string, so the body is not parsed again. When it is None or empty, the id
    #: is read from the body.
    item_id: Optional[str] = None

    #: Limits on which partition keys a retained item query may search,
    #: separate from the SQL and parameters sent in the JSON body.
    query_scope: Optional[QueryScope] = None

    #: The item's _self link from an earlier response, used by dictionary reads,
    #: replacements and patches. A link built from the resource ID selects the
    #: original item, not a new item with the same id. A link built from names
    #: can match a new item with the same name.
    item_self_link: Optional[str] = None
    read_many_items: tuple[ReadManyItem, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.body_bytes, bytes):
            raise TypeError("PreparedRequest.body_bytes must be immutable bytes")
        if not isinstance(self.settings, RequestSettings):
            raise TypeError("PreparedRequest requires typed RequestSettings")
        if not isinstance(self.op, str) or not isinstance(self.container_link, str):
            raise TypeError("PreparedRequest operation and container_link must be strings")
        if self.item_id is not None and not isinstance(self.item_id, str):
            raise TypeError("PreparedRequest.item_id must be a string or None")
        if self.item_self_link is not None and not isinstance(self.item_self_link, str):
            raise TypeError("PreparedRequest.item_self_link must be a string or None")
        if not isinstance(self.partition_key, BindingPartitionKey):
            raise TypeError("PreparedRequest requires a typed BindingPartitionKey")
        if self.query_scope is not None and not isinstance(self.query_scope, QueryScope):
            raise TypeError("PreparedRequest requires a typed QueryScope")
        if not isinstance(self.read_many_items, tuple) or any(
            not isinstance(item, ReadManyItem) for item in self.read_many_items
        ):
            raise TypeError("PreparedRequest.read_many_items must be a tuple of ReadManyItem")
        object.__setattr__(self, "headers", freeze_headers(self.headers))


@dataclass(frozen=True)
# azure.cosmos._rust reads these fields directly; keep them flat.
class PreparedFaultInjectionRule(_ValidatedSettings):  # pylint: disable=too-many-instance-attributes
    """Test settings for making selected requests fail or wait.

    The builder checks allowed operations and value ranges. This object checks
    field types and keeps the resulting rule from being edited.
    """

    id: str
    #: Operation label for the rule, such as "ReadItem"; "All" applies the rule to every operation.
    operation_type: str
    status_code: Optional[int] = None
    sub_status: int = 0
    container_id: Optional[str] = None
    region: Optional[str] = None
    delay_ms: int = 0
    probability: float = 1.0
    hit_limit: Optional[int] = None
    enabled: bool = True
    error_type: Optional[str] = None
    response_body: bytes = b""
    #: Synthetic HTTP response headers, copied independently of the caller.
    response_headers: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._check_type("id", self.id, str, optional=False)
        self._check_type("operation_type", self.operation_type, str, optional=False)
        self._check_type("status_code", self.status_code, int)
        self._check_type("sub_status", self.sub_status, int, optional=False)
        self._check_type("container_id", self.container_id, str)
        self._check_type("region", self.region, str)
        self._check_type("delay_ms", self.delay_ms, int, optional=False)
        self._check_number("probability", self.probability)
        self._check_type("hit_limit", self.hit_limit, int)
        self._check_type("enabled", self.enabled, bool, optional=False)
        self._check_type("error_type", self.error_type, str)
        self._check_type("response_body", self.response_body, bytes, optional=False)
        object.__setattr__(self, "response_headers", freeze_headers(self.response_headers))


@dataclass(frozen=True)
# azure.cosmos._rust reads these field names when it creates the client; do not rename them.
class PreparedClientConfig(_ValidatedSettings):  # pylint: disable=too-many-instance-attributes
    """The client's checked settings, kept for all of its operations.

    build_client_config checks the supplied options and creates this read-only
    record. For example, the customer app's preferred_locations=["West US"]
    becomes preferred_locations=("West US",). Adding "East US" to the
    original list afterward does not change this record.

    Proxy and connection timeout settings are not part of this record. Set them
    with ConnectionPoolOptions on a CosmosRuntime.
    """

    #: Regions in the customer's preferred order, such as ("West US", "East US").
    #: An empty tuple sets no preferred order.
    preferred_locations: tuple[str, ...] = ()

    #: Regions excluded from this client's operations, such as ("Central US",).
    #: An empty tuple excludes none through this setting.
    excluded_locations: tuple[str, ...] = ()

    #: Maximum retries after HTTP 429, when the service asks the client to slow
    #: down. Comes from retry_throttle_total or retry_total. None uses the default.
    throttling_max_retry_count: Optional[int] = None

    #: Most total time, in seconds, to wait across retries after HTTP 429. After
    #: that, the SDK returns the 429 error. Comes from
    #: throttle_retry_wait_threshold_seconds or retry_backoff_max. None uses the default.
    throttling_max_retry_wait_time_seconds: Optional[float] = None

    #: Delay before the SDK may send the same request to another region while
    #: the first one is still waiting. This is called cross-region hedging.
    #: None turns it off. The threshold_steps_ms option is not supported; only
    #: one threshold can be set.
    hedging_threshold_ms: Optional[int] = None

    #: Optional label added to the User-Agent header, such as "orders-westus".
    #: The builder turns an empty string into None. The SDK checks its length
    #: and that it has only letters, digits, "-", "_", ".", or "~".
    user_agent_suffix: Optional[str] = None

    #: Read consistency for reads: Eventual, ConsistentPrefix, Session,
    #: BoundedStaleness, or Strong. None keeps the account default.
    #: This does not change account settings or write consistency.
    consistency_level: Optional[str] = None
    utf8_decoding_mode: Optional[str] = None

    #: Default time limit for each operation; per-call settings override it.
    operation_timeout_seconds: Optional[float] = None

    #: Test rules for failures and delays. Clients with different rules use separate drivers.
    fault_injection_rules: tuple[PreparedFaultInjectionRule, ...] = ()

    #: Application-header defaults, copied independently of the caller's mapping.
    headers: Mapping[str, str] = field(default_factory=dict, repr=False)

    #: Token scope override captured at client construction; None uses the account scope.
    aad_scope_override: Optional[str] = None

    def __post_init__(self) -> None:
        for name in ("preferred_locations", "excluded_locations", "fault_injection_rules"):
            value = getattr(self, name)
            if not isinstance(value, (list, tuple)):
                raise TypeError(f"PreparedClientConfig.{name} must be a list or tuple")
            object.__setattr__(self, name, tuple(value))
        self._check_strings("preferred_locations", self.preferred_locations)
        self._check_strings("excluded_locations", self.excluded_locations)
        self._check_type("throttling_max_retry_count", self.throttling_max_retry_count, int)
        if self.throttling_max_retry_wait_time_seconds is not None:
            self._check_number("throttling_max_retry_wait_time_seconds", self.throttling_max_retry_wait_time_seconds)
        self._check_type("hedging_threshold_ms", self.hedging_threshold_ms, int)
        self._check_type("user_agent_suffix", self.user_agent_suffix, str)
        self._check_type("consistency_level", self.consistency_level, str)
        validate_utf8_decoding_mode(self.utf8_decoding_mode)
        if self.operation_timeout_seconds is not None:
            self._check_number("operation_timeout_seconds", self.operation_timeout_seconds)
        if any(not isinstance(rule, PreparedFaultInjectionRule) for rule in self.fault_injection_rules):
            self._invalid_type("fault_injection_rules")
        if not isinstance(self.headers, Mapping) or any(
            # Only exact str keys and values are accepted; subclasses are rejected.
            # pylint: disable-next=unidiomatic-typecheck
            type(key) is not str or type(value) is not str for key, value in self.headers.items()
        ):
            self._invalid_type("headers")
        self._check_type("aad_scope_override", self.aad_scope_override, str)
        object.__setattr__(self, "headers", freeze_headers(self.headers))


@dataclass(frozen=True)
class BackendResponse:
    """A backend response with status, headers, body bytes, and optional diagnostics."""

    #: HTTP status code.
    status_code: int

    #: Cosmos sub-status code (``x-ms-substatus``); ``0`` if absent.
    sub_status: int = 0

    #: Response headers returned by azure.cosmos._rust. Some service headers
    #: may not be included.
    headers: Optional[CaseInsensitiveDict] = None

    #: Raw response body bytes. May be empty for 204 / no-content.
    body: bytes = b""

    #: Request diagnostics. Response helpers expose a supplied value as
    #: text in the public diagnostics header.
    diagnostics: Any = None


@dataclass(frozen=True)
class QueryScope:
    """Define which partition-key range a query may search.

    feed_range contains lower and upper key-range bounds, or None for no such
    restriction. allow_cross_partition records whether the query may search
    across partitions. as_dict supplies these values for requests and
    continuation tokens.
    """

    feed_range: Optional[tuple[str, str]] = None
    allow_cross_partition: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.allow_cross_partition, bool):
            raise TypeError("allow_cross_partition must be bool")
        if self.feed_range is not None and (
            not isinstance(self.feed_range, tuple)
            or len(self.feed_range) != 2
            or any(not isinstance(bound, str) for bound in self.feed_range)
            or self.feed_range[0] >= self.feed_range[1]
        ):
            raise ValueError("feed_range must be a nonempty min/max string tuple")

    def as_dict(self) -> dict[str, object]:
        return {
            "feed_range": (
                list(self.feed_range) if self.feed_range is not None else None
            ),
            "allow_cross_partition": self.allow_cross_partition,
        }


@dataclass(frozen=True)
# Holds every input for one page fetch, including the feed cursor.
class PreparedPageRequest:  # pylint: disable=too-many-instance-attributes
    """Inputs for one query, listing, or change-feed page.

    Some queries must collect results before returning their first page.
    """

    protocol_version: ClassVar[int] = 3

    #: An operation name supported by the page-function tables for this cursor mode.
    op: str

    #: e.g. ``"dbs/{db}/colls/{coll}"`` -- the resource being queried. Empty for
    #: paged operations that cover a whole account (``list_databases``) and so
    #: have no container; the field is ignored for those.
    container_link: str

    #: Query text (``"SELECT * FROM c WHERE c.k = @k"``), or ``None`` for the
    #: operations without SQL, such as read_all_items and list_databases.
    query: Optional[str] = None

    #: Query parameters, such as {"name": "@customer", "value": "customer-17"}, in order.
    parameters: tuple = ()

    #: Partition-key selection. The default does not restrict the query to one key.
    partition_key: BindingPartitionKey = field(
        default_factory=lambda: BindingPartitionKey("cross_partition")
    )

    #: Page-size hint (``x-ms-max-item-count``); ``None`` keeps the default.
    max_item_count: Optional[int] = None

    #: Continuation token for this page, or None for no supplied token.
    #: A feed cursor can still carry progress from an earlier fetch.
    continuation: Optional[str] = None

    #: Actual HTTP request headers only.
    headers: Mapping[str, str] = field(default_factory=dict)
    #: Operation settings sent with the page request.
    settings: RequestSettings = field(default_factory=RequestSettings)

    #: Feed cursor kept by this page iterator. None selects stateless
    #: paging; a continuation token may still be supplied.
    cursor: Optional[_ItemFeedCursor] = None
    #: Change-feed settings: which changes to read, where to start, and which
    #: partition-key range to search. This is not SQL.
    change_feed: Optional[Mapping[str, Any]] = None
    #: Partition-key restrictions for retained item queries, including whether
    #: multiple partitions may be searched.
    query_scope: Optional[QueryScope] = None

    #: SQL and parameters already converted to JSON bytes for reuse across pages.
    #: For SQL requests, these bytes take precedence over query and parameters.
    query_body: Optional[bytes] = None
    read_many_items: tuple[ReadManyItem, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.settings, RequestSettings):
            raise TypeError("PreparedPageRequest requires typed RequestSettings")
        for name in ("op", "container_link"):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"PreparedPageRequest.{name} must be a string")
        for name in ("query", "continuation"):
            value = getattr(self, name)
            if value is not None and not isinstance(value, str):
                raise TypeError(f"PreparedPageRequest.{name} must be a string or None")
        # Only an exact int is accepted; bool and int subclasses are rejected.
        # pylint: disable-next=unidiomatic-typecheck
        if self.max_item_count is not None and type(self.max_item_count) is not int:
            raise TypeError("PreparedPageRequest.max_item_count must be an integer or None")
        if not isinstance(self.parameters, (tuple, list)):
            raise TypeError("PreparedPageRequest.parameters must be a list or tuple")
        if self.change_feed is not None and not isinstance(self.change_feed, Mapping):
            raise TypeError("PreparedPageRequest.change_feed must be a mapping or None")
        if not isinstance(self.partition_key, BindingPartitionKey):
            raise TypeError("PreparedPageRequest requires a typed BindingPartitionKey")
        if self.query_body is not None and not isinstance(self.query_body, bytes):
            raise TypeError("PreparedPageRequest.query_body must be immutable bytes")
        if self.query_scope is not None and not isinstance(
            self.query_scope, QueryScope
        ):
            raise TypeError("PreparedPageRequest requires a typed QueryScope")
        if not isinstance(self.read_many_items, tuple) or any(
            not isinstance(item, ReadManyItem) for item in self.read_many_items
        ):
            raise TypeError("PreparedPageRequest.read_many_items must be a tuple of ReadManyItem")
        object.__setattr__(self, "headers", freeze_headers(self.headers))
        object.__setattr__(self, "parameters", freeze_json(self.parameters))
        object.__setattr__(self, "change_feed", freeze_json(self.change_feed))


@dataclass(frozen=True)
class BackendPage:
    """A page's response bytes and the information needed to continue iteration."""

    #: HTTP status code for the page fetch.
    status_code: int

    #: Continuation token returned in ``x-ms-continuation``. A retained item query
    #: may have more results without a resumable token; use its ``has_more`` value.
    continuation: Optional[str] = None

    #: Cosmos sub-status code (``x-ms-substatus``); ``0`` if absent.
    sub_status: int = 0

    #: Response headers returned for this page. Some service headers may not
    #: be included.
    headers: Optional[CaseInsensitiveDict] = None

    #: Raw response body bytes. The response parser turns this into the result
    #: type for the resource, and turns failures into errors.
    body: bytes = b""

    #: Request diagnostics, exposed by response helpers as header text.
    diagnostics: Any = None
    #: Retained item queries can have more results without a continuation token.
    #: None means this field does not decide completion for this page path.
    has_more: Optional[bool] = None
    continuation_supported: bool = True


#: The reply shapes that are implemented.
BackendReply = Union[BackendResponse, BackendPage]
