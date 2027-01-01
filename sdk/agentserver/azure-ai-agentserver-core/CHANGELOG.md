# Release History

## 2.4.0 (2026-12-14)

### Features Added

- Defer enabled resilient tasks during memory snapshot capture when
  `FOUNDRY_MEMORY_SNAPSHOT_ENABLED=true`. Allow submissions from
  `after_restore_handler` and start automatic recovery after the callback.
  Cold startup and protocol-specific opt-out are unchanged.

### Bugs Fixed

- Report the platform's public session name in HTTP and WebSocket telemetry.
  Preserve it across resumed and recovered durable tasks without changing
  handler-visible session IDs, response headers, or durable task keys.
- Preserve recoverable work across restore retries and shutdown, and prevent
  duplicate task execution during concurrent recovery and submission.
- Omit exception details from invocation telemetry when sensitive-data capture
  is disabled, and preserve explicit Agent Card identity on A2A spans.

### Other Changes

- Stable release of the 2.4.0 preview series. See the preview entries below
  for more details on the memory snapshot and task recovery changes.

## 2.4.0b1 (2026-12-02)

### Features Added

- Apply protocol-specific runtime requirements to deferred snapshot activation,
  preserving independent Invocations/Responses opt-in and owning-host recovery
  callback bindings.
- Allow decorated task submission inside `after_restore_handler`, preparing the
  session-bound TaskManager before the callback and starting automatic recovery
  only after application dependencies are ready.
- Separate process-side task registration from session-bound task activation.
  `FOUNDRY_MEMORY_SNAPSHOT_ENABLED=true` defers enabled tasks during capture until
  after-restore; absent or false keeps ordinary cold startup. Resilience opt-out
  remains disabled for both initialization paths. Preserve
  best-effort recovery, checkpoint initialization phases by restore ID, wait for
  owned workers to stop before incompatible configuration rollback, and stop
  managers created after startup at shutdown.

### Bugs Fixed

- Omit exception details from streaming and HTTP invocation error telemetry when
  sensitive-data capture is disabled. Use Core's configured capture policy when
  available, with an environment-variable fallback for older Core versions.
- Track task identity throughout inline start/run claims and positional active-
  run lookup, preventing recovery from dispatching work before claim registration.
- Coordinate same-task producers across lease claims and worker registration,
  preventing duplicate execution when inline lookup follows a committed recovery
  claim whose provider response is still pending. Nested calls from the same
  producer remain reentrant, and cancelled waiters release their admission.
- Unpublish incompatible prepared task runtimes before failed or cancelled
  restore configuration rollback, even when no workers started, preventing
  subsequent submissions from using the failed provider or session binding.
- Interrupt blocked recovery reads when shutdown begins, so admission can drain
  before scanner cancellation while accepted creates and claims settle safely.
  Host shutdown signals an activating manager before waiting for the serialized
  manager lock, so a blocked after-restore recovery read cannot stall cleanup.
- Wait for cancelled task workers during host teardown while a restore rollback is
  still pending, so their async cleanup cannot observe session or provider
  configuration reverted underneath it. Preserve unfinished records and inputs
  before shutdown wakes workers, so a failed restore can recover them on retry.
  Ordinary shutdown otherwise stays non-joining.
- Keep the lease instance consistent with live task workers and accepted
  submissions across compatible in-place restores with a new restore ID.
  Idle runtimes without owned task work still rotate their lease instance.
- Validate live provider overrides before publishing restored configuration or
  rotating lease identity, and defer accepted task callers cancelled during
  initial watchdog setup before their handlers start.
- Reject live session GUID changes before rotating lease identity, prevent
  steering dispatch across shutdown bookkeeping, and defer queued/promoted
  steering callers without removing their recoverable inputs.
- Include agent identity and the resolved default task directory in runtime
  compatibility, preventing rollback from retaining incompatible lease owners
  or providers rooted in an overridden home directory.
- Close task admission during manager shutdown and settle accepted submissions
  before worker snapshots, preventing cancellation cleanup from launching
  untracked child tasks.
- Quiesce failed-restore workers before provider configuration rollback even
  when the session ID/GUID is unchanged, preserving their original task records
  and allowing retries with omitted provider overrides.
- Rebuild inactive task providers when hydrated configuration changes, and
  recreate disposed runtimes for cached restore requests without replaying
  completed application callbacks.
- Preserve sanitized lifecycle error responses when required restore cleanup
  fails, retaining pending rollback state for retry.
- Preserve environment and configuration rollback snapshots across failed
  restore cleanup retries so sparse overrides retain the captured baseline.
