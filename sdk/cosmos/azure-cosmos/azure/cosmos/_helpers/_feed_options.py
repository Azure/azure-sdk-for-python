# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check options that cannot be hidden by another option dictionary."""
from collections.abc import Mapping

from azure.core import MatchConditions

from .._backend.read_consistency import validate_read_consistency_strategy
from .._backend.request_settings import reject_trigger_option, reject_unsupported_header


_UNSUPPORTED = {
    "retry_write", "read_timeout", "raw_request_hook", "raw_response_hook", "proxy_config", "proxies",
    "ssl_config", "connection_verify", "connection_cert", "transport", "network_span_namer", "user_agent",
    "user_agent_overwrite", "user_agent_use_env", "threshold_steps_ms", "retry_throttle_backoff_max",
}


def _reject_conditions(operation, kwargs, supplied):
    found = {"If-Match": [], "If-None-Match": []}

    def collect_headers(headers, source):
        if isinstance(headers, Mapping):
            for name, value in headers.items():
                if isinstance(name, str) and name.lower() in ("if-match", "if-none-match") and value is not None:
                    found[name.title()].append((value, f"'{name}' in {source}"))

    def collect_access(value, source):
        if isinstance(value, Mapping) and value.get("type") in ("IfMatch", "IfNoneMatch"):
            kind = "If-Match" if value["type"] == "IfMatch" else "If-None-Match"
            found[kind].append((value.get("condition"), source))

    named = [name for name in ("etag", "match_condition") if kwargs.get(name) is not None]
    if named:
        none_match = kwargs.get("match_condition") in (MatchConditions.IfModified, MatchConditions.IfMissing)
        found["If-None-Match" if none_match else "If-Match"].append((kwargs.get("etag"), " and ".join(named)))
    for name in ("if_match", "if_none_match"):
        if kwargs.get(name) is not None:
            found[name.replace("_", "-").title()].append((kwargs[name], name))
    collect_access(kwargs.get("access_condition"), "access_condition")
    collect_headers(kwargs.get("initial_headers"), "initial_headers")
    for name, options in supplied.items():
        collect_access(options.get("accessCondition"), f"'accessCondition' in {name}")
        collect_headers(options.get("initialHeaders"), f"{name}['initialHeaders']")
        collect_headers(options, name)
    if all(found.values()):
        raise TypeError(f"{operation}() cannot use If-Match and If-None-Match together; give one condition.")
    for kind, pairs in found.items():
        if pairs:
            sources = " and ".join(dict.fromkeys(source for _, source in pairs))
            if any(value != pairs[0][0] for value, _ in pairs[1:]):
                raise TypeError(f"{operation}() received different {kind} values from {sources}; "
                                "give the condition once.")
            raise TypeError(f"{operation}() does not support {kind} conditions; remove {sources}.")
    for name in ("etag", "match_condition", "if_match", "if_none_match", "access_condition"):
        if kwargs.get(name) is None:
            kwargs.pop(name, None)


def take_options(kwargs):
    """Remove request_options and feed_options from kwargs and return the one that applies.

    request_options wins when both are given. None means that mapping was not given, so
    feed_options still applies; an empty mapping was given, so it still wins.

    :param dict kwargs: The keyword arguments passed to the public method.
    :return: The name of the mapping that applies and the mapping, or None when neither was given.
    :rtype: tuple[str, Mapping or None]
    """
    request_options = kwargs.pop("request_options", None)
    feed_options = kwargs.pop("feed_options", None)
    if request_options is not None:
        return "request_options", request_options
    return "feed_options", feed_options


def validate_feed_options(operation, kwargs):
    supplied = {}
    for name in ("request_options", "feed_options", "options"):
        options = kwargs.get(name)
        if options is not None:
            if not isinstance(options, Mapping):
                raise TypeError(f"{operation} options must be a mapping or None.")
            supplied[name] = options
    _reject_conditions(operation, kwargs, supplied)
    for options in (kwargs, *supplied.values()):
        for name, value in options.items():
            if options is not kwargs and name in ("max_fan_out", "maxFanOut"):
                raise TypeError(f"{operation}() requires max_fan_out as a keyword argument.")
            if operation == "query_items" and name in ("enable_cross_partition_query", "enableCrossPartitionQuery"):
                raise TypeError("enable_cross_partition_query was removed; pass partition_key or feed_range "
                                "to restrict the query, or omit both to query the whole container.")
            if name in _UNSUPPORTED:
                raise TypeError(f"{operation}() does not support {name!r}.")
            if name in ("consistency_level", "consistencyLevel"):
                raise TypeError(f"{name} is not supported; use read_consistency_strategy instead.")
            reject_trigger_option(name)
            if isinstance(name, str):
                reject_unsupported_header(name)
            if name == "read_consistency_strategy":
                validate_read_consistency_strategy(value)
            if name in ("availability_strategy", "availabilityStrategy"):
                if isinstance(value, Mapping) and "threshold_steps_ms" in value:
                    raise TypeError("query_items() does not support threshold_steps_ms.")
            if name in ("headers", "initial_headers", "initialHeaders") and isinstance(value, Mapping):
                for header in value:
                    if not isinstance(header, str):
                        raise TypeError("Request header names must be strings.")
                    reject_unsupported_header(header)
    return supplied.values()
