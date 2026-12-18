# RLE preview SDK installation

This directory publishes the approved `azure-ai-projects[rle]` wheel manifest
and a standalone installer. No GitHub credentials or sample checkout are required.
Run the installer in the Python environment where you want to use the SDK.

## Version 2.7.19b1 (breaking preview release)

This release is classified as breaking for coordinated RLE preview upgrades.
It adds optional `max_episode_steps` to synchronous/asynchronous HTTP Execute
Rollout and V4 sessions, while preserving `group_number`. The new argument itself
is additive: omission and `None` do not send a value or change existing behavior.
Explicit values must be positive signed-32-bit integers; booleans are rejected.

Gym/OpenEnv resolves the explicit request, then the published environment
default, then 32. The service also enforces its operator-owned ceiling, which
defaults to 120; over-limit requests fail rather than being clamped. Matching
regional service support is required. This is not a Harbor agent-timeout or
grading change.

Upgrade each Python environment explicitly:

```powershell
python install_rle_sdk.py --version 2.7.19b1
```

The installer selects this version by default after this change merges into
`rle-releases`, but does not force upgrades of existing installations. There is
no SDK breaking-update enforcement flag. Consumers upgrading from older SDKs
must retain the V4-only migration: remove `protocol_version` and
`server_managed_token_renewal` arguments. Prior versions remain available as
explicit pins.

The wheel is built from merged source commit
`f8cafe406619461929e719f62dcfc8a531418194`. Python sources match that commit after
Windows line-ending normalization; the only content override is the staged
package version, `2.7.19b1`. It is 610528 bytes with SHA-256
`631095afe203d3a3163b8974dbba37525fca8a03bd6208bcbf738c76074690f7`.
It retains headerless V4, 256-call admission, existing deadlines, bounded result
downloads and no-execution-replay recovery.

Managed training must pin this immutable wheel and checksum in its consuming
recipe, rebuild the command-job environment, and explicitly select that rebuilt
environment before using the field. This artifact-only publication does not
deploy backend support, update recipe dependencies, rebuild images, run paid
training, or publish to PyPI.

## PowerShell

```powershell
Invoke-WebRequest -Uri https://raw.githubusercontent.com/Azure/azure-sdk-for-python/rle-releases/sdk/ai/azure-ai-projects/rle/install_rle_sdk.py -OutFile install_rle_sdk.py
python install_rle_sdk.py
```

## macOS / Linux

```bash
curl -fsSL https://raw.githubusercontent.com/Azure/azure-sdk-for-python/rle-releases/sdk/ai/azure-ai-projects/rle/install_rle_sdk.py -o install_rle_sdk.py
python3 install_rle_sdk.py
```

The installer reads the public [manifest](registry.json), downloads only the
selected wheel, verifies SHA-256, and installs it with the `rle` extra.
It uses an explicit public manifest URL, so it can run from any directory.

Version selection follows `--version`, then `AZURE_AI_PROJECTS_VERSION`, then
the manifest's `latest`. Pin an exact version listed in the manifest with:

```powershell
python install_rle_sdk.py --version 2.7.16b1
```

Unavailable versions and checksum mismatches fail installation; there is no
fallback. `--requirements` optionally installs a caller-supplied requirements
file; no requirements file is needed for standalone SDK installation.

## Version 2.7.2b1

This preview adds an optional renewable `finetune_credential` to
`get_rollout_client()` and `AsyncRolloutClient`. The project credential remains
the primary user identity. The optional fine-tuning identity is sent separately
in `x-ms-finetune-identity` on every WebSocket handshake and recovery lookup;
direct SDK customers can omit it. Socket renewal respects the earlier token
expiry, and credential failures never silently remove this identity. A separate
fine-tuning credential cannot be combined with `server_managed_token_renewal=True`.
Existing admission, graceful drain, and no-replay recovery behavior is preserved.

