# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------
import asyncio
import json
from typing import List
from unittest.mock import MagicMock, patch

import httpx
import pytest

from azure.ai.evaluation import AzureOpenAIModelConfiguration, evaluate
from azure.ai.evaluation._aoai.aoai_grader import AzureOpenAIGrader
from azure.ai.evaluation._byo_judge import AsyncByoProjectResponsesClient
from azure.ai.evaluation._common._http_client_scope import (
    _create_http_client,
    _create_transport,
    _http_client_scope,
)
from azure.ai.evaluation._evaluate._evaluate import _get_app_insights_exporter_options
from azure.ai.evaluation._exceptions import EvaluationException
from azure.core.pipeline.transport import AsyncHttpTransport, HttpTransport
from azure.ai.evaluation._legacy._adapters.tracing import ThreadPoolExecutorWithContext
from azure.ai.evaluation._legacy.prompty._prompty import AsyncPrompty

_PROMPTY = (
    "---\n"
    "name: factory-judge\n"
    "model:\n"
    "  api: chat\n"
    "  parameters:\n"
    "    temperature: 0.0\n"
    "inputs:\n"
    "  question:\n"
    "    type: string\n"
    "---\n"
    "system:\n"
    "You are a judge.\n"
    "\n"
    "user:\n"
    "{{question}}\n"
)

_COMPLETION = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "created": 1,
    "model": "judge",
    "choices": [
        {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "score: 5"}},
    ],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}


class _RecordingFactory:
    """Builds httpx clients whose requests are answered by a mock transport and recorded."""

    def __init__(self) -> None:
        self.requests: List[httpx.Request] = []
        self.clients: List[httpx.AsyncClient] = []

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(200, json=_COMPLETION)

    def __call__(self, *, is_async: bool):
        transport = httpx.MockTransport(self._handle)
        client = httpx.AsyncClient(transport=transport) if is_async else httpx.Client(transport=transport)
        self.clients.append(client)
        return client


