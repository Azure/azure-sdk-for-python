---
changeKind: fix
packages:
  - sdk/postgresql/azure-postgresql-auth
---

Require verified TLS when sending Microsoft Entra access tokens through psycopg and SQLAlchemy integrations. Configure `sslmode=verify-full` and a trusted root CA.