The wheel is built from SDK source commit
`77052fe2e3d73eb8c26ce565db16b38dc64f451e` in
`sujit-kamireddy/azure-sdk-for-python`, with only the staged package version
changed from `2.7.0b7` to `2.7.2b1`. Existing wheel versions and checksums are
preserved. Live dual-token gateway/training qualification remains incomplete;
this artifact is a preview, not a PyPI release.

## Version 2.7.3b1

This preview adds optional queued V3 rollout transport:
`get_rollout_client(..., protocol_version="v3")`. Explicit V3 negotiates only
`rle.execute-rollout.v3`, with no legacy fallback. Omitting `protocol_version`
preserves legacy v2/v1 defaults; synchronous/asynchronous HTTP operations are
unchanged. The project credential remains primary and the optional renewable
`finetune_credential` remains separate, with the earlier token expiry bounding
connection lifetime.

The SDK owns durable acceptance/state/progress/terminal delivery, bounded
admission, original-ID attachment recovery, received sequence cursors and
authenticated result retrieval. Connection expiry is checked before each
submission; recovery preserves deadlines and never replays ambiguous execute
commands. Safe opaque `ftjob-` IDs, including managed 32-hex IDs, are preserved
unchanged within the service's 991-character limit.

The wheel is built from merged SDK source
`4f82d3c33e5e55614aeb167bce2ff1980ceba64e` in
`sujit-kamireddy/azure-sdk-for-python`, with only the staged package version
overridden from `2.7.0b7.dev20261104+queuedv3.3` to `2.7.3b1`.
The wheel is 600811 bytes with SHA-256
`a3823cc9e9e9386746523137db58a6ff00833f41aa60cec281bee374085a66d8`.
Existing wheel versions and checksums are preserved; this is distribution,
not an upstream source merge or a PyPI publication.

Version `2.7.3b1` remains available; to pin explicitly:

```powershell
python install_rle_sdk.py --version 2.7.3b1
```

Installing this preview does not enable V3 automatically: callers must opt in.
Image rebuild/selection and service qualification are separate work; this
publication does not run cloud jobs, deploy resources or change permissions.

## Version 2.7.4b1

This preview fixes queued V3 result retrieval for Foundry workspace names such
as `account-name@project-name@AML`. The service encodes `@` as `%40` in result
references; the SDK now accepts that encoding instead of raising
`InvalidRolloutResultReference` after execution completes. Other encoded
characters remain rejected. Original-project authentication, rollout-ID checks,
disabled redirects and no execution replay are preserved. No V4 backend or
protocol selection is required.

The wheel also includes the already-merged grading-context additions from
source PR #9.

The wheel is built from merged SDK source
`1e8d9b3e338b936b1b6ac14248cd7b086ced9433` in
`sujit-kamireddy/azure-sdk-for-python`, including source PR #14, with only the
staged package version overridden from `2.7.0b7.dev20261104+queuedv3.4` to
`2.7.4b1`. The wheel is 602347 bytes with SHA-256
`fb99412bfd393ee04cc6575515c5fc2ea3400a9ba85ecc14dd2fa545b99636e1`.
All 102 queued V3 offline tests passed against an isolated installation of
this wheel. Live gateway or training qualification was not performed.

Version `2.7.4b1` remains available for explicit installation. Existing
environments and training images must install a fixed version or be rebuilt
to consume the fix. This is not a PyPI publication.

## Version 2.7.5b1

This preview adds opt-in V4 completion-to-HTTP result delivery:
`get_rollout_client(..., protocol_version="v4")`. The socket carries a small
completion notification; the SDK fetches the complete stored result using an
authenticated HTTP GET at the original project endpoint. Downloads do not
block the socket receiver, preserve the original deadline, and never replay
rollout execution.

V4 result downloads default to **32 MiB (33,554,432 bytes)**. Callers can
increase or decrease the per-call budget with
`execute_rollout(..., max_response_bytes=64 * 1024 * 1024)`. A
`RolloutResultTooLarge` error reports the configured limit, bytes observed,
rollout ID, and an example override. The rollout has completed; only result
retrieval failed. Full responses are buffered and parsed in memory, so choose
a limit appropriate for the calling process.

