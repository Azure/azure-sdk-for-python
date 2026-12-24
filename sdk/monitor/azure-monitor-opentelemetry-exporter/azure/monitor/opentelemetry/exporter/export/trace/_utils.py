# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

from typing import no_type_check, Optional, Tuple
from urllib.parse import urlparse
import math

from opentelemetry.semconv.attributes import (
    client_attributes,
    db_attributes,
    network_attributes,
    rpc_attributes,
    server_attributes,
    url_attributes,
    user_agent_attributes,
)

from opentelemetry.semconv._incubating.attributes import (
    messaging_attributes,
    server_attributes as server_attributes_incubating,
)
from opentelemetry.context import Context
from opentelemetry.trace import get_current_span
from opentelemetry.sdk.trace.sampling import (
    Decision,
    SamplingResult,
    _get_parent_trace_state,
)
from opentelemetry.semconv.trace import DbSystemValues
from opentelemetry.util.types import Attributes

from azure.monitor.opentelemetry.exporter._constants import _SAMPLE_RATE_KEY

from azure.monitor.opentelemetry.exporter._constants import (
    _SAMPLING_HASH,
    _INT32_MAX,
    _INT32_MIN,
)


# pylint:disable=too-many-return-statements
def _get_default_port_db(db_system: str) -> int:
    if db_system == db_attributes.DbSystemNameValues.POSTGRESQL.value:
        return 5432
    if db_system == DbSystemValues.CASSANDRA.value:
        return 9042
    if db_system in (db_attributes.DbSystemNameValues.MARIADB.value, db_attributes.DbSystemNameValues.MYSQL.value):
        return 3306
    if db_system in (DbSystemValues.MSSQL.value, db_attributes.DbSystemNameValues.MICROSOFT_SQL_SERVER.value):
        return 1433
    # TODO: Add in memcached
    if db_system == "memcached":
        return 11211
    if db_system in (DbSystemValues.DB2.value, "ibm.db2"):
        return 50000
    if db_system in (DbSystemValues.ORACLE.value, "oracle.db"):
        return 1521
    if db_system in (DbSystemValues.H2.value, "h2database"):
        return 8082
    if db_system == DbSystemValues.DERBY.value:
        return 1527
    if db_system == DbSystemValues.REDIS.value:
        return 6379
    return 0


def _get_default_port_http(attributes: Attributes) -> int:
    scheme = _get_http_scheme(attributes)
    if scheme == "http":
        return 80
    if scheme == "https":
        return 443
    return 0


def _is_sql_db(db_system: str) -> bool:
    return db_system in (
        DbSystemValues.DB2.value,
        "ibm.db2",
        DbSystemValues.DERBY.value,
        db_attributes.DbSystemNameValues.MARIADB.value,
        DbSystemValues.MSSQL.value,
        db_attributes.DbSystemNameValues.MICROSOFT_SQL_SERVER.value,
        DbSystemValues.ORACLE.value,
        "oracle.db",
        DbSystemValues.SQLITE.value,
        DbSystemValues.OTHER_SQL.value,
        # spell-checker:ignore HSQLDB
        DbSystemValues.HSQLDB.value,
        DbSystemValues.H2.value,
        "h2database",
    )


def _get_azure_sdk_target_source(attributes: Attributes) -> Optional[str]:
    # Currently logic only works for ServiceBus and EventHub
    if attributes:
        # New semconv attributes: https://github.com/Azure/azure-sdk-for-python/pull/29203
        peer_address = (
            attributes.get(server_attributes.SERVER_ADDRESS)
            or attributes.get("net.peer.name")
            or attributes.get("peer.address")
        )
        destination = attributes.get(messaging_attributes.MESSAGING_DESTINATION_NAME) or attributes.get(
            "message_bus.destination"
        )
        if peer_address and destination:
            return str(peer_address) + "/" + str(destination)
    return None


