# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

from typing import Any

from azure_postgresql_auth.errors import EntraConnectionValueError


def require_tcp_hosts(hosts: Any) -> None:
    if not hosts or any(
        not isinstance(host, str) or not host.strip() or host.startswith("@") or any(c in host for c in "/\\\x00")
        for host in hosts
    ):
        raise EntraConnectionValueError("Microsoft Entra authentication requires explicit TCP hosts for verified TLS.")


def require_libpq_tls(params: dict[str, Any]) -> None:
    if params.get("sslmode") != "verify-full":
        raise EntraConnectionValueError("Microsoft Entra authentication requires sslmode=verify-full.")
    host = params.get("host")
    require_tcp_hosts(host.split(",") if isinstance(host, str) else ())
    # libpq can prefer GSS encryption over TLS, even with sslmode=verify-full.
    params["gssencmode"] = "disable"


def require_sqlalchemy_tls(dialect: Any, params: dict[str, Any]) -> None:
    if dialect.name != "postgresql" or dialect.driver not in ("psycopg", "psycopg2"):
        raise EntraConnectionValueError(
            "This Microsoft Entra authentication hook requires SQLAlchemy's PostgreSQL psycopg or psycopg2 dialect. "
            "For asyncpg, use create_asyncpg_engine."
        )
    require_libpq_tls(params)