- Retry interrupted restore rollback cleanup before activating a replacement
  TaskManager, retaining queued-input reconciliation handles across transient
  storage failures.
- Reset task startup admission when reusing a host across sequential lifespans.
- Reconcile interrupted steering transitions before restore rollback completes,
  retaining queued work as recoverable without dispatching a new turn.
- Preserve unfinished task records and saved inputs when failed restore
  activation stops workers before rolling back session configuration.
- Keep the lease instance stable on same-restore retries, retain worker and
  lease handles until workers finish, and defer steering execution during
  rollback while keeping queued input eligible for recovery.
- Close internally created hosted task providers and their credentials before
  discarding a stopped TaskManager after failed restores or inactive provider
  replacement, keeping the manager for a cleanup retry if the close fails.
  Ordinary host shutdown closes after cancelled workers finish. Injected
  providers remain caller-owned.
- Let handlers start during the ordinary shutdown grace period so they can defer
  with `ctx.exit_for_recovery()`, instead of cancelling retried or accepted work
  before dispatch and deleting one-shot records. Rollback cleanup still retains
  that work without dispatching it.
- Release the lease of a steering input staged during ordinary shutdown, making
  it recoverable without waiting for lease expiry.

## 2.3.1b1 (2026-11-02)

### Features Added

- Added `FOUNDRY_LIFECYCLE_TOKEN`. Hosted snapshot lifecycle endpoints require
  a matching `x-foundry-lifecycle-token` request header. Hosted requests return
  `403` when the token is not configured and `401` when the presented token
  does not match.
- Added `FOUNDRY_LIFECYCLE_ALLOW_UNAUTHENTICATED=true` as a temporary
  compatibility switch for hosted platforms that have not provisioned the
  lifecycle token.
- Added `FOUNDRY_SESSION_ENV_ALLOWED_KEYS` for platform-declared, comma-separated
  session environment override names.

### Breaking Changes

- Snapshot lifecycle endpoints are no longer registered when the process is not
  running in a Foundry-hosted environment and neither `FOUNDRY_LIFECYCLE_TOKEN`
  nor `FOUNDRY_LIFECYCLE_ALLOW_UNAUTHENTICATED=true` is set. Local or
  self-hosted deployments that rely on the endpoints must set the token or
  explicitly opt in to unauthenticated access.
- Before upgrading a hosted deployment to the `2.3.1b1` beta, provision
  `FOUNDRY_LIFECYCLE_TOKEN` and send the matching lifecycle header, or explicitly
  set `FOUNDRY_LIFECYCLE_ALLOW_UNAUTHENTICATED=true` for temporary compatibility.
- `session_env_overrides` on after-restore requests are now validated as a
  whole: keys must match `^[A-Za-z_][A-Za-z0-9_]*$` and be at most 256
  UTF-8 bytes, values are capped at 32 KiB of UTF-8, aggregate overrides are
  capped at 256 KiB, at most 256 entries are accepted, and request bodies are
  capped at 1 MiB. Names that control loaders, interpreters, process startup,
  proxies, TLS trust, telemetry export, or platform identity are rejected.
  Task-provider configuration that the restore flow itself governs
  (`FOUNDRY_AGENT_NAME`, `FOUNDRY_PROJECT_ENDPOINT`, `AGENTSERVER_TASKS_BACKEND`,
  `AGENTSERVER_STATE_ROOT`, `HOME`) is exempt from that rule but remains subject
  to the allowed-key check below. Proxy names ending in `_PROXY` are denied case-insensitively, as are
  credential-bearing names containing `KEY`, `SECRET`, `TOKEN`, `PASSWORD`,
  `CREDENTIAL`, or `CONNECTION_STRING`. Other names must be a session ID or
  GUID, resource attributes, have existed in the startup environment, or be
  declared through `FOUNDRY_SESSION_ENV_ALLOWED_KEYS`. Hosted platforms must
  declare every additional session-scoped key that can be absent at startup
  before upgrading. Any violation rejects the request before environment or
  session state is changed.

### Bugs Fixed

- Preserve explicit Agent Card name and version attributes on spans emitted
  by the `Azure.AI.AgentServer.A2A` instrumentation scope. Other spans retain
  the existing Foundry deployment identity enrichment.

### Other Changes

- Hardened lifecycle endpoint authentication and environment-variable
  validation. The hosted-environment flag is captured once at startup and no
  longer re-read from the process environment.

## 2.3.0 (2026-10-29)

### Features Added