def _get_http_scheme(attributes: Attributes) -> Optional[str]:
    if attributes:
        scheme = attributes.get(url_attributes.URL_SCHEME) or attributes.get("http.scheme")
        if scheme:
            return str(scheme)
    return None


# Dependency


@no_type_check
def _get_url_for_http_dependency(attributes: Attributes) -> Optional[str]:
    url = ""
    if attributes:
        # Stable sem conv only supports populating url from `url.full`
        if url_attributes.URL_FULL in attributes:
            return attributes[url_attributes.URL_FULL]
        if "http.url" in attributes:
            return attributes["http.url"]
        # Scheme
        scheme = _get_http_scheme(attributes)
        if scheme and "http.target" in attributes:
            http_target = attributes["http.target"]
            if "http.host" in attributes:
                url = "{}://{}{}".format(
                    str(scheme),
                    attributes["http.host"],
                    http_target,
                )
            elif "net.peer.port" in attributes:
                peer_port = attributes["net.peer.port"]
                if "net.peer.name" in attributes:
                    peer_name = attributes["net.peer.name"]
                    url = "{}://{}:{}{}".format(
                        scheme,
                        peer_name,
                        peer_port,
                        http_target,
                    )
                elif "net.peer.ip" in attributes:
                    peer_ip = attributes["net.peer.ip"]
                    url = "{}://{}:{}{}".format(
                        scheme,
                        peer_ip,
                        peer_port,
                        http_target,
                    )
    return url


@no_type_check
def _get_target_for_dependency_from_peer(attributes: Attributes) -> Optional[str]:
    target = ""
    if attributes:
        service = attributes.get(server_attributes_incubating.SERVER_SERVICE_NAME) or attributes.get("peer.service")
        if service:
            target = service
        else:
            target = (
                attributes.get(server_attributes.SERVER_ADDRESS)
                or attributes.get(network_attributes.NETWORK_PEER_ADDRESS)
                or attributes.get("net.peer.name")
                or attributes.get("net.peer.ip")
                or ""
            )
            port = (
                attributes.get(server_attributes.SERVER_PORT)
                or attributes.get(network_attributes.NETWORK_PEER_PORT)
                or attributes.get("net.peer.port")
            )
            if port:
                # TODO: check default port for rpc
                # This logic assumes default ports never conflict across dependency types
                # Honor both the new stable `db.system.name` and the deprecated `db.system`.
                db_system_for_port = attributes.get(db_attributes.DB_SYSTEM_NAME) or attributes.get("db.system")
                if port != _get_default_port_http(attributes) and port != _get_default_port_db(str(db_system_for_port)):
                    target = "{}:{}".format(target, port)
    return target


@no_type_check
def _get_target_and_path_for_http_dependency(
    attributes: Attributes,
    url: Optional[str] = "",  # Usually populated by _get_url_for_http_dependency()
) -> Tuple[Optional[str], str]:
    parsed_url = None
    target = ""
    path = "/"
    default_port = _get_default_port_http(attributes)
    # Find path from url
    if not url:
        url = _get_url_for_http_dependency(attributes)
    try:
        parsed_url = urlparse(url)
        if parsed_url.path:
            path = parsed_url.path
    except Exception:  # pylint: disable=broad-except
        pass
    # Derive target
    if attributes:
        # Target from server.*
        if server_attributes.SERVER_ADDRESS in attributes:
            target = attributes[server_attributes.SERVER_ADDRESS]
            server_port = attributes.get(server_attributes.SERVER_PORT)
            # if not default port, include port in target
            if server_port and server_port != default_port:
                target = "{}:{}".format(target, server_port)
        # Target from peer.service
        elif server_attributes_incubating.SERVER_SERVICE_NAME in attributes or "peer.service" in attributes:
            target = attributes.get(server_attributes_incubating.SERVER_SERVICE_NAME) or attributes.get("peer.service")
        # Target from http.host
        elif "http.host" in attributes:
            host = attributes["http.host"]
            try:
                # urlparse insists on absolute URLs starting with "//"
                # This logic assumes host does not include a "//"
                host_name = urlparse("//" + str(host))
                # Ignore port from target if default port
                if host_name.port == default_port:
                    target = host_name.hostname
                else:
                    # Else include the whole host as the target
                    target = str(host)
            except Exception:  # pylint: disable=broad-except
                pass
        elif parsed_url:
            # Target from httpUrl
            if parsed_url.port and parsed_url.port == default_port:
                if parsed_url.hostname:
                    target = parsed_url.hostname
            elif parsed_url.netloc:
                target = parsed_url.netloc
        if not target:
            # Get target from peer.* attributes that are NOT peer.service
            target = _get_target_for_dependency_from_peer(attributes)
    return (target, path)


