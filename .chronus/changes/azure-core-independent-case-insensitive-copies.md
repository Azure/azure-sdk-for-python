---
changeKind: fix
packages:
  - sdk/core/azure-core
---

Fixed shallow copies of `CaseInsensitiveSet` so that changing one copy no longer affects membership checks in another.
