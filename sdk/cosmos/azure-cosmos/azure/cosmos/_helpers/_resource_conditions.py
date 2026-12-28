# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Check If-Match and If-None-Match conditions before a call sends any request.

A condition asks the service to run a call only if the resource's ETag
matches, or does not match, a given value. The SDK accepts a condition only on
operations where the service checks it. Anywhere else the condition would be
silently ignored, so it is rejected with ``TypeError`` instead.

A condition can be given in several ways, and all of them are checked:

* ``etag`` with ``match_condition``
* the ``if_match`` or ``if_none_match`` keyword
* ``access_condition``, or ``accessCondition`` in ``request_options`` or ``feed_options``
* an ``If-Match`` or ``If-None-Match`` header in ``initial_headers``, or in the
  ``initialHeaders`` of either options dictionary
* an ``If-Match`` or ``If-None-Match`` key in either options dictionary

Header names match regardless of case. The same condition given more than once
is accepted only when every copy has the same value, and that value must be
a string that is not empty. After the check, the condition is passed on in one form only, so the
value that was checked is the value the request uses.
"""

from __future__ import annotations

import functools
import inspect
import time
from typing import Any, Callable, Mapping, TypeVar

from azure.core import MatchConditions

from .._base import _get_match_headers as get_match_headers
from ._arguments import call_options


def _apply_access_condition(
    value: Any, headers: dict[str, str], groups: dict[str, dict[str, Any]],
) -> None:
    """Apply a typed condition after validating its shape.

    :param Any value: Access-condition mapping, or None to leave settings unchanged.
    :param dict[str, str] headers: Headers from which the overridden condition is removed.
    :param dict[str, dict[str, Any]] groups: Typed setting groups receiving the item condition.
    :return: None.
    :rtype: None
    """
    if value is None:
        return
    if not isinstance(value, Mapping):
        raise TypeError("accessCondition must be a dictionary with 'type' and 'condition'.")
    if value.get("type") not in ("IfMatch", "IfNoneMatch"):
        raise ValueError("accessCondition requires type IfMatch or IfNoneMatch")
    name = "if_match" if value["type"] == "IfMatch" else "if_none_match"
    if not isinstance(value.get("condition"), str):
        raise TypeError("accessCondition requires a string condition")
    groups["item"][name] = value["condition"]
    headers.pop(name.replace("_", "-"), None)


IF_MATCH = "If-Match"
IF_NONE_MATCH = "If-None-Match"

_HEADER_KINDS = {"if-match": IF_MATCH, "if-none-match": IF_NONE_MATCH}
_SETTING_KINDS = {"if_match": IF_MATCH, "if_none_match": IF_NONE_MATCH}

_Func = TypeVar("_Func", bound=Callable[..., Any])


Found = dict[str, list[tuple[str, str]]]


def _add(found: Found, kind: str, value: Any, source: str) -> None:
    """Record one condition value and where the caller gave it.

    :param Found found: Conditions collected so far: (value, source) pairs by header name.
    :param str kind: ``IF_MATCH`` or ``IF_NONE_MATCH``.
    :param Any value: The condition value. Its type is checked later, once the call is
        known to support the condition.
    :param str source: How the caller gave the value, for error messages.
    :return: None.
    :rtype: None
    """
    found[kind].append((value, source))


def _add_headers(found: Found, headers: Any, where: str, noun: str) -> None:
    """Add the conditions found among the headers. Anything that is not a mapping is skipped.

    :param Found found: Conditions collected so far: (value, source) pairs by header name.
    :param Any headers: Customer headers, or any other value.
    :param str where: Where the headers came from, for error messages.
    :param str noun: "header" or "key", for error messages.
    :return: None.
    :rtype: None
    """
    if not isinstance(headers, Mapping):
        return
    for name, value in headers.items():
        kind = _HEADER_KINDS.get(name.lower()) if isinstance(name, str) else None
        if kind is not None and value is not None:
            _add(found, kind, value, f"the '{name}' {noun} in {where}")


def _add_access_condition(found: Found, value: Any, source: str, validate: bool) -> None:
    """Add the condition from an ``accessCondition`` value.

    :param Found found: Conditions collected so far: (value, source) pairs by header name.
    :param Any value: The ``accessCondition`` value, or None.
    :param str source: How the caller gave the value, for error messages.
    :param bool validate: Raise for a malformed value. When False, a malformed value is
        skipped so the operation can report it with its own error.
    :return: None.
    :rtype: None
    :raises TypeError: The value is not a dictionary with a string condition.
    :raises ValueError: The condition type is not IfMatch or IfNoneMatch.
    """
    if not validate:
        if isinstance(value, Mapping) and value.get("type") in ("IfMatch", "IfNoneMatch"):
            kind = IF_MATCH if value["type"] == "IfMatch" else IF_NONE_MATCH
            _add(found, kind, value.get("condition"), source)
        return
    groups: dict[str, dict[str, Any]] = {"item": {}}
    _apply_access_condition(value, {}, groups)
    for setting, condition in groups["item"].items():
        _add(found, _SETTING_KINDS[setting], condition, source)


def collect_conditions(kwargs: Mapping[str, Any], *, translate: bool = True) -> Found:
    """Return every If-Match and If-None-Match value given to a call, with where it was given.

    The call's keywords and options are read but never changed.

    :param Mapping[str, Any] kwargs: The call's keywords.
    :keyword bool translate: Turn ``etag`` and ``match_condition`` into a condition and check that
        they are used together, and check that each access condition is well formed. When False,
        setting ``etag`` or ``match_condition`` counts as a condition without checking how it is
        formed, and a malformed access condition is left for the operation to report.
    :return: (value, source) pairs by header name, in the order found.
    :rtype: dict[str, list[tuple[str, str]]]
    :raises TypeError: ``etag`` is not a string, an access condition is not a dictionary
        with a string condition, or the match condition is not a ``MatchConditions`` value.
    :raises ValueError: ``etag`` and ``match_condition`` are not given together where required.
    """
    found: Found = {IF_MATCH: [], IF_NONE_MATCH: []}
    named = {name: kwargs[name] for name in ("etag", "match_condition") if kwargs.get(name) is not None}
    source = " and ".join(f"'{name}'" for name in named)
    if named and translate:
        if "etag" in named and not isinstance(named["etag"], str):
            raise TypeError(f"'etag' must be a string, not {type(named['etag']).__name__}.")
        if_match, if_none_match = get_match_headers(dict(named))
        if if_match is not None:
            _add(found, IF_MATCH, if_match, source)
        if if_none_match is not None:
            _add(found, IF_NONE_MATCH, if_none_match, source)
    elif named:
        none_match = named.get("match_condition") in (MatchConditions.IfModified, MatchConditions.IfMissing)
        _add(found, IF_NONE_MATCH if none_match else IF_MATCH, named.get("etag", ""), source)
    for setting, kind in _SETTING_KINDS.items():
        if kwargs.get(setting) is not None:
            _add(found, kind, kwargs[setting], f"'{setting}'")
    _add_access_condition(found, kwargs.get("access_condition"), "'access_condition'", translate)
    _add_headers(found, kwargs.get("initial_headers"), "initial_headers", "header")
    for name in ("request_options", "feed_options"):
        options = kwargs.get(name)
        if not isinstance(options, Mapping):
            continue
        _add_access_condition(found, options.get("accessCondition"), f"'accessCondition' in {name}", translate)
        _add_headers(found, options.get("initialHeaders"), f"{name}['initialHeaders']", "header")
        _add_headers(found, options, name, "key")
    return found


def if_match_advice(operation: str) -> str:
    """Return the advice added when a write that supports only If-Match receives If-None-Match.

    :param str operation: Public method name, such as ``delete_database``.
    :return: How to make the write conditional.
    :rtype: str
    """
    if operation == "upsert_item":
        # An upsert recreates a deleted item even when it has an ETag, so suggest replace_item instead.
        return (
            "To update only the version you read, use replace_item() and pass etag with "
            "MatchConditions.IfNotModified. To create the item only if it does not exist, use create_item()."
        )
    verb, resource = operation.split("_")
    return f"To {verb} only if the {resource} ETag still matches, pass etag with MatchConditions.IfNotModified."


def _sources(pairs: list[tuple[str, str]]) -> str:
    """Join the distinct sources of some condition values, in the order given.

    :param list[tuple[str, str]] pairs: (value, source) pairs.
    :return: The sources, joined with "and".
    :rtype: str
    """
    return " and ".join(dict.fromkeys(source for _, source in pairs))


def check_conditions_for_call(
    operation: str, kwargs: Mapping[str, Any], supported: tuple[str, ...], hint: str = ""
) -> Found:
    """Raise when a call's conditions cannot be used together, are not supported, or are empty.

    :param str operation: Public method name used in the error.
    :param Mapping[str, Any] kwargs: The call's keywords.
    :param tuple[str, ...] supported: Conditions the operation supports: ``IF_MATCH``, ``IF_NONE_MATCH`` or neither.
    :param str hint: Extra guidance added to the error for an unsupported condition.
    :return: (value, source) pairs by header name, in the order found.
    :rtype: dict[str, list[tuple[str, str]]]
    :raises TypeError: A condition value is not a string, both conditions are given, one
        condition has different values, or a condition is not supported by the operation.
    :raises ValueError: ``etag`` and ``match_condition`` are not given together where required,
        or the condition is empty.
    """
    found = collect_conditions(kwargs, translate=bool(supported))
    given = [kind for kind in (IF_MATCH, IF_NONE_MATCH) if found[kind]]
    if not given:
        return found
    if len(given) == 2:
        raise TypeError(
            f"{operation}() cannot use If-Match and If-None-Match together; give one condition. "
            f"If-Match came from {_sources(found[IF_MATCH])}; "
            f"If-None-Match came from {_sources(found[IF_NONE_MATCH])}."
        )
    kind = given[0]
    first = found[kind][0][0]
    if any(value != first for value, _ in found[kind]):
        raise TypeError(
            f"{operation}() received different {kind} values from {_sources(found[kind])}; "
            "give the condition once."
        )
    if kind == IF_NONE_MATCH and IF_MATCH in supported:
        raise TypeError(f"{operation}() does not support {kind} conditions. {if_match_advice(operation)}")
    if kind not in supported:
        message = f"{operation}() does not support {kind} conditions; remove {_sources(found[kind])}."
        raise TypeError(f"{message} {hint}" if hint else message)
    for value, source in found[kind]:
        if not isinstance(value, str):
            raise TypeError(f"{source} must be a string, not {type(value).__name__}.")
    if not first.strip():
        raise ValueError(f"{operation}() received an empty {kind} value from {_sources(found[kind])}.")
    return found


_CONDITION_KEYWORDS = ("etag", "match_condition", "if_match", "if_none_match", "access_condition")


def _drop_unset(kwargs: dict[str, Any]) -> None:
    """Remove condition keywords that are None, which means "not set".

    :param dict[str, Any] kwargs: The call's keywords, a copy made for this call.
    :return: None.
    :rtype: None
    """
    for name in _CONDITION_KEYWORDS:
        if name in kwargs and kwargs[name] is None:
            del kwargs[name]


def _without_condition_headers(headers: Any) -> Any:
    """Return a copy of the headers without If-Match or If-None-Match.

    :param Any headers: Customer headers, or any other value.
    :return: The copy, or the value unchanged when it is not a mapping.
    :rtype: Any
    """
    if not isinstance(headers, Mapping):
        return headers
    return {
        name: value for name, value in headers.items()
        if not (isinstance(name, str) and name.lower() in _HEADER_KINDS)
    }


def _keep_one_condition(kwargs: dict[str, Any], found: Found) -> None:
    """Pass the checked condition on in one form and remove every other copy.

    Different parts of the request code read different forms, and some forms
    can replace others; for example, ``initial_headers`` replaces the
    ``initialHeaders`` of the options. Keeping one form means the checked value
    is the value the request uses. ``etag`` with ``match_condition``, or the
    ``if_match`` or ``if_none_match`` keyword, is kept when given; otherwise the
    condition moves to that keyword. The options dictionaries are copied, never
    changed.

    :param dict[str, Any] kwargs: The call's keywords, a copy made for this call.
    :param Found found: The checked conditions.
    :return: None.
    :rtype: None
    """
    given = [kind for kind in (IF_MATCH, IF_NONE_MATCH) if found[kind]]
    if not given:
        return
    kind = given[0]
    keyword = "if_match" if kind == IF_MATCH else "if_none_match"
    if keyword not in kwargs and "match_condition" not in kwargs:
        kwargs[keyword] = found[kind][0][0]
    kwargs.pop("access_condition", None)
    if "initial_headers" in kwargs:
        kwargs["initial_headers"] = _without_condition_headers(kwargs["initial_headers"])
    for name in ("request_options", "feed_options"):
        options = kwargs.get(name)
        if not isinstance(options, Mapping):
            continue
        options = _without_condition_headers(options)
        options.pop("accessCondition", None)
        if "initialHeaders" in options:
            options["initialHeaders"] = _without_condition_headers(options["initialHeaders"])
        kwargs[name] = options


def _prepare_call(operation: str, kwargs: dict[str, Any], supported: tuple[str, ...], hint: str) -> None:
    """Check a call's conditions, then pass the condition on in one form.

    Condition keywords that are not set are removed first.

    :param str operation: Public method name used in the error.
    :param dict[str, Any] kwargs: The call's keywords, a copy made for this call.
    :param tuple[str, ...] supported: Conditions the operation supports.
    :param str hint: Extra guidance added to the error for an unsupported condition.
    :return: None.
    :rtype: None
    """
    found = check_conditions_for_call(operation, kwargs, supported, hint)
    _drop_unset(kwargs)
    _keep_one_condition(kwargs, found)


def resource_arguments(operation: str, *supported: str, **options: Any) -> dict[str, Any]:
    started = time.monotonic()
    arguments = call_options(**options)
    _prepare_call(operation, arguments, supported, "")
    arguments["_resource_started_at"] = started
    return arguments


def reject_item_conditions(*, hint: str = "") -> Callable[[_Func], _Func]:
    """Reject conditions without starting a management deadline on an item or feed call.

    :keyword str hint: Extra guidance added to the error for an unsupported condition.
    :return: A decorator for the method.
    :rtype: callable
    """
    def decorate(func: _Func) -> _Func:
        operation = func.__name__

        def prepare(kwargs: dict[str, Any]) -> None:
            _prepare_call(operation, kwargs, (), hint)

        if inspect.iscoroutinefunction(func):
            @functools.wraps(func)
            async def check_then_await(*args: Any, **kwargs: Any) -> Any:
                prepare(kwargs)
                return await func(*args, **kwargs)
            return check_then_await  # type: ignore[return-value]

        @functools.wraps(func)
        def check_then_call(*args: Any, **kwargs: Any) -> Any:
            prepare(kwargs)
            return func(*args, **kwargs)
        return check_then_call  # type: ignore[return-value]
    return decorate
