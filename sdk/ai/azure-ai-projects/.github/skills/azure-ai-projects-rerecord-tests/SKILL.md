---
name: azure-ai-projects-rerecord-tests
description: 'Re-record azure-ai-projects pytest service tests with the Test Proxy, verify the recordings in playback with sanitized default values only, scan them for unsanitized secrets, push them to Azure/azure-sdk-assets, and publish the updated assets.json in a draft pull request. WHEN: rerecord tests, re-record tests, record tests, refresh recordings, update test recordings, record new tests, missing recordings in PR validation, recorded tests fail in playback, push recordings. DO NOT USE FOR: sample tests (use azure-ai-projects-record-sample); authoring tests (use azure-ai-projects-author-tests); other packages. INVOKES: pytest, scripts/manage_recordings.py, git, gh CLI.'
argument-hint: 'Test paths or node IDs, and an optional pytest -k expression'
---

# Re-record azure-ai-projects tests

Run from `sdk\ai\azure-ai-projects`. Recording calls live Azure resources and replaces Test Proxy recordings. Never commit `.env`, credentials, access tokens, API keys, recordings, or unsanitized resource identifiers.

Recordings live in the `Azure/azure-sdk-assets` repository, and an `assets.json` file holds the `Tag` that points at them. This package has two: tests under `tests\agents` use `tests\recordings\agents\assets.json`, and all other tests use the package's `assets.json`. The scripts map each test to the right file, and only `assets.json` changes ever reach a pull request.

Use this skill when PR validation reports missing recordings for new tests, for example after `azure-ai-projects-author-tests`; when recorded tests fail in playback after a regeneration or a service change; or to refresh recordings deliberately. Sample tests under `tests\samples` are out of scope; record them with `azure-ai-projects-record-sample`.

## Prerequisites

- PowerShell 7 (`pwsh`), and the package's Python environment with its dev requirements installed.
- Live access: sign in with `az login` (or another credential that `DefaultAzureCredential` accepts), and set the test environment variables in `.env`. The preview lists the names that the selected tests require.
- A branch rebased on the latest `main` or `feature/azure-ai-projects/vnext`, not a detached HEAD.
- To push recordings: membership in the `azure-sdk-write` GitHub group, Git 2.30 or newer, and a Git identity (`user.name` and `user.email`, or `GIT_COMMIT_OWNER` and `GIT_COMMIT_EMAIL` in `.env`).
- To publish `assets.json`: the GitHub CLI (`gh`), signed in.

## 1. Choose the mode and preview

Use the question tool to ask the user to choose one mode; never infer it:

| Mode | Behavior |
| --- | --- |
| `record-and-playback` | Record against live resources, then verify playback even if recording fails. |
| `playback-only` | Verify the local recordings without recording, for example after dropping a recording. |

Then preview without `-Run`. Select tests with paths or pytest node IDs, and optionally a `-k` expression. Pass `-BaseBranch` (`main` or `feature/azure-ai-projects/vnext`) from a topic branch:

```powershell
.\.github\skills\azure-ai-projects-rerecord-tests\scripts\InvokeTestRecording.ps1 `
   -Tests "<test-paths-or-node-ids>" -Keyword "<optional-k-expression>" `
   -Mode "<mode>" -BaseBranch "<base-branch>"
```

The preview groups the collected tests by `assets.json` with their current `Tag`, and lists the required, missing, and empty environment variable names. It runs the recording conflict check for each `assets.json`, and prints the pytest commands with values redacted. It never prints environment values.

If a required name is missing or empty, report it and ask the user to update `.env`; never invent a value. Recording stays blocked until every required name is set.

## 2. Obtain approval

For `record-and-playback`, use the question tool to ask both questions in one call, immediately before recording:

- **Confirm selection:** "Record these `<count>` tests against `<assets.json files>`, with the listed environment variables from `.env`?"
- **Approve recording:** "Start recording now? It calls live Azure resources and replaces Test Proxy recordings."

