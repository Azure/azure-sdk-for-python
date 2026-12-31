---
changeKind: fix
packages:
  - sdk/storage/azure-storage-blob
---

Fixed an issue where an explicit zero-length block blob upload consumed the entire input stream instead of uploading an empty body.
