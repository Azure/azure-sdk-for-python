# The MIT License (MIT)
# Copyright (c) Microsoft Corporation. All rights reserved.
import unittest
import uuid

import pytest
import test_config
from azure.core.exceptions import ServiceResponseError
from azure.cosmos.exceptions import CosmosHttpResponseError
from _fault_injection_transport import FaultInjectionTransport
from test_per_partition_circuit_breaker_mm import (REGION_1, REGION_2, PK_VALUE, BATCH,
                                                   write_operations_errors_and_boolean, perform_write_operation)

# cspell:disable

def create_failover_errors():
    errors = []
    error_codes = [403, 503]
    for error_code in error_codes:
        errors.append(CosmosHttpResponseError(
            status_code=error_code,
            message="Some injected error.",
            sub_status=3))
    return errors

def create_threshold_errors():
    errors = []
    error_codes = [408, 500, 502, 504]
    for error_code in error_codes:
        errors.append(CosmosHttpResponseError(
            status_code=error_code,
            message="Some injected error."))
    errors.append(ServiceResponseError(message="Injected Service Response Error."))
    return errors

# These tests assume that the configured live account has one main write region and one secondary read region.

_ITEM_TRANSPORT_SKIP = ("Item reads and writes do not accept a custom transport or a response hook, so this test "
                        "cannot make a read fail with a session error or check which region served the retry.")
_ITEM_WRITE_HOOK_SKIP = ("Item writes do not accept a custom transport or a response hook, so this test "
                         "cannot read the user agent header from the response.")


