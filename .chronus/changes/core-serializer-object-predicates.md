---
changeKind: fix
packages:
  - azure-core
  - corehttp
---

Evaluate serializer predicates for each object instead of caching their matches or misses by type.
