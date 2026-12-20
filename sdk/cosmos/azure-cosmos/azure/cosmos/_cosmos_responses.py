# The MIT License (MIT)
# Copyright (c) 2024 Microsoft Corporation

import math
from typing import Any, Iterable, Mapping, Optional

from azure.core.async_paging import AsyncItemPaged
from azure.core.paging import ItemPaged
from azure.core.utils import CaseInsensitiveDict

from .diagnostics import _DiagnosticsMixin


class _RequestCharge:
    """Report a total only if every contributing response supplied a charge."""

    def __init__(self) -> None:
        self._total: Optional[float] = None
        self._complete = True

    def add(self, headers: Mapping[str, Any]) -> None:
        charge = headers.get("x-ms-request-charge")
        if charge is None:
            self._complete = False
            return
        self._total = (self._total or 0) + float(charge)
        if not math.isfinite(self._total):
            raise ValueError("The service returned a non-finite request charge.")

    def apply(self, headers: CaseInsensitiveDict) -> None:
        if self._complete and self._total is not None:
            headers["x-ms-request-charge"] = str(self._total)
        else:
            headers.pop("x-ms-request-charge", None)


class CosmosItemPaged(ItemPaged[dict[str, Any]], _DiagnosticsMixin):
    """An item pager that also provides the response headers from the most recent page."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        popped = kwargs.pop('response_headers', None)
        self._response_headers: CaseInsensitiveDict = popped if popped is not None else CaseInsensitiveDict()
        super().__init__(*args, **kwargs)

    def get_response_headers(self) -> CaseInsensitiveDict:
        """Returns a copy of the response headers from the most recent page fetch.

        :return: Response headers from the last page, or empty dict if no pages have been fetched
        :rtype: ~azure.core.utils.CaseInsensitiveDict
        """
        return self._response_headers.copy()


class CosmosAsyncItemPaged(AsyncItemPaged[dict[str, Any]], _DiagnosticsMixin):
    """An async item pager that also provides the response headers from the most recent page."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        popped = kwargs.pop('response_headers', None)
        self._response_headers: CaseInsensitiveDict = popped if popped is not None else CaseInsensitiveDict()
        super().__init__(*args, **kwargs)

    def get_response_headers(self) -> CaseInsensitiveDict:
        """Returns a copy of the response headers from the most recent page fetch.

        :return: Response headers from the last page, or empty dict if no pages have been fetched
        :rtype: ~azure.core.utils.CaseInsensitiveDict
        """
        return self._response_headers.copy()


class CosmosDict(dict[str, Any], _DiagnosticsMixin):
    def __init__(self, original_dict: Optional[Mapping[str, Any]], /, *, response_headers: CaseInsensitiveDict,
                 patch_tracking_id: Optional[str] = None) -> None:
        if original_dict is None:
            original_dict = {}
        super().__init__(original_dict)
        self._response_headers = response_headers
        self._patch_tracking_id = patch_tracking_id

    @property
    def patch_tracking_id(self) -> Optional[str]:
        return self._patch_tracking_id

    def get_response_headers(self) -> CaseInsensitiveDict:
        """Returns a copy of the response headers associated to this response

        :return: Dict of response headers
        :rtype: ~azure.core.CaseInsensitiveDict
        """
        return self._response_headers.copy()


class CosmosList(list[dict[str, Any]], _DiagnosticsMixin):
    def __init__(self, original_list: Optional[Iterable[dict[str, Any]]], /, *,
                 response_headers: CaseInsensitiveDict) -> None:
        if original_list is None:
            original_list = []
        super().__init__(original_list)
        self._response_headers = response_headers

    def get_response_headers(self) -> CaseInsensitiveDict:
        """Returns a copy of the response headers associated to this response

        :return: Dict of response headers
        :rtype: ~azure.core.CaseInsensitiveDict
        """
        return self._response_headers.copy()