Omitting `protocol_version` preserves legacy defaults. V3 and legacy result
budgets remain 8 MiB, and the WebSocket payload limit remains 8 MiB. V4 requires
a backend that supports `rle.execute-rollout.v4`; installing this wheel does not
deploy or enable backend support. The typed result exposes the current
`rollout_graph` field and retains legacy `rollout` support.

The wheel is built from merged SDK source
`4dfc1b984da6fae96b68969c302f7e7286501976` in
`sujit-kamireddy/azure-sdk-for-python`, including source PR #13 and the earlier
V3 Foundry reference fix from PR #14. Only the staged package version is
overridden to `2.7.5b1`. The wheel is 603721 bytes with SHA-256
`5f31c171ba3459210d676cade5f77772795559f179d0d23b60deae1a2e3a46bf`.
All 402 offline rollout and model tests passed against an isolated installation
of this wheel. Packaged Python files match the pinned merged source except for
the release version.

Version `2.7.5b1` remains available for explicit installation. This is an RLE
preview distribution, not a PyPI publication.
No live gateway/training qualification, backend deployment, or image rebuild
is included.

## Version 2.7.6b1

This preview makes **V4 the default** for asynchronous `get_rollout_client()`
and direct `AsyncRolloutClient` construction. Completion notifications trigger
authenticated HTTP retrieval of the full typed result. The configurable result
download budget remains 32 MiB; use
`execute_rollout(..., max_response_bytes=64 * 1024 * 1024)` to increase it.

**A V4-capable backend is required.** Failed negotiation is an explicit error,
with no silent fallback or execution replay. Explicit `protocol_version="v3"`
retains V3. Explicit `protocol_version=None` retains legacy v2/v1, and is
required when using legacy-only `server_managed_token_renewal=True`.
Synchronous and asynchronous one-shot `rle.execute_rollout()` still default
to HTTP. Earlier V3 result-reference fixes are included.

The wheel is built from merged SDK source
`401b1615119282243d460387c5b26f6a8f174fac` in
`sujit-kamireddy/azure-sdk-for-python`, including source PR #16. Only the staged
package version is overridden to `2.7.6b1`. The wheel is 604062 bytes with SHA-256
`16c237b9e7b6f923c975a13b61c17c34006589239ade7d72a516a673f1e137db`.
All 404 offline rollout and model tests passed against an isolated installation
of this wheel. Packaged Python files match the pinned merged source except for
the release version.

Version `2.7.6b1` remains available for explicit installation.
This is an RLE preview distribution, not a PyPI publication.
Backend deployment, live gateway/training qualification and consumer image
rebuilds are separate work.

## Version 2.7.7b1

This preview adds optional per-rollout model sampling defaults to
`SamplingOptions`: `max_completion_tokens`, `temperature`, `top_p`, `top_k`,
and `seed`. Pass `sampling=SamplingOptions(...)` to HTTP or shared-session
`execute_rollout()` calls. Explicit model-request values override these
defaults; service/provider ceilings and remaining model context still apply.
Training capture requires neutral `top_p=1` and `top_k=-1` or `0`. Provider
support varies, and a seed does not guarantee reproducibility.

V4 remains the default for asynchronous rollout sessions, with authenticated
full-result retrieval and the configurable 32 MiB download budget. Explicit
V3/legacy selections and one-shot HTTP defaults are unchanged.

The wheel is built from merged SDK source
`ead8557db7474a94c38d3fce3564e249642c3da6` in
`sujit-kamireddy/azure-sdk-for-python`, including source PR #11. Only the staged
package version is overridden to `2.7.7b1`. The wheel is 604885 bytes with SHA-256
`09319d1f7a5a2889677c03ac9ca952fd89913d93a80f441e9fbf52611b30f470`.
All 406 offline rollout and model tests passed against an isolated installation
of this wheel, including sampling serialization over HTTP and WebSocket.
Packaged Python files match the pinned merged source except for the release
version.