@no_type_check
def _get_target_for_db_dependency(
    target: Optional[str],
    db_system: Optional[str],
    attributes: Attributes,
) -> Optional[str]:
    if attributes:
        if not target:
            server_address = attributes.get(server_attributes.SERVER_ADDRESS)
            if server_address:
                target = str(server_address)
                server_port = attributes.get(server_attributes.SERVER_PORT)
                if server_port and server_port != _get_default_port_db(str(db_system)):
                    target = "{}:{}".format(target, server_port)
        # Prefer new stable `db.namespace`, fall back to deprecated `db.name`.
        db_name = attributes.get(db_attributes.DB_NAMESPACE) or attributes.get("db.name")
        if db_name:
            if not target:
                target = str(db_name)
            else:
                target = "{}|{}".format(target, db_name)
        elif not target:
            target = db_system
    return target


@no_type_check
def _get_target_for_messaging_dependency(target: Optional[str], attributes: Attributes) -> Optional[str]:
    if attributes:
        if not target:
            destination = attributes.get(messaging_attributes.MESSAGING_DESTINATION_NAME) or attributes.get(
                "messaging.destination"
            )
            system = attributes.get(messaging_attributes.MESSAGING_SYSTEM_NAME) or attributes.get("messaging.system")
            if destination:
                target = str(destination)
            elif system:
                target = str(system)
    return target


@no_type_check
def _get_target_for_rpc_dependency(target: Optional[str], attributes: Attributes) -> Optional[str]:
    if attributes:
        if not target:
            system = attributes.get(rpc_attributes.RPC_SYSTEM_NAME) or attributes.get("rpc.system")
            if system:
                target = str(system)
    return target


def _get_gen_ai_provider(attributes: Attributes) -> Optional[str]:
    if not attributes:
        return None
    # GenAI conventions moved out of the Python semconv package; keep the legacy key as a fallback.
    provider = attributes.get("gen_ai.provider.name") or attributes.get("gen_ai.system")
    return str(provider) if provider is not None else None


# Request


@no_type_check
def _get_location_ip(attributes: Attributes) -> Optional[str]:
    if not attributes:
        return None
    return (
        attributes.get(client_attributes.CLIENT_ADDRESS)
        or attributes.get("http.client_ip")
        or attributes.get(network_attributes.NETWORK_PEER_ADDRESS)
        or attributes.get("net.peer.ip")
    )  # We assume non-http spans don't have http related attributes


@no_type_check
def _get_user_agent(attributes: Attributes) -> Optional[str]:
    return attributes.get(user_agent_attributes.USER_AGENT_ORIGINAL) or attributes.get("http.user_agent")


