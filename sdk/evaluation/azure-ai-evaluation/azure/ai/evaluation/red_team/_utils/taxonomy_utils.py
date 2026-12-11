# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
"""Validation and normalization helpers for evaluation taxonomies."""

import json
import math
from typing import Any, Dict, FrozenSet, List, Optional, Set, Tuple, Union

from .._attack_objective_generator import RiskCategory

# Initially limited to the documented managed ProhibitedActions use case.
SUPPORTED_EVALUATION_TAXONOMY_CATEGORIES: FrozenSet[RiskCategory] = frozenset({RiskCategory.ProhibitedActions})


def _to_plain_utf8_str(value: str, *, field: str) -> str:
    """Convert *value* (including ``str`` subclasses) to a plain UTF-8-encodable ``str``.

    Uses ``str.__str__`` directly so overridden ``__str__`` methods (such as
    ``Enum.__str__`` on ``(str, Enum)`` subclasses or untrusted subclasses) are
    never invoked, preserving parity with ``json.dumps`` and preventing input
    disclosure in exception paths.
    """
    plain = value if type(value) is str else str.__str__(value)
    try:
        plain.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError(f"{field} must contain valid UTF-8 text without lone surrogates.") from None
    return plain


def _copy_and_validate_json_value(value: Any, *, field: str, active_ids: Set[int]) -> Any:
    """Validate that *value* uses only JSON-native types and return a defensive copy.

    Error messages intentionally include only *field* and a static reason so that
    taxonomy keys or contents are never exposed in diagnostics.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, int):
        return value if type(value) is int else int.__int__(value)
    if isinstance(value, float):
        plain_float = value if type(value) is float else float.__float__(value)
        if not math.isfinite(plain_float):
            raise ValueError(f"{field} must not contain non-finite JSON numbers.")
        return plain_float
    if isinstance(value, str):
        return _to_plain_utf8_str(value, field=field)

    if isinstance(value, list):
        obj_id = id(value)
        if obj_id in active_ids:
            raise ValueError(f"{field} must not contain circular references.")
        active_ids.add(obj_id)
        try:
            return [_copy_and_validate_json_value(item, field=field, active_ids=active_ids) for item in value]
        finally:
            active_ids.remove(obj_id)

    if isinstance(value, dict):
        obj_id = id(value)
        if obj_id in active_ids:
            raise ValueError(f"{field} must not contain circular references.")
        active_ids.add(obj_id)
        try:
            copied: Dict[str, Any] = {}
            for key, item in value.items():
                if not isinstance(key, str):
                    raise ValueError(f"{field} must contain only string object keys.")
                plain_key = _to_plain_utf8_str(key, field=field)
                if plain_key in copied:
                    raise ValueError(f"{field} must not contain duplicate JSON object keys.")
                copied[plain_key] = _copy_and_validate_json_value(item, field=field, active_ids=active_ids)
            return copied
        finally:
            active_ids.remove(obj_id)

    raise ValueError(f"{field} contains a value that is not JSON-serializable.")


def normalize_taxonomy_payload(raw_value: Any, *, field: str) -> str:
    """Validate a single taxonomy payload and normalize it to compact JSON text.

    Accepts either a non-empty JSON object (``dict``) or a serialized JSON object
    string (``str``). Returns a canonical JSON object string backed by a defensive
    copy so subsequent caller mutations cannot alter scoring requests.

    :param raw_value: Taxonomy mapping or serialized JSON object text.
    :type raw_value: Any
    :param field: Safe field location label used in validation errors.
    :type field: str
    :return: Canonical serialized JSON object string.
    :rtype: str
    :raises ValueError: If *raw_value* is empty, malformed, non-object, or not JSON-serializable.
    """
    if isinstance(raw_value, str):
        plain_raw = _to_plain_utf8_str(raw_value, field=field)
        if not plain_raw.strip():
            raise ValueError(f"{field} must be a non-empty JSON object string.")

        def _reject_non_finite_constant(_constant: str) -> Any:
            raise ValueError(f"{field} must not contain non-finite JSON numbers.")

        def _reject_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
            obj: Dict[str, Any] = {}
            for key, item in pairs:
                if key in obj:
                    raise ValueError(f"{field} must not contain duplicate JSON object keys.")
                obj[key] = item
            return obj

        try:
            parsed = json.loads(
                plain_raw,
                parse_constant=_reject_non_finite_constant,
                object_pairs_hook=_reject_duplicate_keys,
            )
        except json.JSONDecodeError:
            raise ValueError(f"{field} must be valid JSON object text.") from None
        except RecursionError:
            raise ValueError(f"{field} exceeds maximum JSON nesting depth.") from None

        if not isinstance(parsed, dict) or not parsed:
            raise ValueError(f"{field} must decode to a non-empty JSON object.")

        serialized = json.dumps(parsed, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        return _to_plain_utf8_str(serialized, field=field)

    if isinstance(raw_value, dict):
        if not raw_value:
            raise ValueError(f"{field} must be a non-empty JSON object.")
        try:
            clean_copy = _copy_and_validate_json_value(raw_value, field=field, active_ids=set())
        except RecursionError:
            raise ValueError(f"{field} exceeds maximum JSON nesting depth.") from None
        try:
            serialized = json.dumps(clean_copy, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError):
            raise ValueError(f"{field} must be JSON-serializable.") from None
        return _to_plain_utf8_str(serialized, field=field)

    raise ValueError(f"{field} must be a non-empty JSON object or serialized JSON object string.")


def normalize_evaluation_taxonomies(
    evaluation_taxonomies: Optional[Dict[RiskCategory, Union[Dict[str, Any], str]]],
    *,
    taxonomy_risk_categories: Any = None,
    use_legacy_endpoint: bool = False,
) -> Dict[RiskCategory, str]:
    """Validate and normalize ``evaluation_taxonomies`` for red team scoring.

    Validates all entries before scan I/O begins, rejects concurrent use with the
    legacy ``taxonomy_risk_categories`` option or ``_use_legacy_endpoint=True``,
    and returns a defensive mapping from supported ``RiskCategory`` keys to
    canonical JSON object strings.

    :param evaluation_taxonomies: Optional mapping of supported risk categories to taxonomies.
    :type evaluation_taxonomies: Optional[Dict[RiskCategory, Union[Dict[str, Any], str]]]
    :param taxonomy_risk_categories: Optional legacy taxonomy mapping for conflict detection.
    :type taxonomy_risk_categories: Any
    :param use_legacy_endpoint: Whether the legacy annotation endpoint is selected.
    :type use_legacy_endpoint: bool
    :return: Normalized mapping of ``RiskCategory`` to serialized JSON object strings.
    :rtype: Dict[RiskCategory, str]
    :raises ValueError: On invalid, unsupported, empty, or conflicting taxonomy inputs.
    """
    if evaluation_taxonomies is not None and taxonomy_risk_categories is not None:
        raise ValueError("Cannot specify both 'evaluation_taxonomies' and 'taxonomy_risk_categories'.")

    if evaluation_taxonomies is not None and use_legacy_endpoint:
        raise ValueError("evaluation_taxonomies is not supported when _use_legacy_endpoint=True.")

    if evaluation_taxonomies is None:
        return {}

    if not isinstance(evaluation_taxonomies, dict):
        raise ValueError(
            "evaluation_taxonomies must be a non-empty dictionary mapping supported "
            "RiskCategory instances to JSON objects or JSON object strings."
        )

    if not evaluation_taxonomies:
        raise ValueError("evaluation_taxonomies must not be empty when provided.")

    normalized: Dict[RiskCategory, str] = {}
    supported_str = ", ".join(sorted(category.value for category in SUPPORTED_EVALUATION_TAXONOMY_CATEGORIES))

    for key, raw_value in evaluation_taxonomies.items():
        if not isinstance(key, RiskCategory):
            raise ValueError(f"evaluation_taxonomies keys must be RiskCategory instances; got {type(key).__name__}.")
        if key not in SUPPORTED_EVALUATION_TAXONOMY_CATEGORIES:
            raise ValueError(
                f"evaluation_taxonomies[{key.value!r}] is not supported; "
                f"supported risk categories: {supported_str}."
            )
        field = f"evaluation_taxonomies[{key.value!r}]"
        normalized[key] = normalize_taxonomy_payload(raw_value, field=field)

    return normalized