The registry selects `2.7.7b1` as `latest`, preserving all seven earlier
versions and checksums. This is an RLE preview distribution, not a PyPI
publication. Backend deployment, live gateway/training qualification and
consumer image rebuilds are separate work.

## Version 2.7.8b1

This preview adds optional top-level `phase="train"` or `phase="eval"` to
rollout requests, synchronous/asynchronous HTTP operations, and shared async
rollout clients. Omitted values remain absent; invalid values fail before
submission. A backend that accepts the phase field is required.

Legacy terminal failures preserve an explicit boolean retry hint on
`RLERolloutError.retryable`. Missing/nonboolean hints and unknown outcomes
remain nonretryable. Queued V3/V4 dependency `cause.retryable=true` does not
authorize fresh execution and never sets this terminal retry property.
The SDK does not automatically replay executions.

The wheel also includes merged model/renderer catalog preflight and bounded
structured queued failure causes. V4 defaults, protected full-result retrieval,
dual credentials, admission at 32, and original-ID attachment remain unchanged.

The wheel is built from merged SDK source
`6cdd9afe512e826355a861338c2b0179d0cf7fb1` in
`sujit-kamireddy/azure-sdk-for-python`, including source PR #18. Only the staged
package version is overridden to `2.7.8b1`. The wheel is 612970 bytes with SHA-256
`eba805b4d5a7e8d665328903fe23bb865738bd43985462ab09a4aa278d9476b6`.
All 595 offline rollout/model tests passed against an isolated installation
of this wheel. All 63 packaged Python files match the merged source except
for the release version, and all nine registry wheels pass integrity and
checksum validation.

At publication, the registry selected `2.7.8b1` as `latest`, preserving all eight earlier
versions and checksums. This is an RLE preview distribution, not a PyPI
publication. Backend deployment, live gateway/training qualification and
consumer image rebuilds are separate work.

## Version 2.7.9b1

This preview isolates invalid queued V3/V4 event payloads when the SDK can
trust their rollout correlation. Only the affected call fails; unfinished
sibling calls and subsequent work remain usable. Malformed optional structured
failure causes are omitted with a safe diagnostic instead of replacing the
original terminal error or failing sibling rollouts.

Diagnostics contain fixed validation categories and validated rollout IDs,
not full frames, credentials, trajectories or terminal error text. Admission
at 32, deadlines, authentication, existing transport defaults and no execution
replay remain unchanged. Nullable/optional cause-schema alignment and recovery
changes for untrustworthy framing/correlation are not included.