- Add one percent-encoded `foundry.original_subject` member containing the full
  quoted dictionary to custom Foundry baggage for baggage-only model attribution.
  The experimental `model_attribution_headers` helper accepts optional existing
  per-call headers, preserving unrelated dimensions without mutating defaults
  and replacing or clearing competing subject assertions.

### Breaking Changes

- Removed the internal `EXPERIMENTAL_LINK_MESSAGE` constant. When using
  `azure-ai-agentserver-responses`, upgrade it to `2.4.0` or later alongside
  Core; older Responses compatibility shims require the removed constant.

### Bugs Fixed

- Removed the broken documentation link from experimental API warnings and docstrings.
- Stop emitting standalone subject headers on outbound model calls while
  preserving platform-to-container ingress parsing.
- Remove stale subject baggage even when a malformed member has properties before
  its value, while preserving unrelated baggage order, encoding, and duplicates.
- Reject subject tuples over 256 characters and merged baggage over 1024
  characters rather than forwarding oversized model-attribution baggage.
- Place the subject before unrelated baggage so bounded transport normalization
  cannot displace the attribution member.

### Other Changes

- Stable release of the 2.3.0 preview series, including the protocol-scoped task
  runtime and recovery protections described in the preview entries below.

## 2.3.0b2 (2026-10-26)

### Features Added

- Added immutable `FoundryOriginalSubject` assertions and invocation-local
  `FoundryAgentRequestContext.original_subject` with an explicit, model-only
  `model_attribution_headers()` helper for the proposed `x-ms-original-subject`
  dictionary contract. The assertions do not establish identity proof or change
  model authentication; model integration remains an explicit per-call opt-in.
  Both the assertions class and header helper are marked experimental.
- Added protocol-scoped task-runtime startup requests so protocol hosts can
  obtain scoped `TaskManager` access without mutating the process-wide
  resilient-task switch. This prevents one protocol's enablement from
  activating another protocol in a mixed host.

### Bugs Fixed

- Preserve host-owned recovery callbacks and task options when loading
  process-wide task descriptors at startup.
- Exclude protocol-disabled task functions before startup, periodic or inline
  recovery can reclaim their leases or dispatch their handlers.
- Require explicit owning-host registration for protocol-internal recovery
  callbacks instead of importing them into unrelated managers.
- Treat a persisted task function identity as authoritative before recovery
  cleanup or reclaim. Legacy callback fallback applies only when that
  identity is absent.

## 2.3.0b1 (2026-10-15)

### Features Added

- Added `AgentServerHost.readiness_handler` for replacing the default
  `GET /readiness` response with application-specific readiness logic. When no
  handler is registered, the existing healthy response remains unchanged.
- Added the private `POST /_agent/before-snapshot` and
  `POST /_agent/after-restore` lifecycle endpoints, with equivalent
  `POST /_before_snapshot` and `POST /_after_restore` aliases, for safely
  capturing and restoring hosted agent processes. Applications can register
  `before_snapshot_handler` and `after_restore_handler` callbacks; lifecycle
  calls are serialized and idempotent, and restored session environment
  overrides are applied before the after-restore callback runs. Protocol
  subclasses can extend the lifecycle through protected hooks without
  bypassing the host's required hydration and rollback behavior. Later
  materializations reset omitted overrides to their captured values and expose
  the restored session through the ambient request context during callbacks.
  Environment-backed `AgentConfig` values are refreshed in place before
  callbacks run, and `AgentSessionContext` is marked experimental.

### Bugs Fixed

- Preserve an observed final terminal marker before recovery-time TTL
  compaction, keeping closed replay logs closed across subsequent restarts.
- Retain replay backing ownership through deletion: keep POSIX inode locks
  until unlink and Windows sidecar locks until log removal. Acquire Windows
  ownership before opening the log, reject stale or replaced locked descriptors,
  and retry cleanup without unlinking a successor's backing file.
- Release owned replay-file and writer-lock resources on every rehydration
  failure, including callback errors and cancellation. Surface cleanup errors
  with their original failure context and retain exact registry cleanup owners
  when resource release must be retried.
- Fail closed after compaction replaces the log but cannot establish a usable
  writer. Retire stale handles, reject further writes, wake subscribers with an
  explicit error, and reacquire ownership before deleting a failed replacement.
  Keep the original writer usable when preparation fails before replacement.
- Open existing replay logs in non-creating mode during cold lookup and
  compaction reopen, preventing concurrent removal from recreating an empty
  log. Preserve explicit creation and propagate backing-lock acquisition errors.
- Delete cold file-backed replay logs without deserializing their events, so
  malformed logs remain removable after restart. Preserve locking and retryable
  cleanup when file access, lock acquisition, or removal fails.
