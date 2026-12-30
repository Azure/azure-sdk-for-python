# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.
"""Container throughput sample values and owned-resource cleanup."""

import asyncio
from contextlib import nullcontext
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from azure.cosmos import PartitionKey, ThroughputProperties, exceptions
from _resource_fixture import CONTAINER, OFFER, ResourceCase
from get_database_throughput.test_samples_unit import SAMPLES, _function


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def restart_import(request, tmp_path, monkeypatch):
    asynchronous = request.param
    mock = AsyncMock if asynchronous else MagicMock
    monkeypatch.chdir(tmp_path)
    checkpoint = tmp_path / "import-throughput.token"
    checkpoint.write_text("saved-token", encoding="utf-8")
    settings = {"host": "test", "master_key": "test", "database_id": "sales", "container_id": "orders"}
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(settings=settings))
    client = MagicMock()
    container = client.get_database_client.return_value.get_container_client.return_value
    container.get_throughput = mock()
    container.begin_replace_throughput = mock()
    constructor = "azure.cosmos.aio.CosmosClient" if asynchronous else "azure.cosmos.CosmosClient"
    client_type = MagicMock(return_value=nullcontext(client))
    monkeypatch.setattr(constructor, client_type)
    sample_code = runpy.run_path(str(SAMPLES / "throughput_before_import.py"))

    def run():
        return asyncio.run(sample_code["run_sample_async"]()) if asynchronous else sample_code["run_sample"]()

    return SimpleNamespace(
        run=run, checkpoint=checkpoint, container=container, client_type=client_type, asynchronous=asynchronous,
    )


def test_import_accepts_higher_throughput_after_another_change(restart_import):
    job = restart_import
    job.container.get_throughput.return_value = ThroughputProperties(offer_throughput=600)
    assert job.run() is True
    assert not job.checkpoint.exists()
    job.container.begin_replace_throughput.assert_not_called()


def test_import_replaces_obsolete_change_when_throughput_is_too_low(restart_import):
    job = restart_import
    job.container.get_throughput.return_value = ThroughputProperties(offer_throughput=400)
    job.container.begin_replace_throughput.side_effect = exceptions.CosmosHttpResponseError(status_code=503)
    with pytest.raises(exceptions.CosmosHttpResponseError):
        job.run()
    job.container.begin_replace_throughput.assert_called_once_with(throughput=500)
    assert not job.checkpoint.exists()


def test_import_preserves_pending_change_on_temporary_failure(restart_import):
    job = restart_import
    current = ThroughputProperties(offer_throughput=600)
    current.is_replace_pending = True
    job.container.get_throughput.return_value = current
    job.container.begin_replace_throughput.side_effect = exceptions.CosmosHttpResponseError(status_code=503)
    with pytest.raises(exceptions.CosmosHttpResponseError):
        job.run()
    job.container.begin_replace_throughput.assert_called_once_with(continuation_token="saved-token")
    assert job.checkpoint.read_text(encoding="utf-8") == "saved-token"


@pytest.mark.parametrize("throughput", [400, 500])
def test_import_resumes_pending_change_that_only_a_direct_read_reports(restart_import, throughput):
    """The query for the setting doesn't mention the pending change, so the client must read it directly."""
    job = restart_import
    case = ResourceCase(job.asynchronous)
    offer = {**OFFER, "resource": CONTAINER["_self"], "content": {"offerThroughput": 500}}
    case.reply(CONTAINER)
    case.reply({"Offers": [OFFER]})
    case.reply(offer)
    token = case.call(case.container.begin_replace_throughput(500)).continuation_token()
    job.checkpoint.write_text(token, encoding="utf-8")
    job.client_type.side_effect = lambda *_, **__: nullcontext(case.client)
    case.requests.clear()

    current = {**offer, "content": {"offerThroughput": throughput}}
    case.reply({"Offers": [current]})
    case.reply(current, headers={"x-ms-offer-replace-pending": "true"})
    case.reply({"message": "busy"}, status=503)
    with pytest.raises(exceptions.CosmosHttpResponseError):
        job.run()
    assert job.checkpoint.read_text(encoding="utf-8") == token

    case.reply({"Offers": [current]})
    case.reply(current, headers={"x-ms-offer-replace-pending": "true"})
    case.reply(CONTAINER)
    case.reply({"Offers": [offer]})
    case.reply(offer)
    assert job.run() is True
    assert not job.checkpoint.exists()
    assert "replace_throughput" not in case.operations


def complete(result, asynchronous):
    if asynchronous:
        asyncio.run(result)


@pytest.fixture(params=[False, True], ids=["sync", "async"])
def sample(request):
    asynchronous = request.param
    mock = AsyncMock if asynchronous else MagicMock
    offer = SimpleNamespace(offer_throughput=500, get_response_headers=MagicMock(return_value={"etag": "offer"}))
    poller = SimpleNamespace(result=mock(return_value=offer))
    container = SimpleNamespace(id="orders", begin_replace_throughput=mock(return_value=poller))
    database = SimpleNamespace(create_container=mock(return_value=container), delete_container=mock())
    filename = "cosmos_responses_management" + ("_async" if asynchronous else "") + ".py"
    function = _function(filename, "replace_throughput_container", {"exceptions": exceptions, "PartitionKey": PartitionKey})
    return SimpleNamespace(
        asynchronous=asynchronous, offer=offer, container=container, database=database,
        run=lambda: complete(function(database, "orders"), asynchronous),
    )


