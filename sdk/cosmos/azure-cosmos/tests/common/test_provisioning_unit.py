# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests for the helpers that create test databases and containers.

If a create request fails with a network error, the service may still have created
the resource. These helpers then read the resource and check that it matches what
was asked for, instead of creating it again. They try at most three times and log
what happened.
"""
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from azure.core.exceptions import ServiceRequestError, ServiceResponseError
from azure.cosmos import PartitionKey, ThroughputProperties, exceptions

from config import provisioning


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    """Replace `time.sleep` with a mock so the tests do not wait between attempts."""
    sleep = Mock()
    monkeypatch.setattr(provisioning.time, "sleep", sleep)
    return sleep


def test_success_does_not_read_or_retry():
    """When the create succeeds, the result is returned and no read is done."""
    resource = object()
    create = Mock(return_value=resource)
    read = Mock()
    assert provisioning._create_or_reconcile("owned", create, read) is resource
    create.assert_called_once_with()
    read.assert_not_called()


@pytest.mark.parametrize("error_type", [ServiceRequestError, ServiceResponseError])
def test_lost_response_recovers_without_repeating_create(error_type, caplog, no_sleep):
    """If the create response is lost to a network error, the helper waits one second,
    reads the resource, and returns it without creating it again. Both steps are
    logged.
    """
    resource = object()
    create = Mock(side_effect=error_type("lost response"))
    read = Mock(return_value=resource)
    assert provisioning._create_or_reconcile("owned", create, read) is resource
    create.assert_called_once_with()
    read.assert_called_once_with()
    no_sleep.assert_called_once_with(1)
    assert "transport failure" in caplog.text
    assert "recovered verified resource" in caplog.text


def test_only_confirmed_absence_allows_create_retry():
    """The create is tried again only after a read confirms that the resource does not
    exist (404).
    """
    resource = object()
    create = Mock(side_effect=[ServiceResponseError("reset"), resource])
    read = Mock(side_effect=exceptions.CosmosResourceNotFoundError(status_code=404))
    assert provisioning._create_or_reconcile("owned", create, read) is resource
    assert create.call_count == 2
    read.assert_called_once_with()


def test_read_network_failure_never_repeats_create():
    """If the read after a lost create response also fails with a network error, the
    helper reads again. It does not repeat the create.
    """
    resource = object()
    create = Mock(side_effect=ServiceResponseError("lost create response"))
    read = Mock(side_effect=[ServiceResponseError("lost read response"), resource])
    assert provisioning._create_or_reconcile("owned", create, read) is resource
    create.assert_called_once_with()
    assert read.call_count == 2


def test_repeated_read_failures_exhaust_budget_and_propagate(no_sleep, caplog):
    """After three network failures in a row, the last error is raised and the failure
    is logged. The helper waits 1 and then 2 seconds between attempts.
    """
    error = ServiceResponseError("read failed")
    create = Mock(side_effect=ServiceResponseError("create failed"))
    read = Mock(side_effect=error)
    with pytest.raises(ServiceResponseError) as caught:
        provisioning._create_or_reconcile("owned", create, read)
    assert caught.value is error
    create.assert_called_once_with()
    assert read.call_count == 2
    assert no_sleep.call_args_list == [call(1), call(2)]
    assert "exhausted three attempts" in caplog.text


def test_repeated_uncommitted_creates_are_bounded():
    """If every create fails and every read finds nothing, the create is tried at most
    three times before the error is raised.
    """
    error = ServiceResponseError("create failed")
    create = Mock(side_effect=error)
    read = Mock(side_effect=exceptions.CosmosResourceNotFoundError(status_code=404))
    with pytest.raises(ServiceResponseError) as caught:
        provisioning._create_or_reconcile("owned", create, read)
    assert caught.value is error
    assert create.call_count == 3
    assert read.call_count == 2


@pytest.mark.parametrize("error", [
    exceptions.CosmosResourceExistsError(status_code=409),
    exceptions.CosmosHttpResponseError(status_code=403),
    ValueError("invalid setup"),
])
def test_non_transport_create_failures_are_not_adopted_or_retried(error):
    """Errors that are not network errors, such as 409 Conflict, 403 Forbidden or
    `ValueError`, are raised right away. No read and no retry is done, and an
    existing resource is never reused.
    """
    create = Mock(side_effect=error)
    read = Mock()
    with pytest.raises(type(error)) as caught:
        provisioning._create_or_reconcile("owned", create, read)
    assert caught.value is error
    create.assert_called_once_with()
    read.assert_not_called()


@pytest.mark.parametrize("expected", [
    None,
    1000,
    ThroughputProperties(auto_scale_max_throughput=5000, auto_scale_increment_percent=2),
])
def test_database_recovery_verifies_id_and_requested_throughput(expected):
    """When a database is recovered after a lost create response, its ID and throughput
    are checked against the request: none, fixed, or autoscale.
    """
    throughput = ThroughputProperties(offer_throughput=expected) if isinstance(expected, int) else expected
    database = SimpleNamespace(
        read=Mock(return_value={"id": "owned"}),
        get_throughput=Mock(return_value=throughput),
    )
    if expected is None:
        database.get_throughput.side_effect = exceptions.CosmosResourceNotFoundError(status_code=404)
    client = SimpleNamespace(
        create_database=Mock(side_effect=ServiceResponseError("reset")),
        get_database_client=Mock(return_value=database),
    )
    assert provisioning.create_owned_database(client, id="owned", offer_throughput=expected) is database
    client.create_database.assert_called_once_with(id="owned", offer_throughput=expected)
    client.get_database_client.assert_called_once_with("owned")
    database.read.assert_called_once_with()
    database.get_throughput.assert_called_once_with()


@pytest.mark.parametrize("mismatch", ["id", "fixed", "mode", "missing", "unexpected", "autoscale"])
def test_database_mismatch_is_not_treated_as_recoverable_absence(mismatch):
    """A recovered database with a different ID or throughput setting fails the test
    with `AssertionError`. It is not treated as missing, so the create is not tried
    again.
    """
    expected = 1000
    actual = ThroughputProperties(offer_throughput=1000)
    if mismatch == "fixed":
        actual = ThroughputProperties(offer_throughput=2000)
    if mismatch == "mode":
        actual = ThroughputProperties(auto_scale_max_throughput=5000)
    if mismatch == "unexpected":
        expected = None
    if mismatch == "autoscale":
        expected = ThroughputProperties(auto_scale_max_throughput=5000, auto_scale_increment_percent=2)
        actual = ThroughputProperties(auto_scale_max_throughput=5000, auto_scale_increment_percent=5)
    database = SimpleNamespace(
        read=Mock(return_value={"id": "other" if mismatch == "id" else "owned"}),
        get_throughput=Mock(return_value=actual),
    )
    if mismatch == "missing":
        database.get_throughput.side_effect = exceptions.CosmosResourceNotFoundError(status_code=404)
    client = SimpleNamespace(
        create_database=Mock(side_effect=ServiceResponseError("reset")),
        get_database_client=Mock(return_value=database),
    )
    with pytest.raises(AssertionError, match="Recovered database"):
        provisioning.create_owned_database(client, id="owned", offer_throughput=expected)
    client.create_database.assert_called_once()


@pytest.mark.parametrize("mismatch", [None, "id", "paths", "kind", "version"])
def test_container_recovery_verifies_requested_partition_definition(mismatch):
    """When a container is recovered, its ID and partition key definition (paths, kind
    and version) must match the request.
    """
    key = PartitionKey(path="/pk")
    properties = {"id": "owned", "partitionKey": dict(key)}
    if mismatch == "id":
        properties["id"] = "other"
    elif mismatch is not None:
        properties["partitionKey"][mismatch] = "different"
    container = SimpleNamespace(read=Mock(return_value=properties))
    database = SimpleNamespace(
        create_container=Mock(side_effect=ServiceResponseError("reset")),
        get_container_client=Mock(return_value=container),
    )
    if mismatch is None:
        assert provisioning.create_owned_container(database, id="owned", partition_key=key) is container
    else:
        with pytest.raises(AssertionError, match="Recovered container"):
            provisioning.create_owned_container(database, id="owned", partition_key=key)
    database.create_container.assert_called_once_with(id="owned", partition_key=key)


@pytest.mark.parametrize("actual_ttl", [10, 20, None])
def test_container_recovery_verifies_requested_ttl(actual_ttl):
    """When a container is recovered and a default time to live was requested, the
    container must have the same value.
    """
    key = PartitionKey(path="/id")
    container = SimpleNamespace(read=Mock(return_value={
        "id": "owned", "partitionKey": dict(key), "defaultTtl": actual_ttl,
    }))
    database = SimpleNamespace(
        create_container=Mock(side_effect=ServiceResponseError("reset")),
        get_container_client=Mock(return_value=container),
    )
    if actual_ttl == 10:
        assert provisioning.create_owned_container(database, id="owned", partition_key=key, default_ttl=10) is container
    else:
        with pytest.raises(AssertionError, match="different default TTL"):
            provisioning.create_owned_container(database, id="owned", partition_key=key, default_ttl=10)
    database.create_container.assert_called_once_with(id="owned", partition_key=key, default_ttl=10)


@pytest.mark.parametrize("status", [None, 404, 403, 500])
def test_variant_cleanup_reports_http_failure_without_swallowing_it(monkeypatch, caplog, status):
    """When a test container cannot be deleted during cleanup, the error is logged with
    the test name, container, status code and activity ID, and then raised again.

    A 404 (already deleted) is ignored. Secret headers are never logged.
    """
    from create_item import _input_variants as variants

    database = SimpleNamespace(id="owned-database", delete_container=Mock())
    create = Mock(return_value=object())
    monkeypatch.setattr(variants, "create_owned_container", create)
    readiness = Mock()
    monkeypatch.setattr(variants, "wait_for_container_aad", readiness)
    request = SimpleNamespace(node=SimpleNamespace(nodeid="test_variants.py::test_create[sync]"))
    fixture = variants._make_variant_container_fixture.__wrapped__(database, request)
    make_container = next(fixture)
    definition = PartitionKey(path="/pk")
    assert make_container(definition) is create.return_value
    name = create.call_args.kwargs["id"]
    create.assert_called_once_with(database, id=name, partition_key=definition)
    readiness.assert_called_once_with(database.id, name, key="aad-readiness", query=True)
    error = None
    if status is not None:
        error_type = exceptions.CosmosResourceNotFoundError if status == 404 else exceptions.CosmosHttpResponseError
        error = error_type(
            status_code=status,
            sub_status=5300 if status == 403 else None,
            message="The given request [DELETE /dbs/owned/colls/variant] cannot be authorized.",
        )
        error.headers.update({"x-ms-activity-id": "cleanup-activity", "authorization": "must-not-be-logged"})
        database.delete_container.side_effect = error

    if status in (403, 500):
        with pytest.raises(exceptions.CosmosHttpResponseError) as caught:
            next(fixture)
        assert caught.value is error
        assert request.node.nodeid in caplog.text
        assert f"database={database.id} container={name}" in caplog.text
        assert "configured_auth=ACCOUNT_KEY backend=rust" in caplog.text
        assert f"status={status} substatus={error.sub_status}" in caplog.text
        assert "activity_id=cleanup-activity" in caplog.text
        assert error.http_error_message in caplog.text
        assert "must-not-be-logged" not in caplog.text
    else:
        with pytest.raises(StopIteration):
            next(fixture)
        assert "Variant container cleanup failed" not in caplog.text
    database.delete_container.assert_called_once_with(name)