- Apply explicit task-list limits to the total returned records for both hosted
  and local providers, clamped to 100. Keep omitted or `None` limits as complete
  enumeration so recovery and response-ownership scans include every page.
- Reclaim per-ID stream lifecycle locks after their last holder or waiter exits,
  including cancellation, without splitting concurrent lookup, creation, or deletion.
- Enumerate every matching local durable task when no listing limit is
  requested, matching hosted task enumeration. Reject missing or repeated
  hosted continuation cursors instead of returning an incomplete task list.
- Restore existing file-backed replay logs during stream lookup and deletion
  after restart without creating absent logs. Serialize lookup, creation, and
  deletion for the same stream ID within the registry.
- Propagate replay-file deletion failures without installing a successful
  deletion tombstone, allowing cleanup to be retried.
- Make Windows replay lock-file removal failures retryable without closing
  an already-released file descriptor or reporting successful deletion.

### Other Changes

- Removed the experimental marker (docstring note and one-time runtime warning)
  from the resilient task public APIs (`TaskContext`, `TaskRun`, `@task`,
  `@multi_turn_task`, `set_resilient_tasks_enabled`, task exceptions, and
  retry policy).
- Changed the default SSE keep-alive interval to 15 seconds. Set
  `SSE_KEEPALIVE_INTERVAL=0` to disable keep-alive comments.

## 2.2.0 (2026-09-23)

### Other Changes

- Stable release promoting the 2.2.0 preview series. No functional changes since 2.2.0b2.

## 2.2.0b2 (2026-09-23)

### Features Added

- Added `flush_spans_async`, a non-blocking variant of `flush_spans` that
  offloads the blocking `TracerProvider.force_flush` to a worker thread so it
  does not stall the asyncio event loop, and `schedule_flush_spans`, a
  fire-and-forget helper that flushes in the background without delaying the
  caller. Background flushes are coalesced: at most one runs at a time and
  concurrent requests collapse into a single follow-up flush, so the work does
  not grow with the request rate. Async flushes drain queued or running exports
  before propagating request cancellation. Both helpers are marked
  `@experimental`.

### Other Changes

- `azure-ai-agentserver-responses` 2.2.0b2 requires this release for the
  non-blocking span flush helpers.

## 2.2.0b1 (2026-09-03)

### Features Added

- Added `AgentConfig.session_guid`, populated from the platform-owned
  `FOUNDRY_AGENT_SESSION_GUID` environment variable for hosted session
  incarnation identity.

### Other Changes

- Changed the default Azure Monitor trace sampling rate to 100%. Explicit OpenTelemetry sampler environment variables continue to take precedence.
- Disabled Azure SDK, HTTPX, Requests, urllib, and urllib3 instrumentation by default. Pass `instrumentation_options` to `configure_observability` to enable individual libraries.

## 2.1.0 (2026-08-24)

### Other Changes

- Added compatibility bounds to runtime and development dependencies so installation cannot silently resolve to incompatible releases.

## 2.1.0b2 (2026-08-18)

### Other Changes

- Updated the hosted task provider's `Foundry-Features` opt-in header from `Routines=V1Preview` to `Routines=V2Preview` to align with the `agentserver-persistence` contract. #48617

## 2.1.0b1 (2026-08-11)

### Features Added

- `FoundryStateStore` now uses a file-backed local fallback when AgentServer is not hosted, and item operations accept an explicit `call_id` for forwarding recovered durable work outside the original request context.

### Breaking Changes

- The resilient task subsystem is now **strictly opt-in**. `AgentServerHost`
  constructs the `TaskManager` only when resilient tasks are enabled via
  `set_resilient_tasks_enabled(True)` (or a protocol option that maps to it,
  e.g. the responses `resilient_background`). Previously the manager was always
  constructed and a declared `@task` / `@multi_turn_task` implicitly enabled the
  startup recovery scan. Now, declaring a task does **not** turn the subsystem
  on: with the switch off, `get_task_manager()` raises `TaskManagerNotInitialized`
  and `.run()` / `.start()` cannot run a task. Existing apps that rely on `@task`
  must call `set_resilient_tasks_enabled(True)` (before host startup) to keep
  durable tasks and crash recovery. Plain servers that use no tasks are
  unaffected and continue to pay nothing.
- Removed `TaskMetadata`, `TaskContext.metadata`, and `TaskRun.metadata`.
  Durable application state now belongs in an explicit `FoundryStateStore`
  and no longer shares task lifecycle PATCHes or lease renewal. Typed task
  inputs may carry a top-level `call_id`, which the framework restores in
  `FoundryAgentRequestContext` for every handler attempt.