@pytest.mark.unittest
class TestHttpClientScope:
    def test_no_client_outside_scope_and_scope_is_restored(self):
        factory = _RecordingFactory()

        assert _create_http_client(is_async=True) is None
        with _http_client_scope(http_client_factory=factory):
            assert isinstance(_create_http_client(is_async=True), httpx.AsyncClient)
        assert _create_http_client(is_async=True) is None

    def test_nested_scope_inherits_unset_factories_and_overrides_set_ones(self):
        outer, inner = _RecordingFactory(), _RecordingFactory()
        transport = MagicMock(spec=HttpTransport)

        with _http_client_scope(http_client_factory=outer, transport_factory=lambda *, is_async: transport):
            with _http_client_scope():
                _create_http_client(is_async=True)
                assert _create_transport(is_async=False) is transport
            with _http_client_scope(http_client_factory=inner):
                _create_http_client(is_async=True)
                assert _create_transport(is_async=False) is transport
        assert len(outer.clients) == 1 and len(inner.clients) == 1

    def test_factory_returning_none_uses_default(self):
        with _http_client_scope(
            http_client_factory=lambda *, is_async: None, transport_factory=lambda *, is_async: None
        ):
            assert _create_http_client(is_async=True) is None
            assert _create_transport(is_async=True) is None

    def test_rejects_non_callable_factory(self):
        with pytest.raises(TypeError, match="transport_factory"), _http_client_scope(transport_factory="nope"):
            pass

    @pytest.mark.parametrize("is_async", [True, False])
    def test_rejects_wrong_transport_type(self, is_async):
        def factory(*, is_async: bool):
            return MagicMock(spec=HttpTransport if is_async else AsyncHttpTransport)

        with _http_client_scope(transport_factory=factory), pytest.raises(TypeError, match="must return"):
            _create_transport(is_async=is_async)

    def test_concurrent_tasks_keep_their_own_factory(self):
        first, second = _RecordingFactory(), _RecordingFactory()

        async def use(factory):
            with _http_client_scope(http_client_factory=factory):
                await asyncio.sleep(0)
                return _create_http_client(is_async=True)

        async def main():
            return await asyncio.gather(use(first), use(second))

        clients = asyncio.run(main())
        assert first.clients == [clients[0]] and second.clients == [clients[1]]

    @pytest.mark.parametrize("is_async", [True, False])
    def test_rejects_wrong_client_type(self, is_async):
        def factory(*, is_async: bool):
            return httpx.Client() if is_async else httpx.AsyncClient()

        with _http_client_scope(http_client_factory=factory), pytest.raises(TypeError, match="must return"):
            _create_http_client(is_async=is_async)

    def test_scope_reaches_evaluator_worker_threads(self):
        factory = _RecordingFactory()

        with _http_client_scope(http_client_factory=factory), ThreadPoolExecutorWithContext() as executor:
            client = executor.submit(_create_http_client, is_async=False).result()

        assert isinstance(client, httpx.Client)
        assert factory.clients == [client]

    @pytest.mark.parametrize(
        "configuration",
        [
            {
                "type": "azure_openai",
                "azure_endpoint": "https://judge.openai.azure.com",
                "azure_deployment": "judge",
                "api_key": "fake-key",
                "api_version": "2024-10-21",
            },
            {"type": "openai", "base_url": "https://api.test/v1", "model": "judge", "api_key": "fake-key"},
        ],
    )
    def test_prompty_sends_through_scoped_client_and_closes_it(self, tmp_path, configuration):
        prompty_path = tmp_path / "judge.prompty"
        prompty_path.write_text(_PROMPTY, encoding="utf-8")
        factory = _RecordingFactory()
        model = {"configuration": configuration, "parameters": {"temperature": 0}}

        flow = AsyncPrompty.load(source=str(prompty_path), model=model, token_credential=MagicMock())
        with _http_client_scope(http_client_factory=factory):
            result = asyncio.run(flow(question="rate this"))

        assert "score: 5" in str(result)
        assert len(factory.requests) == 1
        assert json.loads(factory.requests[0].content)["messages"][-1]["content"] == "rate this"
        assert len(factory.clients) == 1 and factory.clients[0].is_closed

    def test_prompty_closes_scoped_client_when_request_fails(self, tmp_path):
        prompty_path = tmp_path / "judge.prompty"
        prompty_path.write_text(_PROMPTY, encoding="utf-8")
        clients: List[httpx.AsyncClient] = []

        def factory(*, is_async: bool):
            client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(400, json={})))
            clients.append(client)
            return client

        model = {
            "configuration": {
                "type": "openai",
                "base_url": "https://api.test/v1",
                "model": "judge",
                "api_key": "fake-key",
            },
        }
        flow = AsyncPrompty.load(source=str(prompty_path), model=model, token_credential=MagicMock())

        with _http_client_scope(http_client_factory=factory), pytest.raises(Exception):
            asyncio.run(flow(question="rate this"))
        assert len(clients) == 1 and clients[0].is_closed

    def test_grader_client_sends_through_scoped_client(self):
        factory = _RecordingFactory()
        model_config = AzureOpenAIModelConfiguration(
            azure_endpoint="https://judge.openai.azure.com",
            azure_deployment="judge",
            api_key="fake-key",
            api_version="2024-10-21",
        )
        grader = AzureOpenAIGrader(model_config=model_config, grader_config={})

        with _http_client_scope(http_client_factory=factory):
            client = grader.get_client()
        client.chat.completions.create(model="judge", messages=[{"role": "user", "content": "hi"}])

        assert len(factory.requests) == 1
        assert factory.requests[0].url.host == "judge.openai.azure.com"

    @pytest.mark.parametrize(
        "credential_config",
        [{}, {"credential_type": "ApiKey"}, {"credential_type": "ProjectManagedIdentity", "credential": MagicMock()}],
    )
    def test_app_insights_exporter_options_include_scoped_transport(self, credential_config):
        transport = MagicMock(spec=HttpTransport)
        requested = []

        def factory(*, is_async: bool):
            requested.append(is_async)
            return transport

        config = {"connection_string": "InstrumentationKey=fake-key", **credential_config}

        with _http_client_scope(transport_factory=factory):
            options = _get_app_insights_exporter_options(config)

        assert requested == [False]
        assert options["transport"] is transport
        assert options["disable_offline_storage"] is True
        default_options = _get_app_insights_exporter_options(config)
        assert "transport" not in default_options and "disable_offline_storage" not in default_options

    def test_byo_judge_uses_scoped_client_and_closes_it(self):
        pytest.importorskip("azure.ai.projects.aio")
        factory = _RecordingFactory()
        project_client = MagicMock()

        async def run():
            judge = AsyncByoProjectResponsesClient("byo-model", "https://project.test", MagicMock())
            with _http_client_scope(http_client_factory=factory):
                await judge._ensure_client()
            await judge.aclose()

        with patch("azure.ai.projects.aio.AIProjectClient", return_value=project_client):
            asyncio.run(run())

        kwargs = project_client.get_openai_client.call_args.kwargs
        assert kwargs["max_retries"] == 0 and kwargs["http_client"] is factory.clients[0]
        assert factory.clients[0].is_closed

    def test_byo_judge_without_scope_keeps_default_client(self):
        pytest.importorskip("azure.ai.projects.aio")
        project_client = MagicMock()

        with patch("azure.ai.projects.aio.AIProjectClient", return_value=project_client):
            judge = AsyncByoProjectResponsesClient("byo-model", "https://project.test", MagicMock())
            asyncio.run(judge._ensure_client())

        assert project_client.get_openai_client.call_args.kwargs == {"max_retries": 0}

    def test_evaluate_keywords_set_scope_for_the_run(self, tmp_path):
        data = tmp_path / "data.jsonl"
        data.write_text('{"query": "hi"}\n', encoding="utf-8")
        factory = _RecordingFactory()
        transport = MagicMock(spec=HttpTransport)
        observed = []

        def evaluator(query):
            client = _create_http_client(is_async=False)
            observed.append((client, _create_transport(is_async=False)))
            return {"score": 1}

        evaluate(
            data=str(data),
            evaluators={"probe": evaluator},
            http_client_factory=factory,
            transport_factory=lambda *, is_async: transport,
        )

        assert observed == [(factory.clients[0], transport)]
        assert _create_http_client(is_async=False) is None and _create_transport(is_async=False) is None

    def test_evaluate_rejects_factories_with_promptflow_client(self, tmp_path):
        data = tmp_path / "data.jsonl"
        data.write_text('{"query": "hi"}\n', encoding="utf-8")

        with pytest.raises(EvaluationException, match="promptflow batch client"):
            evaluate(
                data=str(data),
                evaluators={"probe": lambda query: {"score": 1}},
                http_client_factory=_RecordingFactory(),
                _use_pf_client=True,
            )
