# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Temporary pytest protocol reporting for test-probe wheels."""

import os
from collections import Counter, defaultdict

import pytest

from common import http_coverage
from config.settings import TestSettings


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_call(item):
    if not http_coverage.take_versions:
        yield
        return
    # Exclude setup and teardown, which often use a different client.
    http_coverage.collect()
    yield
    versions = http_coverage.collect()
    item.user_properties.append(("cosmos_http", ",".join(versions) or "not-observed"))


def pytest_terminal_summary(terminalreporter):
    groups = defaultdict(Counter)
    for reports in terminalreporter.stats.values():
        for report in reports:
            if getattr(report, "when", None) != "call":
                continue
            versions = dict(report.user_properties).get("cosmos_http")
            if versions:
                # Parameter values can contain account-specific data.
                groups[versions][report.nodeid.split("[", 1)[0]] += 1
    if not groups:
        return
    selector = os.environ.get("ACCOUNTSELECTOR") or os.environ.get("COSMOS_ACCOUNT_SELECTOR")
    if all(name.split("::", 1)[0].endswith("_unit.py") for names in groups.values() for name in names):
        terminalreporter.write_line("COSMOS_HTTP account=offline")
    else:
        account = selector or ("emulator" if TestSettings.is_emulator else "provisioned")
        terminalreporter.write_line(f"COSMOS_HTTP account={account} auth={TestSettings.data_auth_mode}")
    for versions, names in sorted(groups.items()):
        terminalreporter.write_line(f"COSMOS_HTTP {versions} tests={sum(names.values())}")
        if versions != "not-observed":
            for name, count in sorted(names.items()):
                terminalreporter.write_line(f"COSMOS_HTTP {versions} {name} cases={count}")
