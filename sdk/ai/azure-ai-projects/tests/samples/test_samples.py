# pylint: disable=line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import os
import pytest
from devtools_testutils import (
    recorded_by_proxy,
    AzureRecordedTestCase,
    RecordedTransport,
    remove_batch_sanitizers,
)
from devtools_testutils.helpers import get_recording_id
from test_base import (
    EnvVar,
    queryServicePreparer,
)
from sample_executor import (
    AdditionalSampleTestDetail,
    SyncSampleExecutor,
    additionalSampleTests,
    get_sample_paths,
    SamplePathPasser,
)
from test_samples_helpers import get_sample_env_vars
from agent_insights.sample_test_helpers import agentInsightsServicePreparer, assert_agent_insights_output
from agent_insights.sanitizers import agent_insights_sample_sanitizers
from test_fine_tuning_samples_helpers import get_fine_tuning_sample_env_vars


class TestSamples(AzureRecordedTestCase):

    # To run this test with a specific sample, use:
    # pytest tests/samples/test_samples.py::TestSamples::test_agent_tools_samples[sample_agent_memory_search]
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_agent_name,
        EnvVar.foundry_model_name,
        EnvVar.image_generation_model_deployment_name,
        EnvVar.bing_project_connection_id,
        EnvVar.ai_search_project_connection_id,
        EnvVar.bing_custom_search_project_connection_id,
        EnvVar.fabric_project_connection_id,
        EnvVar.openapi_project_connection_id,
        EnvVar.ai_search_index_name,
        EnvVar.mcp_project_connection_id,
        EnvVar.browser_automation_project_connection_id,
        EnvVar.sharepoint_project_connection_id,
        EnvVar.fabric_iq_project_connection_id,
        EnvVar.work_iq_project_connection_id,
        EnvVar.web_iq_project_connection_id,
        EnvVar.bing_custom_search_instance_name,
        EnvVar.ai_search_user_input,
        EnvVar.sharepoint_user_input,
        EnvVar.fabric_user_input,
        EnvVar.bing_custom_user_input,
        EnvVar.fabric_iq_user_input,
        EnvVar.work_iq_user_input,
        EnvVar.web_iq_user_input,
    )
    @additionalSampleTests(
        [
            AdditionalSampleTestDetail(
                test_id="sample_agent_azure_function",
                sample_filename="sample_agent_azure_function.py",
                env_vars={
                    "STORAGE_INPUT_QUEUE_NAME": "sanitized_input_queue_name",
                    "STORAGE_OUTPUT_QUEUE_NAME": "sanitized_output_queue_name",
                    "STORAGE_QUEUE_SERVICE_ENDPOINT": "sanitized_queue_service_endpoint",
                },
            ),
        ]
    )
    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "agents/tools",
            samples_to_skip=[
                "sample_agent_file_search_structured_inputs.py",  # No issue to run. Just postpone recording.
                "sample_agent_code_interpreter_structured_inputs.py",  # No issue to run. Just postpone recording.
                "sample_agent_azure_function.py",  # In the list of additional sample tests above due to more parameters needed
                "sample_agent_computer_use.py",  # 400 BadRequestError: Invalid URI (URI string too long)
                "sample_agent_openapi.py",  # 400 2/28/2026 validation/tool_user_error; failing weather GET curl call in OpenAPI tool
                "sample_agent_memory_search.py",  # Skipped until re-enabled and recorded on Foundry endpoint that supports the new versioning schema
                "sample_agent_to_agent.py",  # Skipped not sample should work, but not able to obtain a project endpoint that work with a2a at this moment
            ],
        ),
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_agent_tools_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "memories",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
        EnvVar.memory_store_chat_model_deployment_name,
        EnvVar.memory_store_embedding_model_deployment_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    # To run this test: pytest tests/samples/test_samples.py::TestSamples::test_memory_samples -s
    def test_memory_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "agents",
            samples_to_skip=[
                "sample_workflow_multi_agent.py",  # No issue to run.  Just postpone recording.
                "sample_workflow_multi_agent_with_mcp_approval.py",  # No issue to run.  Just postpone recording.
            ],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_agent_name,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_agents_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.usefixtures("patch_sleep")
    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "agent_insights",
            samples_to_skip=[
                "sample_agent_insights_on_demand.py",  # Skipped until recordings are available.
                "sample_agent_insights_scheduled.py",  # Skipped until recordings are available.
            ],
        ),
    )
    @agentInsightsServicePreparer()
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_agent_insights_samples(self, sample_path: str, **kwargs) -> None:
        # Preserve Location for the final GET; existing URL rules still redact resource identifiers.
        remove_batch_sanitizers(["AZSDK2003"], headers={"x-recording-id": get_recording_id()})
        env_vars = get_sample_env_vars(kwargs)
        # Record the fictional spans, not exporter health or remote configuration traffic.
        env_vars.update(
            FOUNDRY_AGENT_NAME="agent-insights-sample",
            APPLICATIONINSIGHTS_STATSBEAT_DISABLED_ALL="true",
            APPLICATIONINSIGHTS_SDKSTATS_DISABLED="true",
            APPLICATIONINSIGHTS_CONTROLPLANE_DISABLED="true",
        )
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        with agent_insights_sample_sanitizers():
            executor.execute()
        # These lifecycle and schedule checks do not require a second model call.
        assert_agent_insights_output(sample_path, executor.print_output_calls)

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "connections",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_connections_samples(self, sample_path: str, **kwargs) -> None:
        kwargs = kwargs.copy()
        kwargs["connection_name"] = "mcp"
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "files",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_files_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "deployments",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_deployments_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "models",
            samples_to_test=[
                # `sample_models_basic.py` uses the `create()` helper which shells out
                # to AzCopy. AzCopy traffic isn't captured by the test proxy, so the
                # sample can't be replayed from a recording. Live re-recording is still
                # exercised via the standalone tests in `tests/models/`.
                "sample_models_create_and_poll.py",
            ],
        ),
    )
    @queryServicePreparer(EnvVar.foundry_project_endpoint)
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_models_samples(self, sample_path: str, **kwargs) -> None:
        import secrets  # local import to avoid module-level dep

        env_vars = get_sample_env_vars(kwargs)
        # Foundry permanently reserves a `<name>/<version>` asset namespace even
        # after `models.delete`, so every live re-recording needs a unique name.
        # Sanitize back to a stable value in conftest so playback URLs match.
        suffix = secrets.token_hex(4) if self.is_live else "00000000"
        env_vars["MODEL_NAME"] = f"recsmplmdl{suffix}"
        env_vars["MODEL_VERSION"] = "1"
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        # `validate_print_calls_by_llm` is intentionally not called: it requires
        # an Azure OpenAI connection on the Foundry project, which the canary
        # project used for `.beta.models` recordings does not have. The sample
        # is still validated end-to-end by `executor.execute()` (any exception
        # fails the test).

    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    # @additionalSampleTests(
    #     [
    #         AdditionalSampleTestDetail(
    #             test_id="sample_dataset_generation_job_simpleqna_with_prompt_source",
    #             sample_filename="sample_dataset_generation_job_simpleqna_with_prompt_source.py",
    #             env_vars={
    #                 "POLL_INTERVAL_SECONDS": "60",
    #             },
    #         ),
    #     ]
    # )
    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "datasets",
            samples_to_skip=[
                "sample_dataset_generation_job_simpleqna_with_prompt_source.py",  # Specified through AdditionalSampleTestDetail
                "sample_dataset_generation_job_traces_for_finetuning.py",  # PR #47067: recording not yet available
                "sample_dataset_generation_job_simpleqna_for_finetuning.py",  # PR #47067: recording not yet available
                "sample_dataset_generation_job_traces_for_evaluation.py",  # PR #47067: recording not yet available
                "sample_dataset_generation_job_traces_for_evaluation_with_test_case_rubric.py",  # Need test recordings
                "sample_dataset_generation_job_simpleqna_with_agent_source.py",  # PR #47067: recording not yet available
                "sample_dataset_generation_job_simpleqna_with_file_source.py",  # PR #47067: recording not yet available
                "sample_dataset_generation_job_simpleqna_for_finetuning_with_app_polling.py",  # Need test recordings
                "sample_dataset_generation_job_management.py",  # Need test recordings
                "sample_dataset_generation_job_traces_for_evaluation_merge.py",  # Need test recordings
            ],
        ),
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    # To run this test: pytest tests/samples/test_samples.py::TestSamples::test_datasets_samples[sample_dataset_generation_job_simpleqna_with_prompt_source] -s
    def test_datasets_samples(self, sample_path: str, **kwargs) -> None:
        # Preserve Location for the final GET; existing URL rules still redact resource identifiers.
        # https://github.com/Azure/azure-sdk-tools/blob/b295229441fc28aec2964891655180b622283ed0/tools/test-proxy/Azure.Sdk.Tools.TestProxy/Common/SanitizerDictionary.cs#L124
        remove_batch_sanitizers(["AZSDK2003"], headers={"x-recording-id": get_recording_id()})
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "chat_completions",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_chat_completions_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
        EnvVar.foundry_agent_container_image,
        EnvVar.foundry_hosted_agent_name,
    )
    @additionalSampleTests(
        [
            AdditionalSampleTestDetail(
                test_id="sample_create_hosted_agent_from_remote_build",
                sample_filename="sample_create_hosted_agent_from_code.py",
                env_vars={
                    "FOUNDRY_HOSTED_AGENT_REMOTE_BUILD": "true",
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
            AdditionalSampleTestDetail(
                test_id="sample_session_log_stream",
                sample_filename="sample_session_log_stream.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
            AdditionalSampleTestDetail(
                test_id="sample_sessions_crud",
                sample_filename="sample_sessions_crud.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
            AdditionalSampleTestDetail(
                test_id="sample_sessions_files_upload_download",
                sample_filename="sample_sessions_files_upload_download.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
            AdditionalSampleTestDetail(
                test_id="sample_agent_user_identity_isolation",
                sample_filename="sample_agent_user_identity_isolation.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                    "DELEGATED_USER_IDENTITY": "86636782-5c1b-455e-b25f-91fc467ac05d",
                    "DELEGATED_USER_IDENTITY_2": "340fcd8b-b87e-41d5-b4d5-fc02df14e807",
                },
            ),
        ]
    )
    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "hosted_agents",
            samples_to_skip=[
                "sample_toolbox_with_skill.py",  # Skip due to RBAC assignment that cannot be recorded
                "sample_create_hosted_agent_from_code.py",  # Specified through AdditionalSampleTestDetail
                "sample_agent_user_identity_isolation.py",  # Specified through AdditionalSampleTestDetail
                "sample_session_log_stream.py",  # Specified through AdditionalSampleTestDetail
                "sample_sessions_crud.py",  # Specified through AdditionalSampleTestDetail
                "sample_sessions_files_upload_download.py",  # Specified through AdditionalSampleTestDetail
                "sample_routines_with_dispatch.py",  # 500
                "sample_routines_with_schedule_trigger.py",  # 500
                "sample_routines_with_timer_trigger.py",  # Timer is used causing request response not matched
                "sample_routines_with_github_issue_trigger.py",  # Cannot run without interact on Github
                "sample_routines_with_teams_message_trigger.py",  # Cannot run without live Teams event
                "sample_toolbox_with_reminder_preview.py",  # Skip due to RBAC assignment that cannot be recorded
            ],
        ),
    )
    @SamplePathPasser()
    # To run a single sample: pytest tests\samples\test_samples.py::TestSamples::test_hosted_agents_samples[sample_agent_endpoint] -s
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_hosted_agents_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()

        if os.path.basename(sample_path) == "sample_agent_user_identity_isolation.py":
            # This sample intentionally exercises a wrong-user 404 branch to
            # prove response-chain isolation, so execution success is the
            # authoritative validation signal for this case.
            return

        executor.validate_print_calls_by_llm()

    @additionalSampleTests(
        [
            AdditionalSampleTestDetail(
                test_id="sample_skills_upload_and_download",
                sample_filename="sample_skills_upload_and_download.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/team-status-update.zip",
                },
            ),
        ]
    )
    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "skills",
            samples_to_skip=[
                "sample_skills_upload_and_download.py",  # Specified through AdditionalSampleTestDetail
            ],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_skills_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "toolboxes",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_toolboxes_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()

    @pytest.mark.parametrize(
        "sample_path",
        get_sample_paths(
            "finetuning",
            samples_to_skip=[
                "sample_finetuning_reinforcement_job.py",  # 403 PermissionDeniedError: missing Microsoft.MachineLearningServices/workspaces/agents/action
                "sample_finetuning_dpo_job.py",  # 401 AuthenticationError: missing AIServices/agents/write data action
            ],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
        EnvVar.azure_ai_projects_azure_subscription_id,
        EnvVar.azure_ai_projects_azure_resource_group,
        EnvVar.azure_ai_projects_azure_aoai_account,
    )
    @SamplePathPasser()
    @recorded_by_proxy(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    def test_finetuning_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_fine_tuning_sample_env_vars(sample_path, kwargs)
        executor = SyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        executor.execute()
        executor.validate_print_calls_by_llm()
