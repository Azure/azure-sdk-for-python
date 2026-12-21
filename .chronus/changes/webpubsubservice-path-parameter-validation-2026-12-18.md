---
changeKind: fix
packages:
  - azure-messaging-webpubsubservice
---

Validate path parameters such as `user_id`, `group`, `connection_id` and `hub` so that each value is sent as a single, correctly encoded path segment. Values of `.` or `..` are now rejected with a `ValueError`.
