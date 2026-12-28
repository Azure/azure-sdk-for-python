# pylint: disable=line-too-long,useless-suppression
# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import pytest, os
from unittest.mock import AsyncMock, patch
from devtools_testutils.aio import recorded_by_proxy_async
from devtools_testutils import AzureRecordedTestCase, RecordedTransport, is_live
from test_base import EnvVar, queryServicePreparer
from sample_executor import (
    AdditionalSampleTestDetail,
    AsyncSampleExecutor,
    SamplePathPasser,
    additionalSampleTests,
    get_async_sample_paths,
)
from test_samples_helpers import (
    get_sample_env_vars,
    audioEvaluationsPreparer,
    voiceSimulationPreparer,
    sanitize_audio_evaluation_dataset,
    assert_audio_evaluation_results,
)


@pytest.fixture
def patch_async_evaluation_sleep(monkeypatch):
    if not is_live():
        monkeypatch.setattr("asyncio.sleep", AsyncMock())


class TestSamplesAsync(AzureRecordedTestCase):
    """Async test cases for samples."""

    @pytest.mark.usefixtures("patch_async_evaluation_sleep")
    @audioEvaluationsPreparer()
    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "evaluations",
            samples_to_test=["sample_audio_conversation_evaluation_async.py"],
        ),
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_audio_conversation_sample_async(self, sample_path: str, **kwargs) -> None:
        sanitize_audio_evaluation_dataset()
        executor = AsyncSampleExecutor(self, sample_path, env_vars=get_sample_env_vars(kwargs), **kwargs)
        with patch("pprint.pprint") as output:
            await executor.execute_async()
        assert_audio_evaluation_results(
            output.call_args_list,
            ("task_completion", "groundedness", "customer_satisfaction", "coherence"),
        )

    @pytest.mark.usefixtures("patch_async_evaluation_sleep")
    @voiceSimulationPreparer()
    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "evaluations",
            samples_to_test=["sample_voice_agent_simulation_evaluation_async.py"],
        ),
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_voice_agent_simulation_sample_async(self, sample_path: str, **kwargs) -> None:
        executor = AsyncSampleExecutor(self, sample_path, env_vars=get_sample_env_vars(kwargs), **kwargs)
        with patch("pprint.pprint") as output:
            await executor.execute_async()
        assert_audio_evaluation_results(output.call_args_list, ("task_completion",))

    # To run this test with a specific sample, use:
    # pytest tests/samples/test_samples_async.py::TestSamplesAsync::test_agent_tools_samples_async[sample_agent_memory_search_async]
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_agent_name,
        EnvVar.foundry_model_name,
        EnvVar.image_generation_model_deployment_name,
        EnvVar.mcp_project_connection_id,
        EnvVar.fabric_iq_project_connection_id,
        EnvVar.work_iq_project_connection_id,
        EnvVar.fabric_iq_user_input,
        EnvVar.work_iq_user_input,
    )
    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "agents/tools",
            samples_to_skip=[
                "sample_agent_memory_search_async.py",  # Skipped until re-enabled and recorded on Foundry endpoint that supports the new versioning schema
            ],
        ),
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_agent_tools_samples_async(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(
            self,
            sample_path,
            env_vars=env_vars,
            **kwargs,
        )
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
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
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    # To run this test: pytest tests/samples/test_samples_async.py::TestSamplesAsync::test_memory_samples -s
    async def test_memory_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "agents",
            samples_to_skip=[
                "sample_workflow_multi_agent_async.py",
            ],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_agent_name,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_agents_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "connections",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_connections_samples(self, sample_path: str, **kwargs) -> None:
        kwargs = kwargs.copy()
        kwargs["connection_name"] = "mcp"
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "files",
            samples_to_skip=[
                "sample_files_async.py",  # Skipped until re-enabled and recorded on Foundry endpoint that supports the new versioning schema
            ],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_files_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "deployments",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_deployments_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "models",
            samples_to_test=[
                "sample_models_basic_async.py",
            ],
        ),
    )
    @queryServicePreparer(EnvVar.foundry_project_endpoint)
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_models_samples(self, sample_path: str, **kwargs) -> None:
        import secrets  # local import to avoid module-level dep

        env_vars = get_sample_env_vars(kwargs)
        # Foundry permanently reserves a `<name>/<version>` asset namespace even
        # after `models.delete`, so every live re-recording needs a unique name.
        # Sanitize back to a stable value in conftest so playback URLs match.
        suffix = secrets.token_hex(4) if self.is_live else "00000000"
        env_vars["MODEL_NAME"] = f"recsmplmdl{suffix}"
        env_vars["MODEL_VERSION"] = "1"
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        # `validate_print_calls_by_llm_async` is intentionally not called: see
        # the comment on the synchronous `test_models_samples` for details.

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "datasets",
            samples_to_skip=[
                "sample_datasets_async.py",  # Skipped until re-enabled and recorded on Foundry endpoint that supports the new versioning schema
                "sample_dataset_generation_job_simpleqna_for_finetuning_async.py",  # Need to add recordings
                "sample_dataset_generation_job_simpleqna_for_finetuning_with_app_polling_async.py",  # Need test recordings
            ],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_datasets_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        if self.is_live:
            # Don't replay LLM validation since there probably a defect in proxy server fail to replay
            # Proxy server probably not able to parse the captured print content
            await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "chat_completions",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_chat_completions_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
        EnvVar.foundry_agent_container_image,
        EnvVar.foundry_hosted_agent_name,
    )
    @additionalSampleTests(
        [
            AdditionalSampleTestDetail(
                test_id="sample_create_hosted_agent_async",
                sample_filename="sample_create_hosted_agent_from_image_async.py",
                env_vars={},
            ),
            AdditionalSampleTestDetail(
                test_id="sample_create_hosted_agent_from_remote_build_async",
                sample_filename="sample_create_hosted_agent_from_code_async.py",
                env_vars={
                    "FOUNDRY_HOSTED_AGENT_REMOTE_BUILD": "true",
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
            AdditionalSampleTestDetail(
                test_id="sample_session_log_stream_async",
                sample_filename="sample_session_log_stream_async.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
            AdditionalSampleTestDetail(
                test_id="sample_sessions_crud_async",
                sample_filename="sample_sessions_crud_async.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
            AdditionalSampleTestDetail(
                test_id="sample_sessions_files_upload_download_async",
                sample_filename="sample_sessions_files_upload_download_async.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/basic-agent.zip",
                },
            ),
        ]
    )
    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "hosted_agents",
            samples_to_skip=[
                "sample_create_hosted_agent_from_image_async.py",  # Specified through AdditionalSampleTestDetail
                "sample_create_hosted_agent_from_code_async.py",  # Specified through AdditionalSampleTestDetail
                "sample_session_log_stream_async.py",  # Specified through AdditionalSampleTestDetail
                "sample_sessions_crud_async.py",  # Specified through AdditionalSampleTestDetail
                "sample_sessions_files_upload_download_async.py",  # Specified through AdditionalSampleTestDetail
            ],
        ),
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_hosted_agents_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @additionalSampleTests(
        [
            AdditionalSampleTestDetail(
                test_id="sample_skills_upload_and_download_async",
                sample_filename="sample_skills_upload_and_download_async.py",
                env_vars={
                    "ZIP_FILE_PATH": "tests/samples/assets/team-status-update.zip",
                },
            ),
        ]
    )
    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "skills",
            samples_to_skip=[
                "sample_skills_upload_and_download_async.py",  # Specified through AdditionalSampleTestDetail
            ],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_skills_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()

    @pytest.mark.parametrize(
        "sample_path",
        get_async_sample_paths(
            "toolboxes",
            samples_to_skip=[],
        ),
    )
    @queryServicePreparer(
        EnvVar.foundry_project_endpoint,
        EnvVar.foundry_model_name,
    )
    @SamplePathPasser()
    @recorded_by_proxy_async(RecordedTransport.AZURE_CORE, RecordedTransport.HTTPX2)
    async def test_toolboxes_samples(self, sample_path: str, **kwargs) -> None:
        env_vars = get_sample_env_vars(kwargs)
        executor = AsyncSampleExecutor(self, sample_path, env_vars=env_vars, **kwargs)
        await executor.execute_async()
        await executor.validate_print_calls_by_llm_async()
