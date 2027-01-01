# Release History

## 1.0.0b62 (Unreleased)

### Features Added

### Breaking Changes

### Bugs Fixed

- Record the exception class name instead of the class itself in statsbeat exception counts after a retryable export failure.
  ([#50596](https://github.com/Azure/azure-sdk-for-python/pull/50596))
- Export logs without attributes instead of failing the entire batch.
- Preserve the sum, count, minimum, and maximum when exporting OpenTelemetry exponential histograms.
- Convert stable OpenTelemetry HTTP request and dependency durations from seconds to milliseconds
- Preserve trace-based sampling rates on exported logs with OpenTelemetry 1.46.
  ([50450](https://github.com/Azure/azure-sdk-for-python/pull/50450))
- Fix a shutdown error with OpenTelemetry 1.46 that could prevent queued logs from being exported or offline storage from closing.
  ([50450](https://github.com/Azure/azure-sdk-for-python/pull/50450))

### Other Changes

- Update the required OpenTelemetry API and SDK versions to `~=1.46.1` and use the public OpenTelemetry logging modules throughout the exporter.
  ([#50463](https://github.com/Azure/azure-sdk-for-python/pull/50463))
  ([#50450](https://github.com/Azure/azure-sdk-for-python/pull/50450))
- Replace deprecated OpenTelemetry semantic convention APIs and prefer current messaging, RPC, GenAI, and user attributes while retaining support for legacy telemetry.
  ([#50461](https://github.com/Azure/azure-sdk-for-python/pull/50461))
- Declare support for Python 3.15 to align with [upstream OpenTelemetry](https://github.com/open-telemetry/opentelemetry-python-contrib/pull/5238).
  ([#50464](https://github.com/Azure/azure-sdk-for-python/pull/50464))

## 1.0.0b61 (2026-12-10)

### Breaking Changes

- On Windows, offline retries no longer work under `%ProgramData%` with its default permissions, even when the cache itself is private. Before upgrading, let pending retries drain and set `storage_directory` to a private path outside `%ProgramData%`. Live export is unaffected.
  ([#50206](https://github.com/Azure/azure-sdk-for-python/pull/50206))

### Bugs Fixed
- Validate Live Metrics redirect destinations
  ([#50205](https://github.com/Azure/azure-sdk-for-python/pull/50205))
- The exporter now checks the full retry storage path and uses the verified directory for disk operations. If the directory is unsafe or replaced, live export continues without disk-backed retries.
  ([#50206](https://github.com/Azure/azure-sdk-for-python/pull/50206))

### Other Changes
- Wait for the initial OneSettings response before setting up SDKStats and exporting
  metrics. Honor remote disablement and destinations, falling back to the built-in
  destination when the request fails or provides no valid destination.
  ([#50187](https://github.com/Azure/azure-sdk-for-python/pull/50187))

## 1.0.0b60 (2026-12-01)

### Features Added
- Align experimental feature bits with shared bitmap
  ([49967](https://github.com/Azure/azure-sdk-for-python/pull/49967))
- Track accepted experimental feature opt-ins through existing Statsbeat feature metrics.
  ([49964](https://github.com/Azure/azure-sdk-for-python/pull/49964))
- Add actionable multi-endpoint routing diagnostics
  for invalid routing attributes, export/storage failures, retention evictions,
  and capacity limits, without including sensitive routing or telemetry values.
  ([#49946](https://github.com/Azure/azure-sdk-for-python/pull/49946))

### Bugs Fixed

- Fixed undercounting of trace-sampled logs by exporting their sampling percentage without consuming a log attribute slot.
  ([#50089](https://github.com/Azure/azure-sdk-for-python/pull/50089))
- Avoid eager multi-endpoint routed-client creation and limit temporary clients to one per
  exporter, including concurrent exports. Single-endpoint and offline-storage behavior are unchanged.
  ([#50130](https://github.com/Azure/azure-sdk-for-python/pull/50130))
- Count retained routed-storage partitions across exporter lifetimes before admitting new ones.
  Reuse existing partitions at capacity and use non-persisting overflow without deleting pending batches.
  Coordination is process-local; single-endpoint storage behavior is unchanged.
  ([#50140](https://github.com/Azure/azure-sdk-for-python/pull/50140))
- Fixed Statsbeat routing after accepted ingestion redirects so EU SDK statistics use the EU destination, including Germany North, without resetting metric collection. Preserve OneSettings destination overrides and keep collection and export on the same route.
  ([#49971](https://github.com/Azure/azure-sdk-for-python/pull/49971))
- Allow Statsbeat configurations with an unknown region to apply OneSettings defaults and resume collection after being re-enabled.
  ([#49971](https://github.com/Azure/azure-sdk-for-python/pull/49971))
- Allowed ingestion redirects across trusted Azure Monitor domain suffixes within the same cloud.
  ([#49971](https://github.com/Azure/azure-sdk-for-python/pull/49971))

### Other Changes
- Isolate multi-endpoint Microsoft Entra authentication from the host connection
  string's audience. Configure routed audiences with
  `APPLICATIONINSIGHTS_MULTI_ENDPOINT_AAD_AUDIENCE`; the default is the public cloud.
  Reject custom authentication policies in routing mode and refuse credential-bearing,
  port-changing, or untrusted routed redirects. Preserve the complete path of accepted
  routed redirects. Single-endpoint behavior is unchanged.
  ([#49875](https://github.com/Azure/azure-sdk-for-python/pull/49875))
- Add offline multi-endpoint routing benchmarks for 1, 3, and 25 endpoints,
  using the perfstress framework for disabled-feature baselines, warm/cold timing,
  and separate peak traced memory measurements.
  ([#50143](https://github.com/Azure/azure-sdk-for-python/pull/50143))
- Add automated multi-endpoint routing tests for logs, traces, and metrics,
  covering shared feature selection and provider flush through a mocked ingestion transport.
  ([#50036](https://github.com/Azure/azure-sdk-for-python/pull/50036))

## 1.0.0b59 (2026-11-05)

### Features Added
- Add support for experimental features flag
  ([#49682](https://github.com/Azure/azure-sdk-for-python/pull/49682))
- Increase the custom properties truncation limit for `gen_ai.input.messages` and
  `gen_ai.output.messages` to 4MB to support GenAI multimodal (blob) content when the
  `gen_ai_input_output_limit_increase` experimental feature is enabled; otherwise the
  existing limits apply (256kb for GenAI attributes and 8kb for all other custom properties)
  ([#49648](https://github.com/Azure/azure-sdk-for-python/pull/49648))
- Add opt-in multi-endpoint log, trace, and metric routing with per-item instrumentation keys,
  explicit per-route authentication, and destination-isolated retry storage.
  Enable it with `multi_endpoint_routing` through `APPLICATIONINSIGHTS_EXPERIMENTAL_FEATURES`.
  Span events follow their parent span's route; metrics use each data point's route.
  Routed cloud role names come from `microsoft.multi_endpoint_cloud_role`; missing
  or invalid values use `unknown_service`, while role instances remain resource-derived.
  Routing-enabled exporters can be created without a host connection string.
  Custom transports and scalar retry settings remain supported, but complete custom
  pipelines and mutable custom HTTP policies in named, per-call, or per-retry options
  are rejected because routed destinations require independent exporter-managed policy
  chains. Sans-I/O policies remain supported.
  Cached routes and routed offline storage are limited to 64 endpoint/authentication
  pairs per exporter; additional destinations use short-lived clients without persistence.
  Routed destinations with available offline storage defer new transmissions
  during retry backoff, using the existing retry delay or minimum retry interval.
  Opened storage-backed routes also retry pending telemetry through one shared
  background worker per exporter, without requiring new telemetry.
  ([#49706](https://github.com/Azure/azure-sdk-for-python/pull/49706))

### Bugs Fixed
- Fix HTTP dependency target being rendered as `host:None` when the span has
  `server.address` but no `server.port` (e.g. default-port requests traced by azure-core)
  ([#49344](https://github.com/Azure/azure-sdk-for-python/pull/49344))
- Preserve the sampling decision and sample rate of local parent spans when using the
  rate-limited sampler
  ([#49569](https://github.com/Azure/azure-sdk-for-python/pull/49569))

## 1.0.0b58 (2026-10-07)

### Features Added
- Map the `session.id` attribute on spans and logs to the Azure Monitor session context
  ([#49179](https://github.com/Azure/azure-sdk-for-python/pull/49179))

### Bugs Fixed
- Update to the new stable OpenTelemetry database semantic conventions
  (`db.system.name`, `db.query.text`, `db.operation.name`, `db.namespace`) when
  mapping `CLIENT` spans to `RemoteDependencyData`
  ([#48979](https://github.com/Azure/azure-sdk-for-python/pull/48979))

## 1.0.0b57 (2026-09-02)

### Features Added
- Remove `microsoft.availability.testTimestamp` and use the LogRecord timestamp instead for availability data
  ([#48841](https://github.com/Azure/azure-sdk-for-python/pull/48841))
- Add the required `force_flush` method to the log exporter to align with upstream OpenTelemetry changes in [LogRecordExporter](https://github.com/open-telemetry/opentelemetry-python/pull/5294)
  ([#48823](https://github.com/Azure/azure-sdk-for-python/pull/48823))
- Populate `measurements` on telemetry from the `microsoft.custom_measurements` attribute
  ([#48750](https://github.com/Azure/azure-sdk-for-python/pull/48750))
- Add support for availability telemetry from `microsoft.availability.*` log attributes
  ([#48812](https://github.com/Azure/azure-sdk-for-python/pull/48812))

### Other Changes
- Extend OneSettings configuration evaluation to parse JSON-encoded feature settings and support explicit string
  override values, list-valued matching conditions, and caller-specified value conversion while preserving existing
  boolean feature-flag behavior.
  ([#48595](https://github.com/Azure/azure-sdk-for-python/pull/48595))

## 1.0.0b56 (2026-08-06)

### Features Added
- Retry payloads for which request is sent successfully but no response is received, per [SPEC.](https://github.com/aep-health-and-standards/Telemetry-Collection-Spec/pull/1018)
  ([#47870](https://github.com/Azure/azure-sdk-for-python/pull/47870))

### Bugs Fixed
- Propagate main agent attribute to child spans
  ([#47950](https://github.com/Azure/azure-sdk-for-python/pull/47950))
- Live Metrics now honors the `APPLICATIONINSIGHTS_AUTHENTICATION_STRING` environment variable for AAD
  authentication as a fallback when no explicit credential is supplied and local authentication is disabled.
  ([#48284](https://github.com/Azure/azure-sdk-for-python/pull/48284))
- Fix a memory leak where exporters registered as OneSettings configuration callbacks were retained for the
  process lifetime; bound-method callbacks are now held via weak references so discarded exporters can be
  garbage collected.
  ([#48379](https://github.com/Azure/azure-sdk-for-python/pull/48379))

### Other Changes
- Simplify OneSettings change detection to use ETag-based mechanism instead of change version tracking to reflect spec update
- Change OneSettings log messages from warning to debug level to reduce noise for users with firewalls
  ([#47949](https://github.com/Azure/azure-sdk-for-python/pull/47949))
- Harden OneSettings configuration manager and worker: handle non-retryable HTTP errors by slow-polling instead of retrying, fix worker holding its lock across network I/O, make shutdown a soft reset that leaves the singleton reusable, and make callback registration thread-safe and initialization-independent
  ([#48027](https://github.com/Azure/azure-sdk-for-python/pull/48027))
- Align OneSettings feature-flag evaluation with the control-plane schema: use full-name `os`/`rp`/`attach` values, add `ikey` and `region` conditions, require exact single-value matches (removing list and version-range support), and only honor a `ver` condition when a matching `component` is also present
  ([#48059](https://github.com/Azure/azure-sdk-for-python/pull/48059))
- Support remote toggling of local (offline) storage via the OneSettings `FEATURE_LOCAL_STORAGE` feature flag: the control plane can disable or re-enable disk-backed retry storage at runtime, but never overrides an explicit `disable_offline_storage=True` user opt-out. Statsbeat storage is decoupled from the user setting (always off), while customer-sdkstats honors the user setting and follows the remote toggle.
  ([#48379](https://github.com/Azure/azure-sdk-for-python/pull/48379))
- Enable the OneSettings control plane in the base exporter: it now starts the configuration worker and registers the process profile (os/rp/attach/component/version/region/ikey) so feature flags can be evaluated. `_ConfigurationManager.initialize` merges profile fields first-wins across calls, letting a dependent component (e.g. the Azure Monitor distro) set `component` before the exporter contributes ikey/region.
  ([#48429](https://github.com/Azure/azure-sdk-for-python/pull/48429))

## 1.0.0b55 (2026-07-01)

### Bugs Fixed
- Align GenAI main-agent span processor with upstream OpenTelemetry SDK (>= 1.43)
  immutable `BoundedAttributes` on span end, fixing a `TypeError` when writing
  `microsoft.gen_ai.main_agent.*` attributes in `on_end`
  ([#47796](https://github.com/Azure/azure-sdk-for-python/pull/47796))

## 1.0.0b54 (2026-06-30)

### Features Added
- Add `StatsbeatManager.add_metric_callback` to let SDKs/distros add their own metric
  observations to built-in statsbeat metrics
  ([#47363](https://github.com/Azure/azure-sdk-for-python/pull/47363))
- Implement RFC Retry-After header parsing for 429 responses per [spec](https://github.com/aep-health-and-standards/Telemetry-Collection-Spec/pull/822)
  ([#47601](https://github.com/Azure/azure-sdk-for-python/pull/47601))

### Breaking Changes
- Customer Facing SDKStats: Renamed metric dimension attributes from snake_case/dotted to camelCase
  (`compute_type` -> `computeType`, `telemetry_type` -> `telemetryType`, `telemetry_success` -> `telemetrySuccess`,
  `drop.code` -> `dropCode`, `drop.reason` -> `dropReason`, `retry.code` -> `retryCode`, `retry.reason` -> `retryReason`)
  ([#47469](https://github.com/Azure/azure-sdk-for-python/pull/47469))


## 1.0.0b53 (2026-06-08)

### Features Added
- Read for global feature sdkstats bitmap and add a 15 second delay timer
  ([#47031](https://github.com/Azure/azure-sdk-for-python/pull/47031))
- Use `APPLICATIONINSIGHTS_PYTHON_ATTACHTYPE` environment variable in `_is_attach_enabled` to
  reliably detect successful auto-instrumentation attach, with fallback to legacy path-based detection
  ([#46955](https://github.com/Azure/azure-sdk-for-python/pull/46955))
- Safeguard URL redirection issues
  ([#47265](https://github.com/Azure/azure-sdk-for-python/pull/47265))
- Add client-side token-bucket rate limiter for telemetry export
  ([#46999](https://github.com/Azure/azure-sdk-for-python/pull/46999))

### Bugs Fixed
- Validate QuickPulse redirect targets against trusted Azure domains
  ([#46966](https://github.com/Azure/azure-sdk-for-python/pull/46966))
- Fix retry amplification storm in Azure Monitor OpenTelemetry exporter
  ([#47002](https://github.com/Azure/azure-sdk-for-python/pull/47002))

### Other Changes
- Track live metrics disabling in feature SDKstats
  ([#47297](https://github.com/Azure/azure-sdk-for-python/pull/47297))

## 1.0.0b52 (2026-05-12)

### Features Added
- Add ownership checks for storage directories
  ([#46725](https://github.com/Azure/azure-sdk-for-python/pull/46725))
- Add logger name to custom dimensions for Message, Exception and Event telemetry
  ([#46096](https://github.com/Azure/azure-sdk-for-python/pull/46096))
- Add support for populating SDK version from distro and Microsoft OpenTelemetry distro environment variables
  ([#46613](https://github.com/Azure/azure-sdk-for-python/pull/46613))
- Add GenAI main-agent attribution processors to propagate `microsoft.gen_ai.main_agent.*` attributes
  across spans and log records in multi-agent systems per [spec](https://github.com/aep-health-and-standards/Telemetry-Collection-Spec/blob/main/ApplicationInsights/genai_main_agent_attribution.md)
  ([#46700](https://github.com/Azure/azure-sdk-for-python/pull/46700))

### Breaking Changes
- Dropped support for Python 3.9. This package now supports Python 3.10+. [Follows upstream otel dropping support](https://github.com/open-telemetry/opentelemetry-python/pull/5076)
  ([#46694](https://github.com/Azure/azure-sdk-for-python/pull/46694))

### Bugs Fixed
- Fix `success` field on HTTP request telemetry resolving to an integer instead of a boolean when no status code is present
  ([#46311](https://github.com/Azure/azure-sdk-for-python/pull/46311))

### Other Changes
- Skip the transient storage tests
  ([#46827](https://github.com/Azure/azure-sdk-for-python/pull/46827))

## 1.0.0b51 (2026-04-07)

### Bugs Fixed
- Added credential authentication support for customer sdkstats
  ([#46143](https://github.com/Azure/azure-sdk-for-python/pull/46143))

## 1.0.0b50 (2026-04-03)

### Bugs Fixed
- Fix duplicate authentication policy in live metrics exporter causing Unauthorized errors
  for authenticated Application Insights resources
  ([#46024](https://github.com/Azure/azure-sdk-for-python/pull/46024))
- Suppress internal sdkstats HTTP pipeline logs from appearing in user's logs
  ([#45966](https://github.com/Azure/azure-sdk-for-python/pull/45966))
- Kubernetes pod name takes precedence when populating `cloud_RoleInstance`
  ([#45884](https://github.com/Azure/azure-sdk-for-python/pull/45884))

### Other Changes
- Revert custom properties limit to 8kb
  ([#46066](https://github.com/Azure/azure-sdk-for-python/pull/46066))

## 1.0.0b49 (2026-03-19)

### Features Added
- Added a 256kb custom properties truncation limit on specific GenAI attributes
  ([#45749](https://github.com/Azure/azure-sdk-for-python/pull/45749))
- Add Browser SDK loader SDK Stats feature bit
  ([#42904](https://github.com/Azure/azure-sdk-for-python/pull/42904))

### Bugs Fixed
- Exempt specific GenAI attributes values from custom properties truncation
  ([#45596](https://github.com/Azure/azure-sdk-for-python/pull/45596))
- Fix attributes override in Rate Limited Sampler
  ([#45592](https://github.com/Azure/azure-sdk-for-python/pull/45592))
- Add environment variable to disable/enable custom properties truncation
  ([#45479](https://github.com/Azure/azure-sdk-for-python/pull/45479))
- Fix io counters import issue in performance counters
  ([#45286](https://github.com/Azure/azure-sdk-for-python/pull/45286))
- Remove custom properties truncation
  ([#45118](https://github.com/Azure/azure-sdk-for-python/pull/45118))
- Fix fallback logic when connection string is provided only via environment variable
  ([#45252](https://github.com/Azure/azure-sdk-for-python/pull/45252))

### Other Changes
- Change import path for `LoggingHandler` to accommodate upstream breaking changes -
[core](https://github.com/open-telemetry/opentelemetry-python/pull/4919) and [contrib](https://github.com/open-telemetry/opentelemetry-python-contrib/pull/4210)
  ([#45516](https://github.com/Azure/azure-sdk-for-python/pull/45516))
- Generate exporter with TypeSpec
  ([#44442](https://github.com/Azure/azure-sdk-for-python/pull/44442))
- Generate LiveMetrics from TypeSpec
  ([#44696](https://github.com/Azure/azure-sdk-for-python/pull/44696))

## 1.0.0b48 (2026-02-05)

### Bugs Fixed
- Fix CPU usage calculation logic for live metrics
  ([#45005](https://github.com/Azure/azure-sdk-for-python/pull/45005))

### Other Changes
- Fix Ingestion-Side Sampling Disk Persist Behavior
  ([#44980](https://github.com/Azure/azure-sdk-for-python/pull/44980))

## 1.0.0b47 (2026-02-03)

### Features Added
- Rename metric names for customer sdk stats and set it on by default
  ([#44849](https://github.com/Azure/azure-sdk-for-python/pull/44849))
- Add auto detection for application ID from connection string if not set 
  ([#44644](https://github.com/Azure/azure-sdk-for-python/pull/44644))
- Add support for user id and authId
  ([#44662](https://github.com/Azure/azure-sdk-for-python/pull/44662))

### Bugs Fixed
- Add custom metric mapping for customer sdkstats metric names to preserve casing
  ([#44855](https://github.com/Azure/azure-sdk-for-python/pull/44855))
- Fix customer SDK stats metrics to display drop code and retry code enum values without the prefix
  ([#44852](https://github.com/Azure/azure-sdk-for-python/pull/44852))

### Other Changes
- Feature tracking for when customer sdkstats is disabled by the user
  ([#44888](https://github.com/Azure/azure-sdk-for-python/pull/44888))
- Update maximum size of custom properties
  ([#44684](https://github.com/Azure/azure-sdk-for-python/pull/44684))
- Declare support for Python 3.13 and 3.14
  ([#44550](https://github.com/Azure/azure-sdk-for-python/pull/44550))

## 1.0.0b46 (2025-12-04)

### Breaking Changes
- Fix to accommodate breaking log changes from Otel
  ([#43626](https://github.com/Azure/azure-sdk-for-python/pull/43626))
- Pin OpenTelemetry versions to guard against upstream logging breaking changes
  ([#44220](https://github.com/Azure/azure-sdk-for-python/pull/44220))

### Bugs Fixed
- Fixes LogDeprecated warnings - `LogDeprecatedInitWarning: LogRecord init with trace_id, span_id, and/or trace_flags is deprecated since 1.35.0. Use context instead`
  ([#44090](https://github.com/Azure/azure-sdk-for-python/pull/44090))
- Fixes issue #43442: SyntaxWarning: 'return' in a 'finally' block in azure-monitor-opentelemetry-exporter with Python 3.14
  ([#44053](https://github.com/Azure/azure-sdk-for-python/pull/44053))

### Other Changes
- Commented OneSettings configuration manager temporarily to avoid user impact during feature testing.
  ([#44179](https://github.com/Azure/azure-sdk-for-python/pull/44179))

## 1.0.0b45 (2025-11-14)

### Features Added
- Added new log record processor to support Trace Based Sampling
  ([#43811](https://github.com/Azure/azure-sdk-for-python/pull/43811))
- Added Operation Name Propagation for Dependencies and Logs
  ([#43588](https://github.com/Azure/azure-sdk-for-python/pull/43588))
- Added local storage support for multiple users on the same Linux system
  ([#43483](https://github.com/Azure/azure-sdk-for-python/pull/43483))

### Bugs Fixed
- Modified logic for message body on Microsoft.ApplicationInsights.MessageData to include default message for messages with empty body and export logs
  ([#43091](https://github.com/Azure/azure-sdk-for-python/pull/43091))

### Other Changes
- Unpinned fixedint dependency
  ([#43475](https://github.com/Azure/azure-sdk-for-python/pull/43475))
- Remove fixedint dependency
  ([#43659](https://github.com/Azure/azure-sdk-for-python/pull/43659))

## 1.0.0b44 (2025-10-14)

### Bugs Fixed
- Fixed issue where AAD authentication for Live Metrics failed for users in sovereign cloud environments
  ([#43392](https://github.com/Azure/azure-sdk-for-python/pull/43392))

## 1.0.0b43 (2025-10-08)

### Features Added
- OneSettings control plane: Add live metrics feature control
  ([#43032](https://github.com/Azure/azure-sdk-for-python/pull/43032))
- Adding customer sdkstats to feature statsbeat
  ([#43066](https://github.com/Azure/azure-sdk-for-python/pull/43066))
- OneSettings control plane: Add killswitch + exponential  backoff + sdkstats feature control
  ([#43147](https://github.com/Azure/azure-sdk-for-python/pull/43147))
- Performance Counters
  ([#43024](https://github.com/Azure/azure-sdk-for-python/pull/43024))
- Performance Counters: Include Consumer spans
  ([#43261](https://github.com/Azure/azure-sdk-for-python/pull/43261))

### Bugs Fixed
- Fixes issues #42897 - TypeError in _transmit_from_storage: LocalFileBlob.get() returns None
  ([#42897](https://github.com/Azure/azure-sdk-for-python/pull/42951))
- Fix logic for message field on Microsoft.ApplicationInsights.Message to sync with Breeze
  ([#43060](https://github.com/Azure/azure-sdk-for-python/pull/43060))
- Skip tests from test_storage.py causing transient build pipeline failures
  ([#43122](https://github.com/Azure/azure-sdk-for-python/pull/43122))
- Fix spelling for OTEL_PYTHON_EXCLUDED_URLS in samples
  ([#43141](https://github.com/Azure/azure-sdk-for-python/pull/43141))
- Revert #43060
  ([#43087](https://github.com/Azure/azure-sdk-for-python/pull/43087))

## 1.0.0b42 (2025-09-17)

### Features Added
- Customer Facing Statsbeat: Added remaining drop codes to base
  ([#42382](https://github.com/Azure/azure-sdk-for-python/pull/42382))
- Refactored the put methods in storage.py for LocalFileBlob and LocalFileStorage
  ([#42502](https://github.com/Azure/azure-sdk-for-python/pull/42502))
- Customer Facing Statsbeat: Refactored logic for tracking dropped items from storage
  ([#42542](https://github.com/Azure/azure-sdk-for-python/pull/42542))
- Customer Facing SDKStats: Added the export interval env var for customer sdkstats
  ([#42551](https://github.com/Azure/azure-sdk-for-python/pull/42551))
- Rename Customer Statsbeat to Customer SDKStats as per [Spec](https://github.com/aep-health-and-standards/Telemetry-Collection-Spec/pull/581#issuecomment-3165624749)
  ([#42573](https://github.com/Azure/azure-sdk-for-python/pull/42573))
- Customer Facing SDKStats: Exception categorization as per [Spec] - https://github.com/aep-health-and-standards/Telemetry-Collection-Spec/blob/main/ApplicationInsights/sdkstats/customer_facing_sdk_stats.md
  ([#42695](https://github.com/Azure/azure-sdk-for-python/pull/42695))
- Customer Facing SDKStats: Added logic for race conditions and updated the implementation to use a global instance for customer SDKStats metrics
  ([#42655](https://github.com/Azure/azure-sdk-for-python/pull/42655))
- Customer Facing SDKStats: Added telemetry_success field to dropped items as per [Spec] - https://github.com/aep-health-and-standards/Telemetry-Collection-Spec/pull/606
  ([#42846](https://github.com/Azure/azure-sdk-for-python/pull/42846))

### Bugs Fixed
- Customer Facing SDKStats: Refactor to use `Manager` and `Singleton` pattern
  ([#42969](https://github.com/Azure/azure-sdk-for-python/pull/42969))

### Other Changes

- Configuration manager/worker fetch via OneSettings part 1 - Change detection
  ([#42360] https://github.com/Azure/azure-sdk-for-python/pull/42360)
- Configuration manager/worker fetch via OneSettings part 2 - Concurrency and refactoring of _ConfigurationManager
  ([#42508] https://github.com/Azure/azure-sdk-for-python/pull/42508)
- Refactoring of statsbeat to use `StatsbeatManager`
  ([#42716] https://github.com/Azure/azure-sdk-for-python/pull/42716)
- Support sdk stats dynamic change on OneSettings config change
  ([#42877] https://github.com/Azure/azure-sdk-for-python/pull/42877)

## 1.0.0b41 (2025-07-31)

### Features Added
- Added RateLimited Sampler 
  ([#41954](https://github.com/Azure/azure-sdk-for-python/pull/41954))
- Refactored Application Insights Sampler Code
  ([#42210](https://github.com/Azure/azure-sdk-for-python/pull/42210))

### Other Changes

- Update minimum version of OpenTelemetry. Remove Python 3.8 support.
    ([#42246](https://github.com/Azure/azure-sdk-for-python/pull/42246))

## 1.0.0b40 (2025-07-17)

### Features Added

- Detect synthetically created telemetry based on the user-agent header
  ([#41733](https://github.com/Azure/azure-sdk-for-python/pull/41733))
- Added customer-facing statsbeat preview.
  ([#41669](https://github.com/Azure/azure-sdk-for-python/pull/41669))
- Customer Facing Statsbeat: Added logic for dropped item count
  ([#41950](https://github.com/Azure/azure-sdk-for-python/pull/41950))
- Customer Facing Statsbeat: Added logic for retry item count
  ([#41971](https://github.com/Azure/azure-sdk-for-python/pull/41971))
- Support AI Foundry by Handling GEN_AI_SYSTEM Attributes with [Spec](https://github.com/aep-health-and-standards/Telemetry-Collection-Spec/blob/main/ApplicationInsights/genai_semconv_mapping.md) ([#41705](https://github.com/Azure/azure-sdk-for-python/pull/41705))
- Distinguish Azure AI SDKs in statsbeats ([#42016](https://github.com/Azure/azure-sdk-for-python/pull/42016))
- Customer Facing Statsbeat: Updated base to include the metrics for customer statsbeat
  ([#42123](https://github.com/Azure/azure-sdk-for-python/pull/42123))


## 1.0.0b39 (2025-06-25)

### Bugs Fixed

- Suppress stdout side effect of add permissions to file for local storage on Windows
  ([#41727](https://github.com/Azure/azure-sdk-for-python/pull/41727))

### Other Changes

- Add logging errors for `401: Unauthorized` and `403: Forbidden` to assist in customer troubleshooting
  ([#41767](https://github.com/Azure/azure-sdk-for-python/pull/41767))

## 1.0.0b38 (2025-06-17)

### Features Added

- Add AMW deduplicating flag, SentToAMW, for AKS Attach
  ([#41410](https://github.com/Azure/azure-sdk-for-python/pull/41410))
- Implement APPLICATIONINSIGHTS_METRICS_TO_LOGANALYTICS_ENABLED env var for AKS Attach .
  ([#41383](https://github.com/Azure/azure-sdk-for-python/pull/41383))

### Bugs Fixed
- Fix for issue #41470. Added back exception message, removed earlier due to linting errors
  ([#41512] https://github.com/Azure/azure-sdk-for-python/pull/41512)
- Should leave ingestion to populate Device OS from User Agent
  ([#41549] https://github.com/Azure/azure-sdk-for-python/pull/41549)

### Other Changes

- Update instrumentation list for Attach Statsbeat
  ([#41537] https://github.com/Azure/azure-sdk-for-python/pull/41537)

## 1.0.0b37 (2025-05-29)

### Features Added

- Implement spec for k8s attribute logic.
  ([#41130](https://github.com/Azure/azure-sdk-for-python/pull/41130))

### Bugs Fixed

- Do not count Functions as App Service
  ([#41327](https://github.com/Azure/azure-sdk-for-python/pull/41327))

### Other Changes

- Extend version range for `psutil` to include 7.x
  ([#40459](https://github.com/Azure/azure-sdk-for-python/pull/40459))
- Add folder permissions for local files
  ([#41384](https://github.com/Azure/azure-sdk-for-python/pull/41384))

## 1.0.0b36 (2025-04-07)

### Features Added

- Support `syntheticSource` from `user_agent.synthetic.type` semantic convention
  ([#40004](https://github.com/Azure/azure-sdk-for-python/pull/40004))
- Support `server.address` attributes when converting Azure SDK messaging spans to envelopes
  ([#40059](https://github.com/Azure/azure-sdk-for-python/pull/40059))
- Update AKS check to use KUBERNETES_SERVICE_HOST
  ([#39941](https://github.com/Azure/azure-sdk-for-python/pull/39941))
- Enabled Entra ID Credential configuration via env var
  ([#40237](https://github.com/Azure/azure-sdk-for-python/pull/40237))

## 1.0.0b35 (2025-03-04)

### Features Added

- Support sending `customEvent` telemetry through special `microsoft` marker
  ([#39886](https://github.com/Azure/azure-sdk-for-python/pull/39886))
- Populate `client_Ip` on `customEvent` telemetry
  ([#39923](https://github.com/Azure/azure-sdk-for-python/pull/39923))

### Bugs Fixed

- Implement `from_log_record` for `Trace` data types in live metrics
  ([#39922](https://github.com/Azure/azure-sdk-for-python/pull/39922))

## 1.0.0b34 (2025-02-26)

### Features Added

- Support AAD for sovereign clouds
  ([#39379](https://github.com/Azure/azure-sdk-for-python/pull/39379))
- Support stable http semantic conventions for breeze exporter - REQUESTS
  ([#39208](https://github.com/Azure/azure-sdk-for-python/pull/39208))
- Support stable http semantic conventions for breeze exporter - DEPENDENCIES
  ([#39441](https://github.com/Azure/azure-sdk-for-python/pull/39441))
  - Support stable http semantic conventions for standard metrics + synthetic type for server standard metrics
  ([#39799](https://github.com/Azure/azure-sdk-for-python/pull/39799))

## 1.0.0b33 (2025-01-14)

### Features Added

- Implement live metrics filtering for metrics
  ([#37998](https://github.com/Azure/azure-sdk-for-python/pull/37998))
- Add applying filter/validating filter logic to live metrics filtering
  ([#38451](https://github.com/Azure/azure-sdk-for-python/pull/38451))
- Implement live metrics filtering for docs
  ([#38925](https://github.com/Azure/azure-sdk-for-python/pull/38925))
- Implement live metrics + filtering for span event exceptions
  ([#39168](https://github.com/Azure/azure-sdk-for-python/pull/39168))

### Bugs Fixed

- Detect live metrics usage during runtime in addition to on startup
  ([#37694](https://github.com/Azure/azure-sdk-for-python/pull/37694))
- Remove status code `206` from retry code + only count batch level for statsbeat
  ([#38647](https://github.com/Azure/azure-sdk-for-python/pull/38647))

### Other Changes

- Refactored live metrics filtering modules
  ([#38837](https://github.com/Azure/azure-sdk-for-python/pull/38837))

## 1.0.0b32 (2024-11-04)

### Breaking Changes

- Serialize complex objects provided as log or event bodies to JSON and
  fall back to string representation if they are not serializable.
  ([#37694](https://github.com/Azure/azure-sdk-for-python/pull/37694))

### Other Changes

- Refactor trace mapping logic for target and data into trace utils
    ([#37897](https://github.com/Azure/azure-sdk-for-python/pull/37897))

## 1.0.0b31 (2024-10-08)

### Features Added

- Allow tracking of whether in a Azure Functions attach scenario
    ([#37717](https://github.com/Azure/azure-sdk-for-python/pull/37717))

## 1.0.0b30 (2024-09-20)

### Bugs Fixed

- Fix setting custom `TracerProvider` bug
    ([#37469](https://github.com/Azure/azure-sdk-for-python/pull/37469))

## 1.0.0b29 (2024-09-10)

### Features Added

- Allow passing in of custom `TracerProvider` for `AzureMonitorTraceExporter`
    ([#36363](https://github.com/Azure/azure-sdk-for-python/pull/36363))
- Support AAD Auth for live metrics
    ([#37258](https://github.com/Azure/azure-sdk-for-python/pull/37258))

### Other Changes

- Update instrumentation constants info
    ([#36696](https://github.com/Azure/azure-sdk-for-python/pull/36696))
- Refactor statsbeat utils functions
    ([#36824](https://github.com/Azure/azure-sdk-for-python/pull/36824))

## 1.0.0b28 (2024-07-29)

### Other Changes

- Support for Python 3.12
    ([#36481](https://github.com/Azure/azure-sdk-for-python/pull/36481))

## 1.0.0b27 (2024-06-21)

### Features Added

- Implement redirect for live metrics
    ([#35910](https://github.com/Azure/azure-sdk-for-python/pull/35910))

### Bugs Fixed

- Default missing/invalid status codes to "0" for standard metrics/trace payloads, change
    success criteria to `False` for those invalid cases, change success criteria to status_code < 400 for
    both client and server standard metrics
    ([#36079](https://github.com/Azure/azure-sdk-for-python/pull/36079))

## 1.0.0b26 (2024-05-29)

### Bugs Fixed

- Handle invalid status codes in std metric payload
    ([#35762](https://github.com/Azure/azure-sdk-for-python/pull/35762))
- Disable distributed tracing for live metrics client calls
    ([#35822](https://github.com/Azure/azure-sdk-for-python/pull/35822))

### Other Changes

- Update live metrics to use typespec generated swagger
    ([#34840](https://github.com/Azure/azure-sdk-for-python/pull/34840))
- Send old and new process level live metrics
    ([#35753](https://github.com/Azure/azure-sdk-for-python/pull/35753))

## 1.0.0b25 (2024-04-19)

### Features Added

- Enable sampling for attach
    ([#35218](https://github.com/Azure/azure-sdk-for-python/pull/35218))

## 1.0.0b24 (2024-04-05)

### Features Added

- Add live metrics collection of requests/dependencies/exceptions
    ([#34673](https://github.com/Azure/azure-sdk-for-python/pull/34673))
- Add live metrics collection of cpu time/process memory
    ([#34735](https://github.com/Azure/azure-sdk-for-python/pull/34735))
- Add live metrics collection feature detection to statsbeat
    ([#34752](https://github.com/Azure/azure-sdk-for-python/pull/34752))

### Breaking Changes

- Rename Statbeat environments variables to use `APPLICATIONINSIGHTS_*`
    ([#34742](https://github.com/Azure/azure-sdk-for-python/pull/34742))

### Bugs Fixed

- Reduce vm metadata service timeout to 200ms
    ([#35039](https://github.com/Azure/azure-sdk-for-python/pull/35039))

### Other Changes

- Updated FastAPI sample
    ([#34738](https://github.com/Azure/azure-sdk-for-python/pull/34738))
- Set up branching logic for attach function
    ([#35066](https://github.com/Azure/azure-sdk-for-python/pull/35066))

## 1.0.0b23 (2024-02-28)

### Features Added

- Add device.* to part A fields
    ([#34229](https://github.com/Azure/azure-sdk-for-python/pull/34229))
- Add live metrics exporting functionality
    ([#34141](https://github.com/Azure/azure-sdk-for-python/pull/34141))
- Add application.ver to part A fields
    ([#34401](https://github.com/Azure/azure-sdk-for-python/pull/34401))
- Add `APPLICATIONINSIGHTS_METRIC_NAMESPACE_OPT_IN`
    ([#34463](https://github.com/Azure/azure-sdk-for-python/pull/34463))

### Other Changes

- Add attachType character to sdkVersion prefix
    ([#34226](https://github.com/Azure/azure-sdk-for-python/pull/34226))
- Add AKS scenarios to statsbeat metric and sdkVersion prefix
    ([#34427](https://github.com/Azure/azure-sdk-for-python/pull/34427))

## 1.0.0b22 (2024-02-01)

### Features Added

- Add live metrics skeleton + swagger definitions
    ([#33983](https://github.com/Azure/azure-sdk-for-python/pull/33983))
- Only create temporary folder if local storage is enabled without storage directory.
    ([#34061](https://github.com/Azure/azure-sdk-for-python/pull/34061))

### Bugs Fixed

- Update exception details messsage based on `LogRecord` body
    ([#34020](https://github.com/Azure/azure-sdk-for-python/pull/34020))

### Other Changes

- Drop support for Python 3.7
    ([#34105](https://github.com/Azure/azure-sdk-for-python/pull/34105))

## 1.0.0b21 (2024-01-16)

### Other Changes

- Update to OTel SKD/API 1.21
    ([#33864](https://github.com/Azure/azure-sdk-for-python/pull/33864))
- Update Django sample
    ([#33834](https://github.com/Azure/azure-sdk-for-python/pull/33834))

## 1.0.0b20 (2024-01-04)

### Other Changes

- Store global instance of `StatsbeatMetric`
    ([#33432](https://github.com/Azure/azure-sdk-for-python/pull/33432))
- Shutdown statsbeat on customer getting 400 error code
    ([#33489](https://github.com/Azure/azure-sdk-for-python/pull/33489))
- Track custom events extension in feature statsbeat
    ([#33667](https://github.com/Azure/azure-sdk-for-python/pull/33667))
- Readme examples are updated with correct imports
    ([#33691](https://github.com/Azure/azure-sdk-for-python/pull/33691))
- Implement distro detection for statsbeat feature
    ([#33761](https://github.com/Azure/azure-sdk-for-python/pull/33761))
- Use empty resource for statsbeat `MeterProvider`
    ([#33768](https://github.com/Azure/azure-sdk-for-python/pull/33768))

## 1.0.0b19 (2023-11-20)

### Bugs Fixed

- Fix deserialization of `TelemetryItem` from local storage
    ([#33163](https://github.com/Azure/azure-sdk-for-python/pull/33163))

## 1.0.0b18 (2023-11-06)

### Bugs Fixed

- Default exception type for blank exceptions
    ([#32327](https://github.com/Azure/azure-sdk-for-python/pull/32327))
- Updated django samples with clearly artificial secret key
    ([#32698](https://github.com/Azure/azure-sdk-for-python/pull/32698))
- Remove metric namespace
    ([#32897](https://github.com/Azure/azure-sdk-for-python/pull/32897))

## 1.0.0b17 (2023-09-12)

### Bugs Fixed

- Handle missing or empty message data
    ([#31944](https://github.com/Azure/azure-sdk-for-python/pull/31944))

## 1.0.0b16 (2023-08-30)

### Features Added

- Export OTel Resource
    ([#31355](https://github.com/Azure/azure-sdk-for-python/pull/31355))
- Use observed timestamp for log record if timetamp is None
    ([#31660](https://github.com/Azure/azure-sdk-for-python/pull/31660))
- Support custom events
    ([#31883](https://github.com/Azure/azure-sdk-for-python/pull/31883))

### Other Changes

- Unpin Opentelemetry SDK/API.
    ([#31253](https://github.com/Azure/azure-sdk-for-python/pull/31253))

## 1.0.0b15 (2023-07-17)

### Features Added

- Upgrading to OpenTelemetry SDK/API 1.19.
    ([#31170](https://github.com/Azure/azure-sdk-for-python/pull/31170))

## 1.0.0b14 (2023-06-09)

### Features Added

- Upgrading to OpenTelemetry SDK/API 1.18.
    ([#30611](https://github.com/Azure/azure-sdk-for-python/pull/30611))

## 1.0.0b13 (2023-04-11)

### Features Added

- Enable AAD Credentials
    ([#28888](https://github.com/Azure/azure-sdk-for-python/pull/28888))
- Upgrading to OpenTelemetry SDK/API 1.17
    ([#29656](https://github.com/Azure/azure-sdk-for-python/pull/29656))
- Updating sdkVersion prefix according to new spec. Using agents folder for marker.
    ([#29730](https://github.com/Azure/azure-sdk-for-python/pull/29730))

## 1.0.0b12 (2023-02-06)

### Features Added

- Add sdkVersion prefix during App Service attach
    ([#28637](https://github.com/Azure/azure-sdk-for-python/pull/28637))
- Correcting sdkVersion prefix
    ([#29227](https://github.com/Azure/azure-sdk-for-python/pull/29227))

### Bugs Fixed

- Update success criteria for requests
    ([#28486](https://github.com/Azure/azure-sdk-for-python/pull/28486))

### Other Changes

- Loosen instrumentation key validation strictness
    ([#28316](https://github.com/Azure/azure-sdk-for-python/pull/28316))
- Disable storage for statsbeat if storage is disabled for exporter
    ([#28322](https://github.com/Azure/azure-sdk-for-python/pull/28322))
- Add UK to eu statsbeats
    ([#28379](https://github.com/Azure/azure-sdk-for-python/pull/28379))
- Update to opentelemetry api/sdk v1.15
    ([#28499](https://github.com/Azure/azure-sdk-for-python/pull/28499))
- Update logging samples import paths to opentelemetry api/sdk v1.15
    ([#28646](https://github.com/Azure/azure-sdk-for-python/pull/28646))

## 1.0.0b11 (2022-12-15)

### Features Added

- Add pre-aggregated standard metrics - requests/duration, dependencies/duration
    ([#26753](https://github.com/Azure/azure-sdk-for-python/pull/26753))
- Add azure-sdk usage to instrumentations statsbeat
    ([#27756](https://github.com/Azure/azure-sdk-for-python/pull/27756))

### Bugs Fixed

- Pinning OpenTelemetry SDK and API to between 1.12 and 1.14 to avoid bug from change in module path. Reverting [#27913]
    ([#27958](https://github.com/Azure/azure-sdk-for-python/pull/27958))
- Pass along sampleRate in SpanEvents from Span
    ([#27629](https://github.com/Azure/azure-sdk-for-python/pull/27629))

## 1.0.0b10 (2022-11-10)

### Bugs Fixed

- Fix missing local storage attribute
    ([#27405](https://github.com/Azure/azure-sdk-for-python/pull/27405))
- Fix offline storage rename
    ([#27414](https://github.com/Azure/azure-sdk-for-python/pull/27414))

## 1.0.0b9 (2022-11-08)

### Features Added

- Add Sampler factory and entry point
    ([#27236](https://github.com/Azure/azure-sdk-for-python/pull/27236))
- Add validation logic to ApplicationInsightsSampler
    ([#26546](https://github.com/Azure/azure-sdk-for-python/pull/26546))
- Change default temporality of metrics to follow OTLP
    ([#26924](https://github.com/Azure/azure-sdk-for-python/pull/26924))

### Breaking Changes

- Rename local storage configuration, change default path
    ([#26891](https://github.com/Azure/azure-sdk-for-python/pull/26891))
- Change default storage retention period to 48 hours
    ([#26960](https://github.com/Azure/azure-sdk-for-python/pull/26960))

### Bugs Fixed

- Fixed sampleRate field in ApplicationInsightsSampler, changed attribute to `_MS.sampleRate`
    ([#26771](https://github.com/Azure/azure-sdk-for-python/pull/26771))

### Other Changes

- Update `README.md`
    ([#26520](https://github.com/Azure/azure-sdk-for-python/pull/26520))

## 1.0.0b8 (2022-09-26)

### Features Added

- Implement success count network statsbeat
    ([#25752](https://github.com/Azure/azure-sdk-for-python/pull/25752))
- Implement all network statsbeat
    ([#25845](https://github.com/Azure/azure-sdk-for-python/pull/25845))
- Implement attach statsbeat
    ([#25956](https://github.com/Azure/azure-sdk-for-python/pull/25956))
- Implement feature statsbeat
    ([#26009](https://github.com/Azure/azure-sdk-for-python/pull/26009))
- Implement instrumentation statsbeat
    ([#26023](https://github.com/Azure/azure-sdk-for-python/pull/26023))
- Implement statsbeat shutdown
    ([#26077](https://github.com/Azure/azure-sdk-for-python/pull/26077))
- Add ApplicationInsightsSampler
    ([#26224](https://github.com/Azure/azure-sdk-for-python/pull/26224))
- Implement truncation logic for telemetry payload
    ([#26257](https://github.com/Azure/azure-sdk-for-python/pull/26257))
- Populate metric namespace with meter instrumentation scope name
    ([#26257](https://github.com/Azure/azure-sdk-for-python/pull/26257))

## 1.0.0b7 (2022-08-12)

### Features Added

- Moved OpenTelemetry `entry_points` to setup.py
    ([#25674](https://github.com/Azure/azure-sdk-for-python/pull/25674))
- Added storage configuration options
    ([#25633](https://github.com/Azure/azure-sdk-for-python/pull/25633))

### Breaking Changes

- Update to OpenTelemetry api/sdk v1.12.0
    ([#25659](https://github.com/Azure/azure-sdk-for-python/pull/25659))

### Bugs Fixed

- Opentelemetry span events have wrong ParentId in Azure Monitor logs
    ([#25369](https://github.com/Azure/azure-sdk-for-python/pull/25369))

## 1.0.0b6 (2022-06-10)

### Features Added

- Added OpenTelemetry entry points for auto-instrumentation of Azure Monitor exporters
    ([#25368](https://github.com/Azure/azure-sdk-for-python/pull/25368))
- Implement log exporter using experimental OT logging sdk
    ([#23486](https://github.com/Azure/azure-sdk-for-python/pull/23486))
- Implement sending of exception telemetry via log exporter
    ([#23633](https://github.com/Azure/azure-sdk-for-python/pull/23633))
- Implement exporting span events as message/exception telemetry
    ([#23708](https://github.com/Azure/azure-sdk-for-python/pull/23708))
- Implement metrics exporter using experimental OT metrics sdk
    ([#23960](https://github.com/Azure/azure-sdk-for-python/pull/23960))

### Breaking Changes

- Update to OpenTelemetry api/sdk 1.12.0rc1
    ([#24619](https://github.com/Azure/azure-sdk-for-python/pull/24619))

## 1.0.0b5 (2021-10-05)

### Features Added

- Support stamp specific redirect in exporters
    ([#20489](https://github.com/Azure/azure-sdk-for-python/pull/20489))

### Breaking Changes

- Change exporter OT to AI mapping fields following common schema
    ([#20445](https://github.com/Azure/azure-sdk-for-python/pull/20445))

## 1.0.0b4 (2021-04-06)

### Features Added

- Add `from_connection_string` method to instantiate exporters
    ([#16818](https://github.com/Azure/azure-sdk-for-python/pull/16818))

- Remove support for Python 3.5
    ([#17747](https://github.com/Azure/azure-sdk-for-python/pull/17747))

## 1.0.0b3 (2021-02-11)

### Breaking Changes

- The package has been renamed to `azure-monitor-opentelemetry-exporter`
    ([#16621](https://github.com/Azure/azure-sdk-for-python/pull/16621))
- Remove `ExporterOptions`
    ([#16669](https://github.com/Azure/azure-sdk-for-python/pull/16669))

### Features Added

- Add azure servicebus samples and docstrings to samples
    ([#16580](https://github.com/Azure/azure-sdk-for-python/pull/16580))
- Support configuration of `api_version` in exporter
    ([#16669](https://github.com/Azure/azure-sdk-for-python/pull/16669))

## 1.0.0b2 (2021-01-13)

### Breaking Changes

- Rename Azure Trace exporter class, only allow connection string configuration
  ([#15349](https://github.com/Azure/azure-sdk-for-python/pull/15349))

- OpenTelemetry Exporter use Resources API to retrieve cloud role props
  ([#15816](https://github.com/Azure/azure-sdk-for-python/pull/15816))

- Change span to envelope conversion to adhere to common schema and other languages
  ([#15344](https://github.com/Azure/azure-sdk-for-python/pull/15344))

- This library is renamed to `azure-opentelemetry-exporter-azuremonitor`.
  ([#16030](https://github.com/Azure/azure-sdk-for-python/pull/16030))

- Fix to only retry upon request error
  ([#16087](https://github.com/Azure/azure-sdk-for-python/pull/16087))

## 1.0.0b1 (2020-11-13)

### Breaking Changes

- This library is renamed to `microsoft-opentelemetry-exporter-azuremonitor`.

## 0.5b.0 (2020-09-24)

- Change epoch for live metrics
  ([#115](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/115))
- Dropping support for Python 3.4
  ([#117](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/117))

## 0.4b.0 (2020-06-29)

- Added live metrics
  ([#96](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/96))
- Remove dependency metrics from auto-collection
  ([#92](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/92))
- Change default local storage directory
  ([#100](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/100))
- Implement proxies in exporter configuration
  ([#101](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/101))
- Remove request failed per second metrics from auto-collection
  ([#102](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/102))

## 0.3b.1 (2020-05-21)

- Fix metrics exporter serialization bug
  ([#92](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/92))

## 0.3b.0 (2020-05-19)

- Implement max size logic for local storage
  ([#74](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/74))
- Remove label sets + add is_remote to spancontext
  ([#75](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/75))
- Adding live metrics manager
  ([#78](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/78))
- Handle status 439 - Too Many Requests over extended time
  ([#80](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/80))
- Fix breaking changes from OT release 0.7b.0
  ([#86](https://github.com/microsoft/opentelemetry-azure-monitor-python/pull/86))

## 0.2b.0 (2020-03-31)

- Initial beta release

## 0.1a.0 (2019-11-06)

- Initial alpha release

# cSpell:enable