## 2.0.0 (2026-08-05)

### Other Changes

- Promoted `azure-ai-agentserver-core` to GA.

## 2.0.0b11 (2026-08-05)

### Features Added

- Added a shared `experimental` decorator for marking Agent Server preview feature surfaces with docstring notes and one-time runtime warnings. The resilient task primitive and Foundry storage public APIs are now marked experimental.

### Breaking Changes

- Removed the unused public `AgentServerHost.sse_keepalive_stream` helper.

### Other Changes

- The per-turn task `timeout` hard ceiling was raised from **1 day** to **7 days**. The default when unset is still **1 day**; a supplied value may now raise the per-turn budget up to 7 days. A value greater than 7 days (or a negative value) is still rejected at registration (`ValueError`, fail-fast, not clamped). This remains a per-turn cap only — multi-turn chains still live indefinitely across turns (the budget resets each turn).

## 2.0.0b10 (2026-07-31)

### Features Added

- Added public `MiddlewareFactory` and `StreamContent` typing aliases for host middleware and streaming helpers.
- Added `set_resilient_tasks_enabled` / `resilient_tasks_enabled` to `azure.ai.agentserver.core.tasks` — a process-global switch (default off) that force-enables the resilient `TaskManager`'s startup recovery scan even before any durable task is declared (useful when tasks are registered lazily after startup).

### Bugs Fixed

- `AgentServerHost` no longer makes a blocking hosted task-store `list()` round-trip (plus credential-token acquisition) at startup unless resilient tasks are actually in use. The `TaskManager` is still constructed so `get_task_manager()` and `.run()` / `.start()` keep working, but its network-backed **startup recovery scan** now runs only when **either** at least one durable task (`@task` / `@multi_turn_task`) has been declared **or** `set_resilient_tasks_enabled(True)` was called. Apps that use tasks keep automatic crash recovery with no code change; plain servers (e.g. invocations-only hosts) no longer pay tens of seconds of startup latency for a scan that has nothing to recover.
- Cleaned up `AgentServerHost` public signatures so inherited middleware typing does not expose Starlette private type aliases.

## 2.0.0b9 (2026-07-28)

### Features Added

- Added Agent Server-managed OTLP/gRPC export when `OTEL_EXPORTER_OTLP_PROTOCOL=grpc` is configured.
- Task-record schema cleanup: framework-reserved wire keys in the persisted task record no longer carry a leading `_` (e.g. the `task_name` tag; the `schema_version` / `last_input_id` / `turn_started_at` / `retry_attempt` / `steering` payload keys; the `input` / `steering_input_<seq>` / `output` attachment keys) — only the `__attachment_ref__` discriminator keeps its marker. The `source` stamp now includes `hosting_environment` (from `FOUNDRY_HOSTING_ENVIRONMENT`), and the payload now carries a `schema_version` (currently `"1"`). Tasks persisted before this change (lacking `payload.schema_version`) are deleted rather than recovered by the recovery scan.
- Added a **resilient task primitive** for building long-running agents that survive container restarts, out-of-memory kills, and redeployments. Decorate an async function with `@task` (one-shot) or `@multi_turn_task` (multi-turn conversations); the framework persists task state to a task store and automatically recovers and re-invokes in-flight work after a crash. Available from `azure.ai.agentserver.core.tasks`, with `TaskContext`, `TaskRun`, configurable retries (`RetryPolicy`), cancellation, steering, and a typed exception set (`TaskFailed`, `TaskCancelled`, `TaskConflictError`, `TaskManagerNotInitialized`, and others). See the [Resilient Task Developer Guide](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/agentserver/azure-ai-agentserver-core/docs/tasks-guide.md).
- Added an **event streaming** API (`azure.ai.agentserver.core.streaming`) for publishing incremental task output to one or more subscribers, with in-memory and file-backed buffering and live or replay delivery. This makes it straightforward to serve Server-Sent Events (SSE) responses that a client can disconnect from and resume. See the [Streaming Developer Guide](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/agentserver/azure-ai-agentserver-core/docs/streaming-guide.md).
- Exposed `resolve_state_subdir(name)` on the public `azure.ai.agentserver.core` surface. It resolves an on-disk state subdirectory (e.g. `"tasks"`, `"streams"`, `"responses"`) under the shared agent-server state root (`AGENTSERVER_STATE_ROOT`, or `~/.agentserver` when unset), so protocol packages persist state under the same operator-controlled root.

