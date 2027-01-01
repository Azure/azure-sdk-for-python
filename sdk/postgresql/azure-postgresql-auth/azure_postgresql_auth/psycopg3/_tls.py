# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# --------------------------------------------------------------------------

from typing import Any

from psycopg.conninfo import conninfo_to_dict

from azure_postgresql_auth._tls import require_libpq_tls


def enforce_tls(args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
    conninfo = args[0] if args else kwargs.get("conninfo", "")
    params = conninfo_to_dict(
        conninfo, **{key: kwargs[key] for key in ("host", "sslmode") if kwargs.get(key) is not None}
    )
    require_libpq_tls(params)
    kwargs.update({key: params[key] for key in ("host", "sslmode", "gssencmode")})
