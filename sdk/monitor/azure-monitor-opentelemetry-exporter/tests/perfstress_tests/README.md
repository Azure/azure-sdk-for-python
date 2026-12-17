# Monitor Exporter Performance Tests

In order to run the performance tests, the `devtools_testutils` package must be installed. This is done as part of the `dev_requirements`.
Start by creating a new virtual environment for your perf tests. This will need to be a Python 3 environment, preferably >=3.7.

### Setup for test resources

These tests will run against a pre-configured Application Insights resource. The following environment variable will need to be set for the tests to access the live resources:
```
APPLICATIONINSIGHTS_CONNECTION_STRING=<connection string for app insights>
```

The multi-endpoint routing benchmarks use a fake HTTP transport and do not require Azure resources or a connection string.

### Setup for perf test runs

```cmd
(env) ~/azure-monitor-opentelemetry-exporter> pip install -r dev_requirements.txt
(env) ~/azure-monitor-opentelemetry-exporter> pip install -e .
```

## Performance pipeline

[perf.yml](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/monitor/azure-monitor-opentelemetry-exporter/perf.yml) is the package-wide Azure Pipelines entry point and uses the shared Python perf automation template.
[perf-tests.yml](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/monitor/azure-monitor-opentelemetry-exporter/perf-tests.yml) defines the package versions, test classes, and argument combinations to run.
Initially, the matrix includes only offline multi-endpoint routing benchmarks:

- Warm and cold exporter timing tests.
- Separate warm and cold traced-memory tests.
- A disabled-feature baseline without routing attributes, plus disabled-with-attributes and enabled routing for 1, 3, and 25 endpoints.

The pipeline runs source versions of the exporter and `azure-core`, with five iterations per scenario by default.
CI and PR triggers are disabled. After these files are pushed, create an Azure DevOps pipeline for this repository
using `sdk/monitor/azure-monitor-opentelemetry-exporter/perf.yml` as the YAML path, or update an existing definition to use it.
Pipeline registration, agent-pool and service-connection permissions, and any recurring schedule must be configured in Azure DevOps.
Queue the pipeline manually and select the branch to test. The `Tests` and `Arguments` parameters accept regular expressions
to select a subset; for example, `^multi-endpoint-routing-(warm|cold)$` selects only the timing tests.

Open the run's **Run perf tests** and **Print results** steps, or download the `results-Python-Linux` artifact.
The artifact contains `results.txt`, `results.csv`, `results.md`, and `results.json`.
For memory tests, use the `retained_traced_bytes` and `peak_traced_bytes` values in the iteration's standard output
in `results.json`. Their throughput statistics include tracing overhead and should not be used as timing results.

To add other exporter benchmarks later, add their classes under this directory and entries under `Tests` in
[perf-tests.yml](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/monitor/azure-monitor-opentelemetry-exporter/perf-tests.yml). The pipeline's default test and argument filters already include new entries.
Add resource provisioning or environment configuration if a future test needs a live service; the existing live export test
is not part of this initial pipeline matrix.

### Running routing benchmarks locally

From the package's `tests` directory:

```cmd
perfstress MultiEndpointRoutingPerfTest --sync --routing-mode enabled --endpoint-count 3
perfstress MultiEndpointRoutingPerfTest --sync --routing-mode enabled --endpoint-count 3 --cold-start
perfstress MultiEndpointRoutingMemoryPerfTest --sync --parallel 1 --warmup 0 --duration 10 --routing-mode enabled --endpoint-count 3
```

Use the argument combinations in [perf-tests.yml](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/monitor/azure-monitor-opentelemetry-exporter/perf-tests.yml) to reproduce other pipeline scenarios.

## Test commands

```cmd
(env) ~/azure-monitor-opentelemetry-exporter> cd tests
(env) ~/azure-monitor-opentelemetry-exporter/tests> perfstress MonitorExporterPerfTest --sync --num-spans=10
```

### Common perf command line options
These options are available for all perf tests:
- `--duration=10` Number of seconds to run as many operations (the "run" function) as possible. Default is 10.
- `--parallel=1` Number of tests to run in parallel. Default is 1.
- `--warmup=5` Number of seconds to spend warming up the connection before measuring begins. Default is 5.
- `--sync` Whether to run the tests in sync or async. Default is False (async). This must be set to True explicitly.
- `--no-cleanup` Whether to keep newly created resources after test run. Default is False (resources will be deleted).

### MonitorExporter Test options
These options are available for all monitor exporter perf tests:
- `--num-spans` Number of spans to be exported. Defaults to 10.
- `--gen-ai-message-size` Length of the `gen_ai.input.messages` and `gen_ai.output.messages` attributes on each span (e.g. `4194304` for the 4 MiB limit, which requires setting `APPLICATIONINSIGHTS_EXPERIMENTAL_FEATURES=gen_ai_input_output_limit_increase`). Defaults to 0 (attributes not set).

### T2 Tests
The tests currently written for the T2 SDK:
- `MonitorExporterPerfTest` Collects sample traces and exports to application insights.

## Example command

**Note:** The `--sync` flag must be explicitly set for this package since there is no `async` support.

```cmd
(env) ~/azure-monitor-opentelemetry-exporter/tests> perfstress MonitorExporterPerfTest --sync --num-spans=10
```