The candidate wheel is built from SDK source commit
[`c31afd0fd325f73fd4ab781a6b0c8833e92a7c28`](https://github.com/sujit-kamireddy/azure-sdk-for-python/commit/c31afd0fd325f73fd4ab781a6b0c8833e92a7c28)
in [source PR #19](https://github.com/sujit-kamireddy/azure-sdk-for-python/pull/19),
with only the staged package version overridden to `2.7.9b1`.
Source PR #19 must receive human review and merge before this candidate is
published.

The wheel is 613555 bytes with SHA-256
`a586a2c1e42746f192dde209056e717d3a7a3e842dfc16359095d4c34eac7486`.
An isolated installation passed 804 offline RLE/rollout/model tests, with two
tests skipped. All 63 packaged Python files match the pinned source except
for the release version, dependency requirements are unchanged, and all ten
registry wheels pass integrity and checksum validation.

The prepared registry selects `2.7.9b1` as `latest`, preserving all nine
earlier versions and entries. This is an RLE preview distribution, not a
PyPI publication. Backend deployment, live gateway/training qualification
and consumer image rebuilds are separate work.

## Version 2.7.10b1

This preview increases shared rollout client admission from 32 to **64 concurrent
calls per client** and the default post-admission timeout from 1860 to **5400
seconds (90 minutes)**. Explicit per-call timeout overrides remain supported.
Waiting for admission does not consume the timeout; connection establishment,
execution, recovery and result retrieval retain the original deadline.
Reconnecting does not reset that deadline, and execution is not replayed.
Response-size limits and authentication are unchanged.

The wheel is built from merged source commit
[`b72356f901a9f9436db4678152f00355c2e009ab`](https://github.com/sujit-kamireddy/azure-sdk-for-python/commit/b72356f901a9f9436db4678152f00355c2e009ab)
in [source PR #20](https://github.com/sujit-kamireddy/azure-sdk-for-python/pull/20),
with only the staged package version overridden to `2.7.10b1`.
It is 613669 bytes with SHA-256
`bb6e9fba3b3ff50858e1f09df2e66a963aa5b8611cadb5a38cb18f00a83bf38b`.

An isolated installation passed 432 offline rollout tests, and all 92 release-tool
tests passed. All 63 packaged Python files match the merged source except for the
release version, dependencies are unchanged, and all 11 registry wheels pass
integrity and checksum validation. The 10 previous registry entries are preserved.

Merging this artifact change into `rle-releases` selects `2.7.10b1` as `latest`.
This is an RLE preview distribution, not a PyPI publication, backend deployment
or live training qualification. Existing Python environments and consumer images
must install the new wheel to receive these defaults; explicit timeout overrides
in callers continue to take precedence.

## Opt-in grader-error preview 2.7.11b1

This separately versioned preview packages the merged grader-error propagation
changes from [source PR #15](https://github.com/sujit-kamireddy/azure-sdk-for-python/pull/15)
on top of the published 2.7.10b1 source. Queued failures expose a bounded
caller-facing `RLERolloutError.service_message` and structured `cause`, together
with rollout/attempt/sequence correlation and original-ID attachment recovery.
Raw grader tracebacks and stderr are not added to durable events. Loom and
final-job reporting still require the matching consumer changes.

Built from merged SDK source `b72356f901a9f9436db4678152f00355c2e009ab`,
with only the staged package version overridden to `2.7.11b1`. All packaged
Python files match the published 2.7.10b1 wheel except `_version.py`; grader
support was already included in prior previews. The 64-call admission limit,
90-minute default post-admission timeout, explicit timeout overrides,
model/renderer preflight, isolated queued validation, V4 defaults and
no-execution-replay behavior are retained. Dependencies are unchanged.

The wheel is 613669 bytes with SHA-256
`f1214543c48ff13996e04b31800134410ce97967da585d7cecb660cf673422a9`.
All eleven published registry entries and wheels are preserved, and `latest`
remains `2.7.10b1`. Select `--version 2.7.11b1` explicitly after this artifact
PR is merged. This is not a PyPI publication, backend deployment or consumer
image rebuild.

## Version 2.7.13b1

This preview increases shared rollout-client admission to **128 concurrent calls
per client**, and the default V4 HTTP result-download budget to **64 MiB
(67,108,864 bytes)**. The existing 90-minute default post-admission timeout,
explicit timeout/response-size overrides, authentication, original-ID recovery
and no-execution-replay behavior are preserved. Legacy/V3 response budgets and
the 8 MiB WebSocket frame limit are unchanged.

The wheel is built from merged source commit
[`122db8d9d508c058832939a21223b0c557c912d5`](https://github.com/sujit-kamireddy/azure-sdk-for-python/commit/122db8d9d508c058832939a21223b0c557c912d5)
in [source PR #22](https://github.com/sujit-kamireddy/azure-sdk-for-python/pull/22),
with only the staged package version overridden to `2.7.13b1`.
It retains the changes already included in 2.7.10b1/2.7.11b1, without including
the unmerged optional `group_number` change. Version `2.7.12b1` is reserved by
[a separate release PR](https://github.com/Azure/azure-sdk-for-python/pull/49997).

SHA-256:
`96f21104f215da6486dcec4fb9ba9203186f28bbfbc40824441b677e1e7d3324`.
An isolated installation passed 527 offline rollout/release-tool tests. All
63 packaged Python files match the merged source except for the release version,
dependency requirements are unchanged, and all 13 registry wheels pass integrity
and checksum validation. All 12 historical entries and wheels are preserved.

Merging this artifact change into `rle-releases` selects `2.7.13b1` as `latest`.
This is an RLE preview distribution, not a PyPI publication, backend deployment
or live training qualification. Existing environments and consumer images must
install this wheel to receive the new defaults.

## Version 2.7.14b1

This preview adds optional typed `HarnessConfiguration.opencode` settings for
Harbor OpenCode rollouts: package version, context/output limits, temperature,
compaction and built-in web tools. Settings survive synchronous/asynchronous HTTP
and shared-session requests. Invalid settings fail before submission; omitted
settings preserve existing behavior. Explicit `false` and zero temperature are
retained. Web-tool switches are not a network-isolation policy.

The wheel is built from merged source commit
[`3b5b08277bc0ad7e1f943483f614cfc8f9ed5299`](https://github.com/sujit-kamireddy/azure-sdk-for-python/commit/3b5b08277bc0ad7e1f943483f614cfc8f9ed5299)
in [source PR #23](https://github.com/sujit-kamireddy/azure-sdk-for-python/pull/23),
with only the staged package version overridden to `2.7.14b1`.
It retains the 128-call admission limit, 90-minute default post-admission timeout,
64 MiB V4 result-download budget and explicit caller overrides.

The wheel is 611286 bytes with SHA-256
`080f5837574a9ada452847721944b3807b1bc1a6468bd0f18318e6d426cf17c1`.
An isolated installation passed 734 offline rollout/model tests; all 92
release-tool tests passed. All 63 packaged Python files match the pinned merged
source except for the release version, dependencies are unchanged, and all 14
registry wheels pass metadata, integrity and checksum validation. The 13
historical entries and wheels are preserved.

The new settings require matching service and Harbor worker support in the
selected region, including all serving replicas. An SDK upgrade alone does not
enable that support. Older HTTP backends reject the unknown `opencode` field;
there is no automatic region detection or fallback. Training support for these
harness settings is deferred.

Merging this artifact change into `rle-releases` selects `2.7.14b1` as `latest`.
This is an RLE preview distribution, not a PyPI publication, backend deployment
or live Harbor/training qualification. Existing Python environments and consumer
images must install the new wheel to consume it.

## Version 2.7.15b1

This preview adds typed OpenCode provider timeout settings through
`rle.OpenCodeProviderOptionsConfiguration`:

```toml
[harness.opencode.options]
header_timeout = false
chunk_timeout = 60000
```

Each optional timer accepts `false` to disable it, or positive integer
milliseconds up to `2147483647`. Omitted timers retain the configured adapter's
disabled defaults. Explicit settings override task/image provider options and
survive sync/async HTTP and queued/WebSocket requests. Invalid values and unknown
keys fail before submission. Overall rollout and agent deadlines are unchanged.
Legacy runs without OpenCode configuration and other provider options are
unchanged.

The wheel is built from merged SDK source
`4fd10fee5eeaeb83c3be7e785f6aec1d3288be94` in
`sujit-kamireddy/azure-sdk-for-python`, including source PR #24. Only the staged
package version is overridden to `2.7.15b1`; historical wheels remain available.
The wheel is 611875 bytes with SHA-256
`ea576faaa8ce5d584783fc2f1f9b56513ae7ee9d1eec43d46e7438a927d52a3f`.

The installed-wheel offline rollout/model suite and release-tool suite passed
all 857 tests. All 63 packaged Python files match the pinned source except for
the release version; dependencies are unchanged. All 15 registry wheels pass
metadata, integrity and checksum validation, and all 14 historical entries and
wheels are preserved.

The selected region requires matching service and Harbor worker support.
Installing this SDK does not deploy that support or modify existing Python
environments or consumer images. Training support for these harness settings
remains deferred. Merging this artifact change into `rle-releases` selects
`2.7.15b1` as `latest`. This is an RLE preview distribution, not a PyPI
publication or live backend qualification.

## Version 2.7.16b1

This preview adds optional `OpenCodeConfiguration.steps`, the native OpenCode
primary-agent iteration allowance. Values must be positive integers up to
`2147483647`; booleans, zero and other invalid values fail before submission.
The value survives synchronous/asynchronous HTTP and queued/WebSocket requests.
Omitting it preserves existing behavior.

This is not a hard rollout-wide model-call cap. Native final-step behavior
depends on the OpenCode version, and new user input starts a fresh allowance.
Training support for these harness settings remains deferred.

The wheel is built from merged source commit
[`a96c824ae17eee477b40dcdbf6212ec204de8ec5`](https://github.com/sujit-kamireddy/azure-sdk-for-python/commit/a96c824ae17eee477b40dcdbf6212ec204de8ec5),
including [source PR #25](https://github.com/sujit-kamireddy/azure-sdk-for-python/pull/25).
Only the staged package version is overridden to `2.7.16b1`.
It retains the existing OpenCode configuration/provider timers, 128-call
admission limit, 90-minute default post-admission timeout, 64 MiB V4
result-download budget, explicit caller overrides and no-execution-replay behavior.

The wheel is 616690 bytes with SHA-256
`17bcb6e2eb134874d7cbdbfbcd9825821e5b96712ea02cfaa10292ddf149fa3e`.
The isolated installed-wheel rollout/model and release-tool suites passed all
1014 tests. All 63 packaged Python files match the pinned source except for
the release version; dependencies are unchanged. All 16 registry wheels pass
metadata, integrity and checksum validation, and all 15 historical entries and
wheel bytes are preserved.

Matching service and Harbor worker support is required in the selected region.
This artifact-only release does not deploy that support, rebuild consumer images,
or qualify live rollouts/training. Static analysis was not rerun and this does not
claim source-hosted checks passed. Merging this change into `rle-releases` selects
`2.7.16b1` as `latest`; existing environments must install the new wheel to use it.
This is an RLE preview distribution, not a PyPI publication.

## Version 2.7.17b1

This preview raises V4 rollout admission from 128 to 256 outstanding calls
per client. To use the full limit, the target deployment must support
header-less V4 and have matching WebSocket attachment and execution capacity.
The low-level recipe does not need a run ID for this change.

The asynchronous rollout client now uses V4 only and retrieves completed
results over HTTP. Remove the `protocol_version` and
`server_managed_token_renewal` arguments when upgrading. Direct HTTP rollout
operations are unchanged.

The wheel is built from merged source commit
`97391af6945451976241303019b5b1601f4fbbc0`, with only the staged SDK package
version overridden. This release becomes `latest` when merged to
`rle-releases`. Verify backend support in your region before upgrading;
`2.7.16b1` remains available as an explicit pin.

## Version 2.7.18b1

This preview adds optional top-level `group_number` to synchronous/asynchronous
HTTP Execute Rollout and shared V4 sessions. Nonnegative signed-64-bit integers,
including zero, are preserved; omission and `None` do not send the field. This is
rollout metadata, not a model sampling parameter or a Capture Proxy change.

The candidate is built from source PR #21 commit
`6891afd742b146262e28e183ed3c613420179225`, which integrates current fork main.
That source PR remains unmerged; only the staged package version is overridden.
The wheel retains headerless V4-only sessions, 256-call admission, the 90-minute
post-admission timeout, 64 MiB result downloads, and OpenCode configuration,
provider timers and native step allowances from the current source.

The wheel is 609831 bytes with SHA-256
`7480d8affb4bd73540d04a79a9388e9618f3a69e88f79c0c26ea10232e6bad64`.
All 63 packaged Python files match the pinned source except the version override.
The isolated installed-wheel HTTP, V4, queued and socket suites passed 438 tests,
including group metadata together with OpenCode settings. All 17 previously
published registry entries and wheel bytes are preserved; this replaces the
unpublished 2.7.12b1 candidate from the same release PR.

Merge the source PR and qualify the consuming recipe before production use.
Merging this artifact PR selects `2.7.18b1` as `latest`; it is not a PyPI release,
backend deployment, image rebuild or live training qualification. The regional
service must support headerless V4; remove the obsolete `protocol_version` and
`server_managed_token_renewal` arguments when upgrading.
