# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers that record which regions served a container's requests."""

from dataclasses import replace

from azure.cosmos import _telemetry


def record_attempts(container):
    """Start recording the container's request attempts and return the list they are added to."""
    completions = []
    container._client_context = replace(
        container._client_context,
        telemetry_handlers=(_telemetry.CompletionHandler(completions.append, collect_attempts=True),),
    )
    return completions


def assert_serving_regions(completions, expected):
    """Check that the recorded attempts were served by exactly the expected regions."""
    regions = set()
    for completion in completions:
        diagnostics = completion.diagnostics
        if diagnostics is None:
            continue
        assert diagnostics.request_count == len(diagnostics.attempts), "Truncated attempt diagnostics"
        for attempt in diagnostics.attempts:
            assert attempt.region, "Missing serving region"
            regions.add(attempt.region.replace(" ", "").lower())
    assert regions == {name.replace(" ", "").lower() for name in expected}, (regions, expected)


def expected_write_region(account_regions, expected):
    """Return the account's write region when it has only one or ``expected`` is "Default"; otherwise ``expected``."""
    assert account_regions and account_regions[0], "Missing account write regions"
    writes, _ = account_regions
    return writes[0] if len(writes) == 1 or expected == "Default" else expected
