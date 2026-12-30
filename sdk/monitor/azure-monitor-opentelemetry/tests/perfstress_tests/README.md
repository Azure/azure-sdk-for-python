# Azure Monitor OpenTelemetry distro performance tests

These benchmarks measure application-side throughput for creating a span with
one attribute and emitting an INFO log. Run each with the Azure Monitor distro
and with the plain OpenTelemetry SDK for comparison.

From the `azure-monitor-opentelemetry` package directory, in a virtual environment:

```powershell
python -m pip install -r dev_requirements.txt
python -m pip install -e .

perfstress SpanOverheadPerfTest --sync --pipeline azure-monitor
perfstress SpanOverheadPerfTest --sync --pipeline otel
perfstress LogOverheadPerfTest --sync --pipeline azure-monitor
perfstress LogOverheadPerfTest --sync --pipeline otel
```

Use the same Python environment, `--parallel`, `--warmup`, and `--duration` for
both sides of each comparison. For a smoke run, use `--warmup 0 --duration 1`.
If `perfstress` raises `KeyError` for the test name, the exporter is likely an
editable install that hides this checkout from the runner. In that case, run
`$env:PYTHONPATH = (Get-Location).Path` first. Do not set it when the exporter
is a regular install: the checkout would then hide the installed exporter.

The Azure Monitor runs use real exporters with an in-process HTTP transport that
returns a successful ingestion response. The OpenTelemetry baselines use batch
processors with exporters that discard output. Neither requires credentials or
sends data to Azure. Setup and final provider shutdown are outside the timed
operation. The reported rate is span or log creation throughput, not the number
of records delivered: the batch queues can drop records under high load.

The perf pipeline is defined in `perf.yml`, and the test and argument matrix it
runs is in `perf-tests.yml`, both in the package directory.