### Other Changes

- `streams.use_file_backed_replay(...)` now has ergonomic defaults so the common case is a single call supplying only `cursor_fn`: `storage_dir` defaults to `resolve_state_subdir("streams")` (a `streams` directory under the agent-server state root, alongside `tasks`), `ttl_seconds` defaults to 600 (10 minutes), and serialization defaults to JSON.
- File-backed replay streams now sanitize the stream id before using it as an on-disk filename: well-formed ids (`[A-Za-z0-9._-]`, no `.`/`..` segment) are used verbatim, and any id containing a path separator or other unsafe character is SHA-256 hash-encoded to an `h_<hex>` filename so it can never escape the storage directory or collide with another stream. The file-backed terminal sentinel is now written as `{"__terminal__": true}` (the non-durable `emit_time` field was dropped; close-time is best-effort on rehydration).
- The per-attachment value cap was raised from 2 MiB to **10 MiB** (per-input payloads spill into `task.attachments`). The 1 MB `task.payload` budget, the inline-promotion thresholds (`_input` 200 KiB, steering input 20 KiB), and the 20-attachments-per-task limit are unchanged.
- `@task` / `@multi_turn_task` now require an explicit `name=` (the stable recovery/identity anchor); the previous `func.__qualname__` fallback is removed because it silently rebound task identity when a handler was renamed or moved, orphaning in-flight tasks. Omitting `name` (or passing whitespace) now raises `ValueError` at decoration.
- The per-turn task `timeout` now defaults to **1 day** when unset (previously unbounded) and enforces **1 day as a hard ceiling** — a larger or negative value is rejected at registration (`ValueError`). This caps a single handler invocation only; multi-turn chains still live indefinitely across turns (the budget resets each turn).
- A caller-supplied `input_id` on `Task.start` / `Task.run` (and the multi-turn equivalents) is now validated against the same charset/length pattern as `task_id`; an invalid id raises `ValueError` before any provider call.
- `RetryPolicy` now enforces hard caps at construction (fail-fast, not clamped): `max_attempts` must be 1–10 and `max_delay` must be 0–1 hour; out-of-range values raise `ValueError`. The zero-argument module-level presets (`exponential_backoff()`, `fixed_delay()`, `linear_backoff()`) now match their `RetryPolicy.<preset>()` classmethod values so retry cadence is identical across the Python and .NET implementations.
- Added `azure-core` as a dependency, and a `hosted` optional-dependencies extra (pulling in `azure-identity`) for hosted-agent deployments.
- `resolve_graceful_shutdown_timeout()` now honors the `AGENTSERVER_GRACEFUL_SHUTDOWN_TIMEOUT_SECONDS` environment variable, letting operators shorten shutdown so task checkpoints can flush before long-running requests finish.
- Added diagnostic logging (logger `azure.ai.agentserver.streaming`) to the event-streaming subsystem covering stream creation/deletion, crash-recovery rehydration of file-backed streams, and corruption/lock-contention failures, to aid debugging in production.

## 2.0.0b8 (2026-07-22)

### Features Added

- Added `azure.ai.agentserver.core.storage`, the protocol-neutral Foundry durable state-store layer. `FoundryStateStore.get_or_create(name, ...)` is the primary entry point -- an async classmethod that resolves (or creates, on first use) the store in one call. Store-level operations act on the bound store: `get()` (its descriptor), `update(...)` (its mutable `description` / `tags`), and `delete()` (the whole store, cascade-deleting every item). Item operations are explicit and consistently named: `create_item`, `set_item`, `get_item`, `delete_item`, `list_keys`. Store names are path-encoded with base64url on the wire, store-level `item_ttl_seconds` is configured once at create, optional `user_isolation` is declared at store create, and trusted callers may delegate end-user partitioning with `user_id` (`x-ms-user-id`). Response bodies (`StateStore`, `StateStoreItem`, `StateStoreItemRef`, `DeletedStateStore`, `DeletedStateStoreItem`, `StateStoreItemKey`) are typed model classes generated from a formal TypeSpec contract, not hand-written dataclasses. See the [Durable State Store Guide](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/agentserver/azure-ai-agentserver-core/docs/state-store-guide.md).

### Bugs Fixed

- Fixed span attribute enrichment under `opentelemetry-sdk` >= 1.43.0, where `span._attributes` became a `BoundedAttributes` (backed by `._dict`) that no longer supports item assignment. Enrichment now resolves the backing store so agent identity attributes are written on both older and newer OpenTelemetry SDKs.

## 2.0.0b7 (2026-06-28)

