# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Tests for the request-preparation benchmark script `benchmark_request_boundary.py`."""

import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def benchmark(monkeypatch):
    """Load the request-preparation benchmark script from the `workloads` folder."""
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "workloads"))
    return importlib.import_module("benchmark_request_boundary")


def test_benchmark_times_requested_invocations_in_microseconds_rust(benchmark, monkeypatch):
    """`sample` calls the function the requested number of times and returns the
    average time per call in microseconds.
    """
    ticks = iter([1000, 11000])
    monkeypatch.setattr(benchmark.time, "perf_counter_ns", lambda: next(ticks))
    calls = []
    assert benchmark.sample(lambda: calls.append(1), 5) == 2
    assert len(calls) == 5


def test_benchmark_records_every_phase_and_repeated_samples_rust(benchmark, monkeypatch, tmp_path):
    """`run` times every step of every case, keeps one sample per round, and writes the
    settings and file hashes to the output file.
    """
    output = tmp_path / "result.json"
    executable = tmp_path / "test-program.exe"
    executable.write_bytes(b"unit-test executable")
    monkeypatch.setenv("COSMOS_BOUNDARY_BENCHMARK_OUTPUT", str(output))
    for name in ("ITERATIONS", "ROUNDS", "WARMUP"):
        monkeypatch.setenv(f"COSMOS_BOUNDARY_BENCHMARK_{name}", "2")
    monkeypatch.setattr(benchmark.subprocess, "check_output", lambda *a, **kw: "test\n")
    calls = []

    def extract(prepared):
        assert type(prepared.body_bytes) is bytes
        calls.append(prepared.op)

    benchmark.run(extract, extract, extract, str(executable))
    result = json.loads(output.read_text())
    assert len(result["results"]) == len(benchmark.cases()) * 3
    assert all(len(value["samples"]) == 2 for value in result["results"].values())
    assert result["iterations"] == result["rounds"] == result["warmup"] == 2
    assert result["source_hashes"]
    assert len(result["native_executable_sha256"]) == 64
    assert set(calls) == {"read_item", "create_item", "query_items"}
    # Per case: one first check, then the two timed steps that call `extract`,
    # run during warm-up and during both rounds.
    assert len(calls) == len(benchmark.cases()) * (1 + 2 * 2 + 2 * 2 * 2)


def test_benchmark_rejects_empty_samples_rust(benchmark, monkeypatch, tmp_path):
    """`run` rejects a zero iteration count with `ValueError`."""
    monkeypatch.setenv("COSMOS_BOUNDARY_BENCHMARK_OUTPUT", str(tmp_path / "result.json"))
    monkeypatch.setenv("COSMOS_BOUNDARY_BENCHMARK_ITERATIONS", "0")
    with pytest.raises(ValueError, match="positive"):
        benchmark.run(None, None, None, "unused")
