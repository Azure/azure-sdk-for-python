# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
import ast
import re
from pathlib import Path

import pytest

import build_operation_uri_conditions
from operation_uri_conditions import OPERATION_URI_CONDITIONS
from sanitizer_conditions import URI_CONDITIONS, uri_condition

PROJECT = "https://Sanitized.services.ai.azure.com/api/projects/sanitized-project-name"
CONFTEST = Path(__file__).with_name("conftest.py")


def _matches(condition, uri):
    return re.search(condition["uriRegex"], uri) is not None


class TestSanitizerConditions:
    def test_generated_table_is_up_to_date(self):
        table, _, no_route, unreached = build_operation_uri_conditions.build()
        expected = {key: {"uriRegex": entry["uriRegex"]} for key, entry in table.items()}
        assert OPERATION_URI_CONDITIONS == expected, (
            "operation_uri_conditions.py is stale. Run: "
            "python tests/build_operation_uri_conditions.py tests/operation_uri_conditions.py"
        )
        assert not no_route
        assert not unreached

    def test_all_regexes_compile(self):
        for condition in URI_CONDITIONS.values():
            re.compile(condition["uriRegex"])

    def test_operation_condition_matches_only_its_route(self):
        condition = uri_condition("beta.models.pending_upload")
        assert _matches(condition, f"{PROJECT}/models/m/versions/1/startPendingUpload?api-version=v1")
        assert not _matches(condition, f"{PROJECT}/models/m/versions/1?api-version=v1")
        assert not _matches(condition, f"{PROJECT}/datasets/m/versions/1/startPendingUpload?api-version=v1")

    def test_path_parameter_does_not_match_action_suffix(self):
        condition = uri_condition("agents.get")
        assert _matches(condition, f"{PROJECT}/agents/my-agent?api-version=v1")
        assert not _matches(condition, f"{PROJECT}/agents/my-agent:enable?api-version=v1")
        assert not _matches(condition, f"{PROJECT}/agents/my-agent/versions?api-version=v1")

    def test_multiple_keys_match_any_route(self):
        condition = uri_condition("beta.models.pending_upload", "datasets.pending_upload", "arm")
        assert _matches(condition, f"{PROJECT}/models/m/versions/1/startPendingUpload")
        assert _matches(condition, f"{PROJECT}/datasets/d/versions/1/startPendingUpload")
        assert _matches(condition, "https://management.azure.com/subscriptions/x")
        assert not _matches(condition, f"{PROJECT}/datasets/d/versions/1")

    def test_arm_condition(self):
        condition = uri_condition("arm")
        assert _matches(condition, "https://management.azure.com/subscriptions/x?api-version=1")
        assert _matches(condition, "https://Sanitized.azure.com/subscriptions/x")
        assert not _matches(condition, f"{PROJECT}/openai/v1/responses?s=azure")

    def test_unknown_key_raises(self):
        with pytest.raises(KeyError, match="beta.models.not_an_operation"):
            uri_condition("beta.models.pending_upload", "beta.models.not_an_operation")
        with pytest.raises(KeyError, match=r"beta\.models\.\*"):
            uri_condition("beta.models.*")

    def test_all_condition_matches_every_request(self):
        condition = uri_condition("all")
        assert _matches(condition, f"{PROJECT}/models/m/versions/1")
        assert _matches(condition, "https://management.azure.com/subscriptions/x")
        assert _matches(condition, "https://Sanitized.blob.core.windows.net/container")

    def test_openai_conditions(self):
        condition = uri_condition("openai.files")
        assert _matches(condition, f"{PROJECT}/openai/v1/files/file-abc/content")
        assert _matches(condition, f"{PROJECT}/openai/files?api-version=v1")
        assert not _matches(condition, f"{PROJECT}/openai/v1/fine_tuning/jobs")
        assert not _matches(condition, f"{PROJECT}/openai/v1/filesystem")
        assert _matches(uri_condition("openai.fine_tuning"), f"{PROJECT}/openai/v1/fine_tuning/jobs/ftjob-1")
        assert _matches(uri_condition("openai.evals"), f"{PROJECT}/openai/v1/evals/eval_1/runs")
        assert _matches(uri_condition("openai.responses"), f"{PROJECT}/openai/v1/responses")
        assert _matches(uri_condition("openai.conversations"), f"{PROJECT}/openai/v1/conversations/conv_1/items")

    def test_every_conftest_regex_sanitizer_has_literal_uri_condition(self):
        # Session-wide rules in conftest.py apply to every recording, so each must be scoped by a condition.
        tree = ast.parse(CONFTEST.read_text(encoding="utf-8"))
        calls = 0
        problems = []
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "add_general_regex_sanitizer"
            ):
                continue
            calls += 1
            condition = next((kw.value for kw in node.keywords if kw.arg == "condition"), None)
            if not (
                isinstance(condition, ast.Call)
                and isinstance(condition.func, ast.Name)
                and condition.func.id == "uri_condition"
                and condition.args
                and all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in condition.args)
            ):
                problems.append(f"conftest.py:{node.lineno}: condition must be uri_condition(<string literal keys>)")
                continue
            unknown = [a.value for a in condition.args if a.value not in URI_CONDITIONS]
            if unknown:
                problems.append(f"conftest.py:{node.lineno}: unknown keys {unknown}")
        assert calls
        assert not problems, "\n".join(problems)

    def test_path_parameter_allows_colon_without_sibling_action(self):
        condition = uri_condition("voice_agents.telephony.get_binding")
        assert _matches(condition, f"{PROJECT}/agents/a/telephony/bindings/twilio:%2B12025550183?api-version=v1")

    def test_multi_request_method_matches_all_its_requests(self):
        condition = uri_condition("connections.get")
        assert _matches(condition, f"{PROJECT}/connections/c?api-version=v1")
        assert _matches(condition, f"{PROJECT}/connections/c/getConnectionWithCredentials?api-version=v1")
        assert not _matches(condition, f"{PROJECT}/connections?api-version=v1")

    def test_blob_condition(self):
        condition = uri_condition("blob")
        assert _matches(condition, "https://sa0123456789abcd.blob.core.windows.net/c-pr-x/f.txt?sig=abc")
        assert _matches(condition, "https://Sanitized.blob.core.windows.net/container")
        assert not _matches(condition, f"{PROJECT}/datasets/d/versions/1?sig=abc")

    def test_no_keys_raises(self):
        with pytest.raises(ValueError):
            uri_condition()
