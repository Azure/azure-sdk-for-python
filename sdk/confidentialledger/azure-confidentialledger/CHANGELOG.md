# Release History

## 2.0.0b5 (2026-12-07)

### Features Added

- Updated to API version `2027-02-01-preview`.
- Added optional `include_pending` keyword to `list_ledger_entries` to include pending entries in the result.

## 2.0.0b4 (2026-10-09)

### Features Added

- Updated to API version `2026-02-23`.
- Added user-defined functions support including `create_user_defined_endpoint`, `get_user_defined_endpoint`, and related operations.
- Added user-defined roles support including `create_user_defined_role`, `update_user_defined_role`, `get_user_defined_role`, and `delete_user_defined_role`.
- Added `create_or_update_ledger_user`, `delete_ledger_user`, `get_ledger_user`, and `list_ledger_users` operations.
- Added redirect URL caching for write operations to reduce latency.

### Breaking Changes

- Removed the `azure.confidentialledger.certificate` namespace and the `ConfidentialLedgerCertificateClient`. Use the `azure-confidentialledger-certificate` package to access this client.
- Changed the input parameter on `create_user_defined_role` and `update_user_defined_role` from a list of roles to a `Roles` model.
- `get_user_defined_role()` returns a `Roles` model instead of a list of roles.

### Bugs Fixed

- Hardened receipt dictionary normalization.

## 2.0.0b3 (2026-06-05)

### Features Added

- Added redirect URL caching for write operations (POST/PUT/PATCH/DELETE). After the first redirect from the load balancer, subsequent writes go directly to the primary node, significantly reducing latency.
- Enforced a stricter redirect destination policy: redirects are only followed when the target uses HTTPS, has the same effective port, and the host is the original ledger host or one of its subdomains (e.g. an individual node). Redirects that downgrade to HTTP, change the port, or point to sibling ledgers, parent domains, unrelated hosts, or look-alike suffix domains are now rejected and never followed or cached.

### Bugs Fixed

- Fixed missing `disable_redirect_cleanup=True` in the async client, which could cause authentication failures on redirects.
- Replaced `assert` statements in receipt verification with explicit checks raising `ValueError`. This prevents validation from being silently skipped when Python is run with the `-O` (optimize) flag, which strips `assert` statements.

## 2.0.0b2 (2026-01-29)

### Bugs Fixed

- Fixed authentication failure on HTTP redirects by preserving sensitive headers during service-managed redirects within the Confidential Ledger endpoint.

## 2.0.0b1 (2025-10-20)

### Features Added

- Added models.

### Breaking Changes

- Changed the input parameter on `create_user_defined_role` from a list of roles to a `Roles` model.
- Changed the input parameter on `update_user_defined_role` from a list of roles to a `Roles` model.
- `get_user_defined_role()` returns a `Roles` model instead of a list of roles.
- Removed the `azure.confidentialledger.certificate` namespace and the `ConfidentialLedgerCertificateClient` (see the `azure-confidentialledger-certificate` package to access client).

### Other Changes

- Added new dependency `azure-confidentialledger-certificate`.

**The `ConfidentialLedgerCertificateClient` can now be used through the `azure-confidentialledger-certificate` package.**

## 1.2.0b1 (2025-04-23)

### Features Added

- Add and manage custom roles with the `update_user_defined_role`, `get_user_defined_role` and `delete_user_defined_role` methods
- Add and manage ledger users with the `create_or_update_ledger_user`, `delete_ledger_user`, `get_ledger_user` and `list_ledger_users` methods
- Add and manage programmable endpoints with the `create_user_defined_endpoint` and `get_user_defined_endpoint` methods
- A user can now be associated with more than one role
- Added user defined functions support for ledger API

### Other Changes

- A user can now be associated with more than one role
- Replace legacy azure core http response import with the one from azure.core.rest
- Developers should opt to use the `*_ledger_user` methods over the `*_user` methods to manage users. The older APIs will be deprecated in the future.

## 1.1.1 (2023-08-01)

### Bugs Fixed

- Allow some `ResourceNotFoundError` occurrences in `begin_wait_for_commit` to account for unexpected loss of session stickiness. These errors may occur when the connected node changes and transactions have not been fully replicated.

## 1.1.0 (2023-05-09)

### Features Added

- Add `azure.confidentialledger.receipt` module for Azure Confidential Ledger write transaction receipt verification.
- Add `verify_receipt` function to verify write transaction receipts from a receipt JSON object. The function accepts an optional, keyword-only, list of application claims parameter, which can be used to compute the claims digest from the given claims: the verification would fail if the computed digest value does not match the `claimsDigest` value present in the receipt.
- Add `compute_claims_digest` function to compute the claims digest from a list of application claims JSON objects.
- Add sample code to get and verify a write receipt from a running Confidential Ledger instance.
- Update README with examples and documentation for receipt verification and application claims.

### Other Changes

- Add dependency on Python `cryptography` library (`>= 2.1.4`)
- Add tests for receipt verification models and receipt verification public method.
- Add tests for application claims models and digest computation public method.

## 1.0.0 (2022-07-19)

GA Data Plane Python SDK for Confidential Ledger.

### Bugs Fixed

- User ids that are certificate fingerprints are no longer URL-encoded in the request URI.

### Breaking Changes

- Removed all models. Methods now return JSON directly.
- `sub_ledger_id` fields are now named `collection_id`.
- `azure.confidentialledger.identity_service` has been renamed to `azure.confidentialledger.certificate`.
- `ConfidentialLedgerIdentityServiceClient` is now `ConfidentialLedgerCertificateClient`.
- `post_ledger_entry` has been renamed to `create_ledger_entry`.

### Other Changes

- Python 2.7 is no longer supported. Please use Python version 3.7 or later.
- Convenience poller methods added for certain long-running operations.
- Add new supported API version: `2022-05-13`.

## 1.0.0b1 (2021-05-12)

- This is the initial release of the Azure Confidential Ledger library.