def test_response_sample_prints_returned_capacity_and_cleans_up(sample, capsys):
    sample.offer.offer_throughput = 600
    sample.run()
    assert "Container throughput changed to 600 RU/s" in capsys.readouterr().out
    sample.container.begin_replace_throughput.assert_called_once_with(500)
    sample.database.delete_container.assert_called_once_with("orders")


def test_failed_replacement_cleans_up(sample, capsys):
    sample.container.begin_replace_throughput.side_effect = exceptions.CosmosHttpResponseError(status_code=500, message="failed")
    with pytest.raises(exceptions.CosmosHttpResponseError, match="failed"):
        sample.run()
    assert "Error changing container throughput" in capsys.readouterr().out
    sample.database.delete_container.assert_called_once_with("orders")


def test_create_conflict_does_not_delete_existing_resource(sample, capsys):
    sample.database.create_container.side_effect = exceptions.CosmosResourceExistsError(status_code=409, message="exists")
    with pytest.raises(exceptions.CosmosResourceExistsError, match="exists"):
        sample.run()
    assert "Error changing container throughput" in capsys.readouterr().out
    sample.database.delete_container.assert_not_called()


def test_cleanup_failure_surfaces(sample):
    sample.database.delete_container.side_effect = RuntimeError("cleanup failed")
    with pytest.raises(RuntimeError, match="cleanup failed"):
        sample.run()


@pytest.mark.parametrize("asynchronous", [False, True])
def test_autoscale_sample_uses_public_fields(asynchronous, capsys):
    mock = AsyncMock if asynchronous else MagicMock
    offer = SimpleNamespace(auto_scale_max_throughput=6000, auto_scale_increment_percent=0)
    poller = SimpleNamespace(result=mock(return_value=offer))
    container = SimpleNamespace(id="orders", begin_replace_throughput=mock(return_value=poller))
    filename = "autoscale_throughput_management" + ("_async" if asynchronous else "") + ".py"
    function = _function(
        filename, "update_autoscale_max_throughput",
        {"exceptions": exceptions, "ThroughputProperties": ThroughputProperties},
    )
    complete(function(container, 6000), asynchronous)
    output = capsys.readouterr().out
    assert "New maximum throughput: 6000 RU/s" in output
    assert "Increment percent: 0" in output


@pytest.mark.parametrize("asynchronous", [False, True])
def test_autoscale_update_failure_reaches_caller_after_cleanup(asynchronous, capsys):
    mock = AsyncMock if asynchronous else MagicMock
    filename = "autoscale_throughput_management" + ("_async" if asynchronous else "") + ".py"
    client = MagicMock()
    client.delete_database = mock()
    context = MagicMock()
    context.__aenter__.return_value = client
    database = SimpleNamespace(id="sample")
    failure = exceptions.CosmosHttpResponseError(status_code=403, message="update denied")
    container = SimpleNamespace(begin_replace_throughput=mock(side_effect=failure))
    namespace = {
        "HOST": "https://example.invalid", "MASTER_KEY": "key", "DATABASE_ID": "sample", "CONTAINER_ID": "orders",
        "exceptions": exceptions, "ThroughputProperties": ThroughputProperties,
        "CosmosClient": MagicMock(return_value=context),
        "cosmos_client": SimpleNamespace(CosmosClient=MagicMock(return_value=client)),
        "create_database_with_autoscale": mock(return_value=database),
        "create_container_with_autoscale": mock(return_value=container),
        "read_autoscale_throughput": mock(),
    }
    _function(filename, "update_autoscale_max_throughput", namespace)
    run = _function(filename, "run_sample", namespace)
    with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
        complete(run(), asynchronous)
    assert caught.value is failure
    client.delete_database.assert_called_once_with(database.id)
    assert "Sample completed!" not in capsys.readouterr().out


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("missing", [None, "resource", "offer"])
def test_management_sample_uses_public_values_and_stops_after_missing_offer(asynchronous, missing, capsys):
    mock = AsyncMock if asynchronous else MagicMock
    container = SimpleNamespace(
        id="orders",
        get_throughput=mock(return_value=SimpleNamespace(offer_throughput=400)),
        begin_replace_throughput=mock(return_value=SimpleNamespace(
            result=mock(return_value=SimpleNamespace(offer_throughput=500)),
        )),
    )
    if missing == "resource":
        container.get_throughput.side_effect = exceptions.CosmosResourceNotFoundError(status_code=404)
    elif missing == "offer":
        container.get_throughput.return_value = None
    database = SimpleNamespace(get_container_client=MagicMock(return_value=container))
    filename = "container_management" + ("_async" if asynchronous else "") + ".py"
    function = _function(filename, "manage_provisioned_throughput", {"exceptions": exceptions})
    complete(function(database, "orders"), asynchronous)
    if missing:
        container.begin_replace_throughput.assert_not_called()
        expected = "does not exist" if missing == "resource" else "no dedicated throughput"
        assert expected in capsys.readouterr().out
    else:
        container.begin_replace_throughput.assert_called_once_with(500)
        assert "Provisioned Throughput is now '500'" in capsys.readouterr().out