@pytest.mark.cosmosPerPartitionAutomaticFailover
@pytest.mark.cosmosAADPerPartitionAutomaticFailover
class TestPerPartitionAutomaticFailover:
    host = test_config.TestConfig.host
    master_key = test_config.TestConfig.masterKey
    TEST_DATABASE_ID = test_config.TestConfig.TEST_DATABASE_ID
    TEST_CONTAINER_MULTI_PARTITION_ID = test_config.TestConfig.TEST_MULTI_PARTITION_CONTAINER_ID

    def setup_method_with_custom_transport(self, custom_transport, default_endpoint=None, **kwargs):
        regions = [REGION_1, REGION_2]
        endpoint = default_endpoint or self.host
        container_id = kwargs.pop("container_id", None)
        exclude_client_regions = kwargs.pop("exclude_client_regions", False)
        excluded_regions = []
        if exclude_client_regions:
            excluded_regions = [REGION_2]
        if not container_id:
            container_id = self.TEST_CONTAINER_MULTI_PARTITION_ID
        client_kwargs = {
            "read_consistency_strategy": "Session",
            "preferred_locations": regions,
            "excluded_locations": excluded_regions,
            "transport": custom_transport,
            **kwargs,
        }
        client = test_config.TestConfig.create_data_client_for_endpoint(endpoint, **client_kwargs)
        db = client.get_database_client(self.TEST_DATABASE_ID)
        container = db.get_container_client(container_id)
        return {"client": client, "db": db, "col": container}

    def setup_info(self, error=None, max_count=None, is_batch=False, exclude_client_regions=False, session_error=False, **kwargs):
        custom_transport = FaultInjectionTransport()
        # two documents targeted to same partition, one will always fail and the other will succeed
        doc_fail_id = str(uuid.uuid4())
        doc_success_id = str(uuid.uuid4())
        predicate = lambda r: (FaultInjectionTransport.predicate_req_for_document_with_id(r, doc_fail_id) and
                               FaultInjectionTransport.predicate_is_write_operation(r, "documents"))
        # The MockRequest only gets used to create the MockHttpResponse
        mock_request = FaultInjectionTransport.MockHttpRequest(url=self.host)
        if is_batch:
            success_response = FaultInjectionTransport.MockHttpResponse(mock_request, 200, [{"statusCode": 200}],)
        else:
            success_response = FaultInjectionTransport.MockHttpResponse(mock_request, 200)
        if error:
            custom_transport.add_fault(predicate=predicate, fault_factory=error, max_inner_count=max_count,
                                       after_max_count=success_response)
        if session_error:
            read_predicate = lambda r: (FaultInjectionTransport.predicate_is_operation_type(r, "Read")
                                        and FaultInjectionTransport.predicate_req_for_document_with_id(r, doc_fail_id))
            read_error = CosmosHttpResponseError(
                            status_code=404,
                            message="Some injected error.",
                            sub_status=1002)
            error_lambda = lambda r: FaultInjectionTransport.error_after_delay(0, read_error)
            success_response = FaultInjectionTransport.MockHttpResponse(mock_request, 200)
            custom_transport.add_fault(predicate=read_predicate, fault_factory=error_lambda, max_inner_count=max_count,
                                       after_max_count=success_response)
        is_get_account_predicate = lambda r: FaultInjectionTransport.predicate_is_database_account_call(r)
        # Set the database account response to have PPAF enabled
        ppaf_enabled_database_account = \
            lambda r, inner: FaultInjectionTransport.transform_topology_ppaf_enabled(inner=inner)
        custom_transport.add_response_transformation(
            is_get_account_predicate,
            ppaf_enabled_database_account)
        setup = self.setup_method_with_custom_transport(None, default_endpoint=self.host,
                                                        exclude_client_regions=exclude_client_regions, **kwargs)
        custom_setup = self.setup_method_with_custom_transport(custom_transport, default_endpoint=self.host,
                                                        exclude_client_regions=exclude_client_regions, **kwargs)
        return setup, doc_fail_id, doc_success_id, custom_setup, custom_transport, predicate

    @pytest.mark.parametrize("write_operation, error, exclude_regions", write_operations_errors_and_boolean(create_failover_errors()))
    def test_ppaf_partition_info_cache_and_routing(self, write_operation, error, exclude_regions):
        # This test validates that the partition info cache is updated correctly upon failures, and that the
        # per-partition automatic failover logic routes requests to the next available regional endpoint on 403.3 errors.
        # We also verify that this logic is unaffected by user excluded regions, since write-region routing is entirely
        # taken care of on the service.
        error_lambda = lambda r: FaultInjectionTransport.error_after_delay(0, error)
        setup, doc_fail_id, doc_success_id, custom_setup, custom_transport, predicate = self.setup_info(error_lambda, 1,
                                                                                                        write_operation == BATCH, exclude_client_regions=exclude_regions)
        container = setup['col']
        fault_injection_container = custom_setup['col']
        global_endpoint_manager = fault_injection_container.client_connection._global_endpoint_manager

        # Create a document to populate the per-partition GEM partition range info cache.
        # A batch is used because item writes do not accept the custom transport.
        fault_injection_container.execute_item_batch(
            [("create", ({'id': doc_success_id, 'pk': PK_VALUE, 'name': 'sample document', 'key': 'value'},))],
            partition_key=PK_VALUE)
        pk_range_wrapper = list(global_endpoint_manager.partition_range_to_failover_info.keys())[0]
        initial_region = global_endpoint_manager.partition_range_to_failover_info[pk_range_wrapper].current_region

        # Based on our configuration, we should have had one error followed by a success - marking only the previous endpoint as unavailable
        perform_write_operation(
            write_operation,
            container,
            fault_injection_container,
            doc_fail_id,
            PK_VALUE)
        partition_info = global_endpoint_manager.partition_range_to_failover_info[pk_range_wrapper]
        # Verify that the partition is marked as unavailable, and that the current regional endpoint is not the same
        assert len(partition_info.unavailable_regional_endpoints) == 1
        assert initial_region in partition_info.unavailable_regional_endpoints
        assert initial_region != partition_info.current_region # west us 3 != west us

        # Now we run another request to see how the cache gets updated
        perform_write_operation(
            write_operation,
            container,
            fault_injection_container,
            str(uuid.uuid4()),
            PK_VALUE)
        partition_info = global_endpoint_manager.partition_range_to_failover_info[pk_range_wrapper]
        # Verify that the cache is empty, since the request going to the second regional endpoint failed
        # Once we reach the point of all available regions being marked as unavailable, the cache is cleared
        assert len(partition_info.unavailable_regional_endpoints) == 0
        assert initial_region not in partition_info.unavailable_regional_endpoints
        assert partition_info.current_region is None


    @pytest.mark.parametrize("write_operation, error, exclude_regions", write_operations_errors_and_boolean(create_threshold_errors()))
    def test_ppaf_partition_thresholds_and_routing(self, write_operation, error, exclude_regions):
        # This test validates the consecutive failures logic is properly handled for per-partition automatic failover,
        # and that the per-partition automatic failover logic routes requests to the next available regional endpoint
        # after enough consecutive failures have occurred. We also verify that this logic is unaffected by user excluded
        # regions, since write-region routing is entirely taken care of on the service.
        error_lambda = lambda r: FaultInjectionTransport.error_after_delay(0, error)
        setup, doc_fail_id, doc_success_id, custom_setup, custom_transport, predicate = self.setup_info(error=error_lambda,
                                                                                                        exclude_client_regions=exclude_regions)
        container = setup['col']
        fault_injection_container = custom_setup['col']
        global_endpoint_manager = fault_injection_container.client_connection._global_endpoint_manager

        # Create a document to populate the per-partition GEM partition range info cache.
        # A batch is used because item writes do not accept the custom transport.
        fault_injection_container.execute_item_batch(
            [("create", ({'id': doc_success_id, 'pk': PK_VALUE, 'name': 'sample document', 'key': 'value'},))],
            partition_key=PK_VALUE)
        pk_range_wrapper = list(global_endpoint_manager.partition_range_to_failover_info.keys())[0]
        initial_region = global_endpoint_manager.partition_range_to_failover_info[pk_range_wrapper].current_region

        consecutive_failures = 6
        for i in range(consecutive_failures):
            # We perform the write operation multiple times to check the consecutive failures logic
            with pytest.raises((CosmosHttpResponseError, ServiceResponseError)) as exc_info:
                perform_write_operation(write_operation,
                                        container,
                                        fault_injection_container,
                                        doc_fail_id,
                                        PK_VALUE)
            assert exc_info.value == error
        # Verify that the threshold for consecutive failures is updated
        pk_range_wrappers = list(global_endpoint_manager.ppaf_thresholds_tracker.pk_range_wrapper_to_failure_count.keys())
        assert len(pk_range_wrappers) == 1
        failure_count = global_endpoint_manager.ppaf_thresholds_tracker.pk_range_wrapper_to_failure_count[pk_range_wrappers[0]]
        assert failure_count == consecutive_failures

        # Verify that a single success to the same partition resets the consecutive failures count
        perform_write_operation(write_operation,
                                container,
                                fault_injection_container,
                                str(uuid.uuid4()),
                                PK_VALUE)

        failure_count = global_endpoint_manager.ppaf_thresholds_tracker.pk_range_wrapper_to_failure_count.get(pk_range_wrappers[0], 0)
        assert failure_count == 0

        # Run enough failed requests to the partition to trigger the failover logic
        for i in range(12):
            with pytest.raises((CosmosHttpResponseError, ServiceResponseError)) as exc_info:
                perform_write_operation(write_operation,
                                        container,
                                        fault_injection_container,
                                        doc_fail_id,
                                        PK_VALUE)
            assert exc_info.value == error
        # We should have marked the previous endpoint as unavailable after 10 successive failures
        partition_info = global_endpoint_manager.partition_range_to_failover_info[pk_range_wrapper]
        # Verify that the partition is marked as unavailable, and that the current regional endpoint is not the same
        assert len(partition_info.unavailable_regional_endpoints) == 1
        assert initial_region in partition_info.unavailable_regional_endpoints
        assert initial_region != partition_info.current_region # west us 3 != west us

        # 12 failures - 10 to trigger failover, 2 more to start counting again
        failure_count = global_endpoint_manager.ppaf_thresholds_tracker.pk_range_wrapper_to_failure_count[pk_range_wrappers[0]]
        assert failure_count == 2

    @pytest.mark.skip(reason=_ITEM_TRANSPORT_SKIP)
    @pytest.mark.parametrize("write_operation, error, exclude_regions", write_operations_errors_and_boolean(create_failover_errors()))
    def test_ppaf_session_unavailable_retry(self, write_operation, error, exclude_regions):
        # Account config has 2 regions: West US 3 (A) and West US (B). This test validates that after marking the write
        # region (A) as unavailable, the next request is retried to the read region (B) and succeeds. The next read request
        # should see that the write region (A) is unavailable for the partition, and should retry to the read region (B) as well.
        # We also verify that this logic is unaffected by user excluded regions, since write-region routing is entirely
        # taken care of on the service.
        error_lambda = lambda r: FaultInjectionTransport.error_after_delay(0, error)
        setup, doc_fail_id, doc_success_id, custom_setup, custom_transport, predicate = self.setup_info(error_lambda, max_count=1,
                                                                                                        is_batch=write_operation==BATCH,
                                                                                                        session_error=True, exclude_client_regions=exclude_regions)
        container = setup['col']
        fault_injection_container = custom_setup['col']
        global_endpoint_manager = fault_injection_container.client_connection._global_endpoint_manager

        # Create a document to populate the per-partition GEM partition range info cache
        fault_injection_container.create_item(body={'id': doc_success_id, 'pk': PK_VALUE,
                                                    'name': 'sample document', 'key': 'value'})
        pk_range_wrapper = list(global_endpoint_manager.partition_range_to_failover_info.keys())[0]
        initial_region = global_endpoint_manager.partition_range_to_failover_info[pk_range_wrapper].current_region

        # Verify the region that is being used for the read requests
        read_response = fault_injection_container.read_item(doc_success_id, PK_VALUE)
        uri = read_response.get_response_headers().get('Content-Location')
        region = fault_injection_container.client_connection._global_endpoint_manager.location_cache.get_location_from_endpoint(uri)
        assert region == REGION_1 # first preferred region

        # Based on our configuration, we should have had one error followed by a success - marking only the previous endpoint as unavailable
        perform_write_operation(
            write_operation,
            container,
            fault_injection_container,
            doc_fail_id,
            PK_VALUE)
        partition_info = global_endpoint_manager.partition_range_to_failover_info[pk_range_wrapper]
        # Verify that the partition is marked as unavailable, and that the current regional endpoint is not the same
        assert len(partition_info.unavailable_regional_endpoints) == 1
        assert initial_region in partition_info.unavailable_regional_endpoints
        assert initial_region != partition_info.current_region # west us 3 != west us

        # Now we run a read request that runs into a 404.1002 error, which should retry to the read region
        # We verify that the read request was going to the correct region by using the raw_response_hook
        fault_injection_container.read_item(doc_fail_id, PK_VALUE, raw_response_hook=session_retry_hook)

    @pytest.mark.skip(reason=_ITEM_WRITE_HOOK_SKIP)
    def test_ppaf_user_agent_feature_flag(self):
        # Simple test to verify the user agent suffix is being updated with the relevant feature flags
        setup, doc_fail_id, doc_success_id, custom_setup, custom_transport, predicate = self.setup_info()
        fault_injection_container = custom_setup['col']
        # Create a document to check the response headers
        fault_injection_container.upsert_item(body={'id': doc_success_id, 'pk': PK_VALUE, 'name': 'sample document', 'key': 'value'},
                                              raw_response_hook=ppaf_user_agent_hook)

def session_retry_hook(raw_response):
    if raw_response.http_request.headers.get('x-ms-thinclient-proxy-resource-type') != 'databaseaccount':
        # This hook is used to verify the request routing that happens after the session retry logic
        region_string = "-" + REGION_2.replace(' ', '').lower() + "."
        assert region_string in raw_response.http_request.url

def ppaf_user_agent_hook(raw_response):
    # Used to verify the user agent feature flags
    user_agent = raw_response.http_request.headers.get('user-agent')
    assert user_agent.endswith('| F3')

if __name__ == '__main__':
    unittest.main()