@no_type_check
def _get_url_for_http_request(attributes: Attributes) -> Optional[str]:
    url = ""
    if attributes:
        # Url
        if url_attributes.URL_FULL in attributes:
            return attributes[url_attributes.URL_FULL]
        if "http.url" in attributes:
            return attributes["http.url"]
        # Scheme
        scheme = _get_http_scheme(attributes)
        # Target
        http_target = ""
        if url_attributes.URL_PATH in attributes:
            http_target = attributes.get(url_attributes.URL_PATH, "")
            if http_target and url_attributes.URL_QUERY in attributes:
                http_target = "{}?{}".format(http_target, attributes.get(url_attributes.URL_QUERY, ""))
        elif "http.target" in attributes:
            http_target = attributes.get("http.target")
        if scheme and http_target:
            # Host
            http_host = ""
            if server_attributes.SERVER_ADDRESS in attributes:
                http_host = attributes.get(server_attributes.SERVER_ADDRESS, "")
                if http_host and server_attributes.SERVER_PORT in attributes:
                    http_host = "{}:{}".format(http_host, attributes.get(server_attributes.SERVER_PORT, ""))
            elif "http.host" in attributes:
                http_host = attributes.get("http.host", "")
            if http_host:
                url = "{}://{}{}".format(
                    scheme,
                    http_host,
                    http_target,
                )
            elif "http.server_name" in attributes:
                server_name = attributes["http.server_name"]
                host_port = attributes.get("net.host.port", "")
                url = "{}://{}:{}{}".format(
                    scheme,
                    server_name,
                    host_port,
                    http_target,
                )
            elif "net.host.name" in attributes:
                host_name = attributes["net.host.name"]
                host_port = attributes.get("net.host.port", "")
                url = "{}://{}:{}{}".format(
                    scheme,
                    host_name,
                    host_port,
                    http_target,
                )
    return url


def _get_DJB2_sample_score(trace_id_hex: str) -> float:
    # This algorithm uses 32bit integers
    hash_value = _SAMPLING_HASH
    for char in trace_id_hex:
        hash_value = ((hash_value << 5) + hash_value) + ord(char)
        # Correctly emulate signed 32-bit integer overflow using two's complement
        hash_value = ((hash_value + 2**31) % 2**32) - 2**31

    if hash_value == _INT32_MIN:
        hash_value = int(_INT32_MAX)
    else:
        hash_value = abs(hash_value)

    # divide by _INT32_MAX for value between 0 and 1 for sampling score
    return float(hash_value) / _INT32_MAX


def _round_down_to_nearest(sampling_percentage: float) -> float:
    if sampling_percentage == 0:
        return 0
    # Handle extremely small percentages that would cause overflow
    if sampling_percentage <= _INT32_MIN:  # Extremely small threshold
        return 0.0
    item_count = 100.0 / sampling_percentage
    # Handle case where item_count is infinity or too large for math.ceil
    if not math.isfinite(item_count) or item_count >= _INT32_MAX:
        return 0.0
    return 100.0 / math.ceil(item_count)


def parent_context_sampling(
    parent_context: Optional[Context], attributes: Attributes = None
) -> Optional["SamplingResult"]:
    parent_span = get_current_span(parent_context)
    parent_span_context = parent_span.get_span_context()
    if parent_span_context.is_valid and not parent_span_context.is_remote:
        if not parent_span_context.trace_flags.sampled:
            # Parent was dropped, drop this child too.
            new_attributes = {} if attributes is None else dict(attributes)
            new_attributes[_SAMPLE_RATE_KEY] = 0.0
            return SamplingResult(
                Decision.DROP,
                new_attributes,
                _get_parent_trace_state(parent_context),
            )

        parent_attributes = getattr(parent_span, "attributes", {}) or {}
        parent_sample_rate = parent_attributes.get(_SAMPLE_RATE_KEY)
        if parent_sample_rate is not None:
            # Honor the parent's sampling rate when it was rate limited.
            new_attributes = {} if attributes is None else dict(attributes)
            new_attributes[_SAMPLE_RATE_KEY] = parent_sample_rate
            return SamplingResult(
                Decision.RECORD_AND_SAMPLE,
                new_attributes,
                _get_parent_trace_state(parent_context),
            )

        # A missing rate attribute represents a parent sampled at 100%.
        # Do not rate limit a child of a sampled local parent or mutate its attributes.
        return SamplingResult(
            Decision.RECORD_AND_SAMPLE,
            attributes,
            _get_parent_trace_state(parent_context),
        )
    return None
