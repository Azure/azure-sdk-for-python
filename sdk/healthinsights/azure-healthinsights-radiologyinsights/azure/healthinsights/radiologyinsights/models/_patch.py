# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
"""Customize generated code here.

Follow our quickstart for examples: https://aka.ms/azsdk/python/dpcodegen/python/customize
"""

from enum import Enum
from typing import List

from azure.core import CaseInsensitiveEnumMeta


# These public enums shipped in 1.1.0 but are no longer reachable from the service operations.
class ContactPointSystem(str, Enum, metaclass=CaseInsensitiveEnumMeta):
    """Contact Point System.

    See https://www.hl7.org/fhir/R4/valueset-contact-point-system.html.
    """

    PHONE = "phone"
    FAX = "fax"
    EMAIL = "email"
    PAGER = "pager"
    URL = "url"
    SMS = "sms"
    OTHER = "other"


class ContactPointUse(str, Enum, metaclass=CaseInsensitiveEnumMeta):
    """Contact Point Use.

    See http://hl7.org/fhir/ValueSet/contact-point-use.
    """

    HOME = "home"
    WORK = "work"
    TEMP = "temp"
    OLD = "old"
    MOBILE = "mobile"


class ResearchStudyStatusCodeType(str, Enum, metaclass=CaseInsensitiveEnumMeta):
    """Research Study Status.

    See https://www.hl7.org/fhir/R4/codesystem-research-study-status.html.
    """

    ACTIVE = "active"
    ADMINISTRATIVELY_COMPLETED = "administratively-completed"
    APPROVED = "approved"
    CLOSED_TO_ACCRUAL = "closed-to-accrual"
    CLOSED_TO_ACCRUAL_AND_INTERVENTION = "closed-to-accrual-and-intervention"
    COMPLETED = "completed"
    DISAPPROVED = "disapproved"
    IN_REVIEW = "in-review"
    TEMPORARILY_CLOSED_TO_ACCRUAL = "temporarily-closed-to-accrual"
    TEMPORARILY_CLOSED_TO_ACCRUAL_AND_INTERVENTION = "temporarily-closed-to-accrual-and-intervention"
    WITHDRAWN = "withdrawn"


__all__: List[str] = ["ContactPointSystem", "ContactPointUse", "ResearchStudyStatusCodeType"]


def patch_sdk():
    """Do not remove from this file.

    `patch_sdk` is a last resort escape hatch that allows you to do customizations
    you can't accomplish using the techniques described in
    https://aka.ms/azsdk/python/dpcodegen/python/customize
    """