### Features Added

- Container protocol version `2.0.0` support: added the platform identity header constants `x-agent-user-id` (`USER_ID`) — the global, cross-agent per-user partition key — and `x-agent-foundry-call-id` (`FOUNDRY_CALL_ID`) — the opaque per-request call identifier — to the `_platform_headers` module.
- Added `FOUNDRY_AGENT_ID` environment variable support exposing the agent's stable GUID via `AgentConfig.agent_guid` and the `resolve_agent_guid()` helper.
- Added a request-scoped platform context: `FoundryAgentRequestContext`, `get_request_context()`, `set_request_context()`, and `reset_request_context()`. Protocol packages bind the inbound per-request call ID and user ID so that handler code (and the SDK HTTP pipeline) can read them. `FoundryAgentRequestContext.platform_headers()` builds the headers to forward on outbound Foundry 1P calls — the per-request call ID only; `x-agent-user-id` is **not** forwarded (it is not accepted/trusted by 1P services and is used only for container-side state partitioning).

### Breaking Changes

- Replaced the `x-agent-user-isolation-key` / `x-agent-chat-isolation-key` header constants (`USER_ISOLATION_KEY` / `CHAT_ISOLATION_KEY`) with `x-agent-user-id` (`USER_ID`) and `x-agent-foundry-call-id` (`FOUNDRY_CALL_ID`) per container protocol version `2.0.0`.

## 2.0.0b6 (2026-06-12)

### Bugs Fixed

- Populated agent metadata when operation IDs are zeroed so agent metadata remains available for telemetry and downstream processing.
- Suppressed noisy observability/exporter INFO logs by default in tracing setup while preserving DEBUG visibility when explicitly enabled.

## 2.0.0b5 (2026-05-25)

### Bugs Fixed

- Fixed the blueprint telemetry attribute key name from `gen_ai.agent.blueprint.id` to `microsoft.a365.agent.blueprint.id` to align with A365 schema and cross-SDK behavior.

## 2.0.0b4 (2026-05-21)

### Features Added

- Added `_platform_headers` module with cross-cutting protocol header name constants (`x-request-id`, `x-platform-server`, `x-agent-session-id`, `x-platform-error-source`, `x-platform-error-detail`, and others). Protocol packages now import shared header name strings from core instead of maintaining their own copies.
- Added `TraceContextMiddleware` — a lightweight pure-ASGI middleware that propagates W3C trace context (`traceparent`, `tracestate`) and baggage from incoming HTTP requests. Any spans created by downstream frameworks (e.g. MAF / agent-framework) are automatically children of the caller's trace without additional framework spans.
- Added `enable_sensitive_data` parameter to `configure_observability()` to control whether prompts, tool arguments, and results are recorded in telemetry. Respects `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` environment variable.
- Added A365 tracing export support — when `FOUNDRY_HOSTING_ENVIRONMENT` and `FOUNDRY_AGENT365_TRACING_ENABLED` are set, telemetry is exported via the A365 observability pipeline.
- Added `resolve_agent_id()`, `resolve_agent_blueprint_id()`, and `resolve_agent_tenant_id()` config helpers for new Foundry environment variables (`FOUNDRY_AGENT_INSTANCE_CLIENT_ID`, `FOUNDRY_AGENT_BLUEPRINT_CLIENT_ID`, `FOUNDRY_AGENT_TENANT_ID`).
- Added `gen_ai.agent.blueprint.id` and `microsoft.tenant.id` span attributes to the `FoundryEnrichmentSpanProcessor`.
- `AgentConfig.ws_ping_interval` — new field resolved from the `WS_KEEPALIVE_INTERVAL` environment variable (auto-injected by AgentService into hosted-agent containers). `0` disables; negative/non-finite values raise `ValueError` at startup. `AgentServerHost._build_hypercorn_config` wires this into Hypercorn's `websocket_ping_interval` so any protocol package serving WebSocket routes inherits keep-alive without per-package wiring.

### Breaking Changes

- Removed `request_span()` method from `AgentServerHost`. Trace context propagation is now handled automatically by `TraceContextMiddleware`.

## 2.0.0b3 (2026-04-22)

### Features Added

- `RequestIdMiddleware` — pure-ASGI middleware that sets an `x-request-id` response header on every response. The request ID is resolved from the OpenTelemetry trace ID, an incoming `x-request-id` header, or a generated UUID (in that priority). The resolved value is stored in ASGI scope state under the well-known key `agentserver.request_id` for use by sibling protocol packages. Automatically wired into `AgentServerHost`.

## 2.0.0b2 (2026-04-17)