Don't run unless both answers are `Yes`. `playback-only` needs neither.

## 3. Record and verify

Rerun the previewed command with `-Run`, and for `record-and-playback`, `-ConfirmSelection -ConfirmRecording`.

The script rechecks recording conflicts, stops running Test Proxy processes, and records. During recording, `.env` values for keys of the `envVars` dict in `tests\test_base.py` are passed as pytest options; values for other preparers and the test harness are passed as process environment variables. It then plays back with no `.env` values, so the recordings must work with the sanitized defaults alone, as they do in CI. It reports, for each test, the record and playback outcome and whether its recording changed. It also reports recordings that changed outside the selection, and secret scan findings as `file:line rule` without values.

## 4. Fix only the relevant failures

- **Playback fails after a successful recording:** usually an unsanitized or non-deterministic value. Make the smallest fix: a function-scoped sanitizer or a deterministic input in the test, following `azure-ai-projects-author-tests` conventions. Then preview, ask both approval questions again, and re-record.
- **A recording mustn't be published:** run the `git -C <assets-clone> ...` command that the script prints for that test, then rerun with `playback-only`.
- **Secret scan findings:** fix the sanitizer and re-record. Never edit recordings by hand.
- **Recordings changed outside the selection:** add those tests to the selection, or drop their recordings.

## 5. Push the recordings

Ask the user with the question tool: "Push the recordings of these tests to Azure/azure-sdk-assets and update `assets.json`?" If they approve, rerun with the same selection:

```powershell
.\.github\skills\azure-ai-projects-rerecord-tests\scripts\InvokeTestRecording.ps1 `
   -Tests "<test-paths-or-node-ids>" -Keyword "<optional-k-expression>" `
   -Mode "playback-only" -BaseBranch "<base-branch>" -Run -Push -ConfirmPush
```

It verifies playback again, and refuses to push unless every selected test passes, or if the scan reports findings or a recording outside the selection changed. It pushes with `scripts\manage_recordings.py` and confirms each push by the changed `Tag`, because that script doesn't report push failures in its exit code.

## 6. Publish assets.json

Preview, then ask the user with the question tool whether to publish, and rerun with `-ConfirmPublish`:

```powershell
.\.github\skills\azure-ai-projects-rerecord-tests\scripts\OpenRecordingsPullRequest.ps1 -BaseBranch "<base-branch>"
```

From `main` or `feature/azure-ai-projects/vnext`, it commits the updated `assets.json` files to a new `rerecord/azure-ai-projects/<timestamp>` branch, and opens a draft pull request from the repository template. From a topic branch with an open pull request, such as the pull request that added the tests, it commits to that branch and pushes, which updates the pull request. It refuses to publish if anything other than an `assets.json` `Tag` changed. It never force-pushes, and it never marks a pull request ready for review.

## 7. Report

Report the mode and selection; each `assets.json` file with its old and new `Tag`; the per-test record and playback outcomes; the environment variable names used and the missing or empty ones, never their values; the secret scan result; and the push and pull request results. Report unselected steps as `not run`. Never claim recordings were published unless the push changed the `Tag`.

## Scripts

`InvokeTestRecording.ps1` orchestrates the workflow. It uses `ResolveTestRecordings.ps1` to collect the tests, and to map each one to its `assets.json`, its recording file, and the environment variables that its preparers require. It uses `FindRecordingSecrets.ps1` for the secret scan. `OpenRecordingsPullRequest.ps1` publishes `assets.json`. The workflow reuses `GetEnvironmentFileVariables.ps1`, `ResetRecordingState.ps1`, and `TestRecordingGitConflicts.ps1` from `azure-ai-projects-record-sample`. Use the lower-level scripts only to diagnose the orchestrator.

The Pester tests in `tests\` use the legacy Pester 3 syntax:

```powershell
Invoke-Pester -Script .\.github\skills\azure-ai-projects-rerecord-tests\tests
```
