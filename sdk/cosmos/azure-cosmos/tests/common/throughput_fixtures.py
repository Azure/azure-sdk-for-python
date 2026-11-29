# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Helpers that create a test database and always delete it afterwards."""

from contextlib import asynccontextmanager, contextmanager

from azure.cosmos import exceptions
from config.provisioning import create_owned_database


@contextmanager
def owned_database(client, database_id, **kwargs):
    """Create a database for one test and delete it when the test ends.

    The database is deleted even if the create call failed after the service may
    have made it, for example when the response was lost. If the database already
    existed (409 conflict), it is someone else's and is left alone.
    """
    owned = True
    try:
        try:
            database = create_owned_database(client, id=database_id, **kwargs)
        except exceptions.CosmosResourceExistsError:
            owned = False
            raise
        yield database
    finally:
        if owned:
            try:
                client.delete_database(database_id)
            except exceptions.CosmosResourceNotFoundError:
                pass


@asynccontextmanager
async def owned_database_async(client, database_id, **kwargs):
    """Async version of owned_database.

    The database is also deleted if the test fails during setup or is cancelled.
    """
    owned = True
    try:
        try:
            database = await client.create_database(id=database_id, **kwargs)
        except exceptions.CosmosResourceExistsError:
            owned = False
            raise
        yield database
    finally:
        if owned:
            try:
                await client.delete_database(database_id)
            except exceptions.CosmosResourceNotFoundError:
                pass

