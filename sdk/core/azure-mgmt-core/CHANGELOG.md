# Release History

## 1.6.1 (Unreleased)

### Features Added

- Added experimental ARM external evaluation enabled by default on SDK-built ARM clients (opt out with `disable_external_evaluation=True`), re-entering the same ARM pipeline from the start while bypassing external evaluation, with synchronous/asynchronous policies, scope-aware acquisition at API version `2026-07-01`, and exact serialized JSON preservation.
- Added `PolicyTokenAcquisitionError` to preserve buffered acquisition responses and evaluation details beneath the original ARM 403, including HTTP 2xx responses without a valid token.
- Added `create_policy_token_provider` and `create_async_policy_token_provider` to bind reusable default callbacks to a separate Policy client's acquisition method.

### Bugs Fixed

- `ARMPolling` now includes the `azure-asyncoperation` header in the continuation token to ensure proper LRO rehydration.

## 1.6.0 (2025-07-02)

### Other Changes

- `ARMChallengeAuthenticationPolicy` adopt `on_challenge` in `BearerTokenCredentialPolicy` of `azure-core` to support complete CAE challenges.
- Python 3.8 is no longer supported. Please use Python version 3.9 or later.

## 1.5.0 (2024-10-31)

### Features Added

- Added helper function `get_arm_endpoints` to get the ARM endpoint and credential scopes from the cloud setting.

## 1.4.0 (2023-04-06)

### Features

- Added AuxiliaryAuthenticationPolicy

### Other Changes

- Rename "DEFAULT_HEADERS_WHITELIST" to "DEFAULT_HEADERS_ALLOWLIST". Added a backward compatible alias.

## 1.3.2 (2022-08-11)

### Other Changes

- Updated mindep about `azure-core` from `1.23.0` to `1.24.0`

## 1.3.1 (2022-06-14)

### Other Changes

- Updated mindep about `azure-core` from `1.15.0` to `1.23.0`

## 1.3.0 (2021-07-01)

### Features

- Support CAE

## 1.3.0b3 (2021-06-07)

### Changed

- Updated required `azure-core` version

## 1.3.0b2 (2021-05-13)

### Changed

- Updated required `azure-core` version

## 1.3.0b1 (2021-03-10)

### Features

- ARMChallengeAuthenticationPolicy supports bearer token authorization and CAE challenges

## 1.2.2 (2020-11-09)

### Bug Fixes

- Fixed bug to allow polling for PATCH long-running-operation.

## 1.2.1 (2020-10-05)

### Bug Fixes

- Fixed bug to allow polling in the case of parameterized endpoints with relative polling urls  #14097

## 1.2.0 (2020-07-06)

### Bug Fixes

- The `allowed_header_names` property of ARMHttpLoggingPolicy now includes the management plane specific
allowed headers  #12218

### Features

- Added `http_logging_policy` property on the `Configuration` object, allowing users to individually
set the http logging policy of the config  #12218

## 1.1.0 (2020-05-04)

### Features

- Info logger now logs ARM throttling information  #10940


## 1.0.0 (2020-04-09)

### Features

- Internal refactoring of polling on top of azure-core 1.4.0

## 1.0.0b1 (2020-03-10)

- Preview 1 release
