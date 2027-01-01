---
changeKind: fix
packages:
  - sdk/core/azure-core
---

Fixed `AzureJSONEncoder` to place the sign before negative durations and retain microseconds for long `timedelta` values.
