---
changeKind: fix
packages:
  - azure-data-tables
---

Fixed `query_entities` filters losing the seventh fractional digit when passing a returned timestamp as a query parameter.