### Features Added

- Startup configuration logging — `AgentServerHost` lifespan now emits three INFO-level log lines at startup: platform environment (agent name, version, port, session ID, SSE keep-alive), connectivity (project endpoint and OTLP endpoint masked to scheme://host, Application Insights configured flag), and host options (shutdown timeout, registered protocols). Sensitive values (Application Insights connection string) are never logged.
- `InboundRequestLoggingMiddleware` — pure-ASGI middleware wired automatically by `AgentServerHost` that logs every inbound HTTP request. Logs method, path (no query string), status code, duration in milliseconds, and correlation headers (`x-request-id`, `x-ms-client-request-id`). Status codes >= 400 are logged at WARNING; unhandled exceptions are logged as status 500 at WARNING. OpenTelemetry trace ID is included when an active trace exists.
- Inbound request logs now include `trace-id` extracted from the W3C `traceparent` header, even when no OTel span is active at middleware level. Previously the trace-id was only available after the endpoint handler created a request span.

### Bugs Fixed

- Fixed duplicate console log output when a `StreamHandler` was already present on the root logger (e.g. from `logging.basicConfig()` or framework setup). The SDK now detects any existing `StreamHandler` before adding its own, not just its sentinel-marked handler.

## 2.0.0b1 (2026-04-14)

This is a major architectural rewrite. The package has been redesigned as a lightweight hosting
foundation. Protocol implementations that were previously bundled in this package have moved to
dedicated protocol packages (`azure-ai-agentserver-responses`, `azure-ai-agentserver-invocations`).
See the [Migration Guide](https://github.com/Azure/azure-sdk-for-python/blob/main/sdk/agentserver/azure-ai-agentserver-core/MigrationGuide.md)
for upgrading from 1.x versions.

### Breaking Changes

- **Package split**: All Responses API protocol types (models, handler decorators, SSE streaming)
  have moved to `azure-ai-agentserver-responses`. All Invocations protocol types have moved to
  `azure-ai-agentserver-invocations`. This package now contains only the shared hosting foundation.
- **`FoundryCBAgent` removed**: Replaced by `AgentServerHost`, a Starlette subclass that IS the
  ASGI app (no separate `.app` property or `register_routes()`).
- **`AgentRunContext` removed**: Protocol packages provide their own context types
  (`ResponseContext` in Responses, `request.state` in Invocations).
- **`TracingHelper` class removed**: Replaced by module-level functions (`request_span`,
  `end_span`, `record_error`, `trace_stream`) for a simpler functional API.
- **`AgentLogger` / `get_logger()` removed**: Use `logging.getLogger("azure.ai.agentserver")`
  directly, or rely on the SDK's automatic console logging setup.
- **`ErrorResponse.create()` removed**: Replaced by `create_error_response()` module-level function.
- **Health endpoint renamed**: `/healthy` → `/readiness`.
- **OpenTelemetry is now a required dependency** (was optional `[tracing]` extras in 1.x).
- **Environment variables changed**: `AGENT_LOG_LEVEL` and `AGENT_GRACEFUL_SHUTDOWN_TIMEOUT` are
  no longer read from `Constants`. Use the `log_level` and `graceful_shutdown_timeout` constructor
  parameters instead.

### Features Added

- `AgentServerHost` base class with built-in health probe (`/readiness`), graceful shutdown
  (configurable timeout), and Hypercorn-based ASGI serving.
- Cooperative mixin inheritance for multi-protocol composition — a single server can host both
  Responses and Invocations endpoints.
- Automatic OpenTelemetry tracing with Azure Monitor and OTLP exporters.
- `configure_observability` constructor parameter for overridable logging + tracing setup.
  Console `StreamHandler` is attached to the root logger by default so user `logging.info()`
  calls are visible without any extra configuration.
- `request_span()` context manager for creating request-scoped OTel spans with GenAI semantic
  convention attributes.
- `end_span()`, `record_error()`, `flush_spans()`, `trace_stream()` public functions for
  protocol SDK tracing lifecycle.
- `set_current_span()` / `detach_context()` for explicit OTel context management during
  streaming, ensuring child spans are correctly parented.
- `AgentConfig` dataclass for resolved configuration from environment variables (Foundry agent
  name, version, project ID, session ID, etc.).
- `create_error_response()` utility for standard error envelope JSON responses.
- `build_server_version()` for constructing `x-platform-server` header segments.
- HTTP access logging with configurable format via `access_log` and `access_log_format`
  constructor parameters.

## 1.0.0b1 (2025-11-07)

### Features Added

First version
