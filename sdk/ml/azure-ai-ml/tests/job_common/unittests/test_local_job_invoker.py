import io
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import quote_plus

import pytest

from azure.ai.ml._azure_environments import ALLOW_TEST_ENVIRONMENT_URLS_ENV_VAR, AzureEnvironments
from azure.ai.ml._utils._http_utils import HttpPipeline
from azure.ai.ml.constants._common import AZUREML_RUNS_DIR
from azure.ai.ml.exceptions import ErrorCategory, JobException, MlException, ValidationException
from azure.ai.ml.operations import _local_job_invoker
from azure.ai.ml.operations._local_job_invoker import (
    _create_posix_local_run_directory,
    _get_creationflags_and_startupinfo_for_background_process,
    _safe_tar_extractall,
    get_execution_service_response,
    invoke_command,
    patch_invocation_script_serialization,
    start_run_if_local,
    unzip_to_temporary_file,
)
from azure.core.pipeline.transport import HttpTransport
from azure.core.utils import CaseInsensitiveDict


def _local_job_definition(execution_service_url: str, body: str = '{"SnapshotId": "snapshot"}') -> MagicMock:
    job_definition = MagicMock()
    job_definition.properties.services = {
        "Local": MagicMock(endpoint=f"{execution_service_url}&fake={quote_plus(body)}")
    }
    return job_definition


@pytest.mark.unittest
@pytest.mark.training_experiences_test
class TestLocalJobInvoker:
    def test_execution_service_rejection_describes_the_expected_domain(self):
        pipeline = MagicMock()
        job = _local_job_definition("https://example.invalid/path?query=not-for-logs")

        with pytest.raises(ValidationException) as exc_info:
            get_execution_service_response(job, "test-token", pipeline, AzureEnvironments.ENV_DEFAULT)

        error = exc_info.value
        assert "example.invalid" in str(error)
        assert "api.azureml.ms" in str(error)
        assert "not-for-logs" not in str(error)
        assert "example.invalid" not in error.no_personal_data_message
        assert error.error_category == ErrorCategory.USER_ERROR

    def test_execution_service_propagates_cloud_lookup_error(self, monkeypatch):
        message = "Unknown cloud environment"
        error = MlException(message=message, no_personal_data_message=message)
        monkeypatch.setattr(_local_job_invoker, "_is_trusted_aml_execution_service_url", MagicMock(side_effect=error))
        pipeline = MagicMock()
        job = _local_job_definition("https://eastus.api.azureml.ms/execution/v1.0")

        with pytest.raises(MlException) as exc_info:
            get_execution_service_response(job, "test-token", pipeline, AzureEnvironments.ENV_DEFAULT)

        assert exc_info.value is error
        pipeline.post.assert_not_called()

    @pytest.mark.parametrize(
        "body, message",
        [
            ("[]", "payload must be a JSON object"),
            ("{", "Expecting property name"),
            ('{"SnapshotId": 123}', "SnapshotId must be a string"),
        ],
    )
    def test_execution_service_rejects_invalid_payload(self, body, message):
        pipeline = MagicMock()
        job = _local_job_definition("https://eastus.api.azureml.ms/execution/v1.0", body)

        with pytest.raises(JobException, match=message):
            get_execution_service_response(job, "test-token", pipeline, AzureEnvironments.ENV_DEFAULT)

        pipeline.post.assert_not_called()

    def test_execution_service_rejects_redirect_response(self):
        transport = MagicMock(spec=HttpTransport)
        transport.send.side_effect = [
            MagicMock(status_code=307, headers=CaseInsensitiveDict({"Location": "https://redirect.invalid/"})),
            MagicMock(status_code=200, headers={}, content=b"bundle"),
        ]
        pipeline = HttpPipeline(transport=transport)
        job = _local_job_definition("https://eastus.api.azureml.ms/execution/v1.0")

        with pytest.raises(JobException, match="did not return a successful response"):
            get_execution_service_response(job, "test-token", pipeline, AzureEnvironments.ENV_DEFAULT)

        transport.send.assert_called_once()

    def test_serialize_patch(self):
        in_text = """unread strings
        everythng before are ignored
        continue to ignore --snapshots '"""
        in_text += '[{"Id": "abc-123"}]'
        in_text += """' Everything after is ignored"""

        expected_out = (
            """unread strings
        everythng before are ignored
        continue to ignore --snapshots"""
            + ' "[{\\"Id\\": \\"abc-123\\"}]" '
            + """Everything after is ignored"""
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            with tempfile.NamedTemporaryFile(mode="w", delete=False, dir=temp_dir) as f:
                f.write(in_text)
                f.flush()
                patch_invocation_script_serialization(Path(f.name).resolve())
            assert Path(f.name).read_text() == expected_out

    def test_serialize_patch_no_op(self):
        # Validate that the previously escaped string does not modify if funciton is run
        dummy_file = Path("./dummy_file2.txt").resolve()
        expected_out = (
            """unread strings
        everythng before are ignored
        continue to ignore --snapshots"""
            + ' "[{\\"Id\\": \\"abc-123\\"}]" '
            + """Everything after is ignored"""
        )
        dummy_file.write_text(expected_out)
        # Should change nothing if correctly serialized
        patch_invocation_script_serialization(dummy_file)

        assert dummy_file.read_text() == expected_out
        dummy_file.unlink()

    def test_creation_flags(self):
        flags = _get_creationflags_and_startupinfo_for_background_process()
        if os.name == "nt":
            assert flags["creationflags"] == 16
            assert flags["startupinfo"] is not None
            # After validating Windows flags, rerun with override os set.
            flags = _get_creationflags_and_startupinfo_for_background_process("linux")

        assert flags == {"stderr": -2, "stdin": -3, "stdout": -3}

    @pytest.mark.skipif(os.name == "nt", reason="POSIX invocation")
    def test_invoke_command_with_spaces_in_path(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "local run"
        script = project_dir / "azureml-setup" / "Invocation.sh"
        script.parent.mkdir(parents=True)
        script.write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")
        popen = subprocess.Popen
        processes = []

        def capture_process(*args, **kwargs):
            process = popen(*args, **kwargs)
            if kwargs.get("cwd") == project_dir:
                processes.append(process)
            return process

        monkeypatch.setattr(subprocess, "Popen", capture_process)
        invoke_command(project_dir)
        assert len(processes) == 1
        try:
            assert processes[0].wait(timeout=10) == 0
        finally:
            if processes[0].poll() is None:
                processes[0].kill()
                processes[0].wait()

    @pytest.mark.skipif(os.name != "nt", reason="Windows invocation")
    def test_invoke_command_does_not_run_cmd_from_working_directory(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "local run"
        script = project_dir / "azureml-setup" / "Invocation.bat"
        script.parent.mkdir(parents=True)
        script.write_text("exit /b 0\n", encoding="utf-8")
        (tmp_path / "cmd.exe").write_bytes(b"")
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("ComSpec", "cmd.exe")
        popen = MagicMock()
        monkeypatch.setattr(subprocess, "Popen", popen)

        invoke_command(project_dir)

        assert popen.call_args.args[0] == [
            os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe"),
            "/c",
            str(script),
        ]

    def test_failed_launch_removes_extracted_bundle(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "bundle"
        project_dir.mkdir()
        monkeypatch.setattr(_local_job_invoker, "get_execution_service_response", lambda *args: (b"", "snapshot"))
        monkeypatch.setattr(_local_job_invoker, "unzip_to_temporary_file", lambda content: project_dir)
        monkeypatch.setattr(_local_job_invoker, "invoke_command", MagicMock(side_effect=OSError("launch failed")))
        with pytest.raises(MlException, match="launch failed"):
            start_run_if_local(
                MagicMock(), MagicMock(), "https://example.com", MagicMock(), AzureEnvironments.ENV_DEFAULT
            )
        assert not project_dir.exists()

    @pytest.mark.parametrize(
        "cloud_name, host",
        [
            (AzureEnvironments.ENV_DEFAULT, "eastus.api.azureml.ms"),
            (AzureEnvironments.ENV_DEFAULT, "eastus.experiments.azureml.net"),
            (AzureEnvironments.ENV_CHINA, "chinaeast2.api.ml.azure.cn"),
            (AzureEnvironments.ENV_US_GOVERNMENT, "usgovarizona.api.ml.azure.us:443"),
        ],
    )
    def test_execution_service_response_sends_token_to_trusted_url(self, cloud_name, host):
        execution_service_url = f"https://{host}/execution/v1.0/startrun?run=1"
        requests_pipeline = MagicMock()
        requests_pipeline.post.return_value.status_code = 200
        requests_pipeline.post.return_value.content = b"bundle"

        response = get_execution_service_response(
            _local_job_definition(execution_service_url), "token", requests_pipeline, cloud_name
        )

        assert response == (b"bundle", "snapshot")
        requests_pipeline.post.assert_called_once_with(
            execution_service_url,
            json={"SnapshotId": "snapshot"},
            headers={"Authorization": "Bearer token"},
            permit_redirects=False,
        )

    @pytest.mark.parametrize(
        "execution_service_url",
        [
            "https://untrusted.invalid/execution/v1.0/startrun?run=1",
            "http://eastus.api.azureml.ms/execution/v1.0/startrun?run=1",
            "https://eastus.api.azureml.ms.untrusted.invalid/execution/v1.0/startrun?run=1",
            "https://chinaeast2.api.ml.azure.cn/execution/v1.0/startrun?run=1",
            "https://eastus.api.azureml.ms:8443/execution/v1.0/startrun?run=1",
        ],
    )
    def test_execution_service_response_rejects_untrusted_url(self, execution_service_url):
        requests_pipeline = MagicMock()

        with pytest.raises(ValidationException, match="Execution Service URL for the local run is not trusted"):
            get_execution_service_response(
                _local_job_definition(execution_service_url), "token", requests_pipeline, AzureEnvironments.ENV_DEFAULT
            )

        requests_pipeline.post.assert_not_called()

    @pytest.mark.parametrize(
        "execution_service_url",
        [
            "https://master.api.azureml-test.ms/execution/v1.0/startrun?run=1",
            "https://master.experiments.azureml-test.net/execution/v1.0/startrun?run=1",
        ],
    )
    def test_execution_service_response_only_trusts_test_environments_when_allowed(
        self, monkeypatch, execution_service_url
    ):
        requests_pipeline = MagicMock()
        requests_pipeline.post.return_value.status_code = 200
        requests_pipeline.post.return_value.content = b"bundle"
        job_definition = _local_job_definition(execution_service_url)

        monkeypatch.delenv(ALLOW_TEST_ENVIRONMENT_URLS_ENV_VAR, raising=False)
        with pytest.raises(
            ValidationException, match="Execution Service URL for the local run is not trusted"
        ) as error:
            get_execution_service_response(job_definition, "token", requests_pipeline, AzureEnvironments.ENV_DEFAULT)
        requests_pipeline.post.assert_not_called()
        assert "'api.azureml-test.ms'" not in str(error.value)
        assert "'experiments.azureml-test.net'" not in str(error.value)

        monkeypatch.setenv(ALLOW_TEST_ENVIRONMENT_URLS_ENV_VAR, "true")
        with pytest.raises(ValidationException, match="Execution Service URL for the local run is not trusted"):
            get_execution_service_response(job_definition, "token", requests_pipeline, AzureEnvironments.ENV_CHINA)
        requests_pipeline.post.assert_not_called()

        response = get_execution_service_response(
            job_definition, "token", requests_pipeline, AzureEnvironments.ENV_DEFAULT
        )
        assert response == (b"bundle", "snapshot")

    def test_start_run_if_local_checks_execution_service_url_before_requesting_token(self):
        credential = MagicMock()
        requests_pipeline = MagicMock()

        with pytest.raises(ValidationException, match="Execution Service URL for the local run is not trusted"):
            start_run_if_local(
                _local_job_definition("https://untrusted.invalid/execution/v1.0/startrun?run=1"),
                credential,
                "https://management.azure.com",
                requests_pipeline,
                AzureEnvironments.ENV_DEFAULT,
            )

        credential.get_token.assert_not_called()
        requests_pipeline.post.assert_not_called()


@pytest.mark.unittest
@pytest.mark.training_experiences_test
class TestUnzipPathTraversalPrevention:
    """Tests for ZIP path traversal prevention in unzip_to_temporary_file."""

    def test_normal_zip_extracts_successfully(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("azureml-setup/invocation.sh", "#!/bin/bash\necho hello\n")
            zf.writestr("azureml-setup/config.json", '{"key": "value"}')
        zip_bytes = buf.getvalue()

        result = unzip_to_temporary_file(zip_bytes)

        try:
            assert result.exists()
            assert (result / "azureml-setup" / "invocation.sh").exists()
            assert (result / "azureml-setup" / "config.json").exists()
        finally:
            if result.exists():
                shutil.rmtree(result, ignore_errors=True)

    def test_extracts_to_private_directory_without_reusing_job_path(self, tmp_path, monkeypatch):
        monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))

        preexisting_dir = tmp_path / AZUREML_RUNS_DIR / "preexisting-run"
        preexisting_invocation = preexisting_dir / "azureml-setup" / "Invocation.sh"
        preexisting_invocation.parent.mkdir(parents=True)
        preexisting_invocation.write_text("preexisting invocation")

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("azureml-setup/Invocation.sh", "#!/bin/bash\nexit 0\n")

        results = []
        try:
            for _ in range(2):
                result = unzip_to_temporary_file(buf.getvalue())
                results.append(result)
                assert result != preexisting_dir
                assert (result / "azureml-setup" / "Invocation.sh").is_file()
                if os.name != "nt":
                    assert stat.S_IMODE(result.stat().st_mode) == 0o700
                else:
                    assert tmp_path not in result.parents
            assert results[0] != results[1]
            assert preexisting_invocation.read_text() == "preexisting invocation"
        finally:
            for result in results:
                shutil.rmtree(result, ignore_errors=True)

    @pytest.mark.skipif(os.name != "nt", reason="Windows access controls are required")
    def test_windows_run_directory_acl(self, monkeypatch):
        result = _local_job_invoker._create_windows_local_run_directory()
        try:
            monkeypatch.setenv("AZUREML_TEST_LOCAL_RUN_DIRECTORY", str(result))
            acl = subprocess.check_output(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-Command",
                    "[IO.Directory]::GetAccessControl($env:AZUREML_TEST_LOCAL_RUN_DIRECTORY)"
                    ".GetSecurityDescriptorSddlForm('Access')",
                ],
                text=True,
            ).strip()
            assert acl.startswith("D:P")
            assert acl.count("(") == 2 and ";;;OW)" in acl and ";;;SY)" in acl
        finally:
            shutil.rmtree(result)

    @pytest.mark.skipif(os.name == "nt", reason="POSIX directory permissions are required")
    def test_rejects_unprotected_ancestor_and_uses_fallback(self, tmp_path):
        temp_root = tmp_path / "unprotected"
        temp_root.mkdir()
        temp_root.chmod(0o777)
        child = temp_root / "private"
        child.mkdir(mode=0o700)

        try:
            with pytest.raises(PermissionError, match="protected from other users"):
                _create_posix_local_run_directory((child,))
            result = _create_posix_local_run_directory((child, Path("/tmp")))
            try:
                assert result.parent == Path("/tmp").resolve()
            finally:
                shutil.rmtree(result)
        finally:
            temp_root.chmod(0o700)

    @pytest.mark.skipif(os.name == "nt", reason="POSIX directory ownership is required")
    @pytest.mark.parametrize("foreign_owned", ("root", "ancestor"))
    def test_rejects_foreign_owned_directory(self, tmp_path, monkeypatch, foreign_owned):
        candidate = tmp_path / "parent" / "private"
        candidate.mkdir(parents=True)
        candidate = candidate.resolve()
        untrusted = candidate if foreign_owned == "root" else candidate.parent
        effective_uid = os.geteuid()

        def directory_status(path):
            owner = effective_uid + 1 if path == untrusted else effective_uid
            return os.stat_result((stat.S_IFDIR | 0o700, 0, 0, 1, owner, 0, 0, 0, 0, 0))

        create_directory = MagicMock(side_effect=AssertionError("Untrusted directory must not be used"))
        with monkeypatch.context() as context:
            context.setattr(Path, "lstat", directory_status)
            context.setattr(tempfile, "mkdtemp", create_directory)
            with pytest.raises(PermissionError, match="protected from other users"):
                _create_posix_local_run_directory((candidate,))
        create_directory.assert_not_called()

    def test_zip_with_path_traversal_is_rejected(self, tmp_path, monkeypatch):
        project_dir = tmp_path / "bundle"
        project_dir.mkdir()
        monkeypatch.setattr(_local_job_invoker, "_create_windows_local_run_directory", lambda: project_dir)
        monkeypatch.setattr(_local_job_invoker, "_create_posix_local_run_directory", lambda candidates: project_dir)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("azureml-setup/invocation.sh", "#!/bin/bash\necho hello\n")
            zf.writestr("../../etc/evil.sh", "#!/bin/bash\necho pwned\n")
        zip_bytes = buf.getvalue()

        with pytest.raises(ValueError, match="path traversal"):
            unzip_to_temporary_file(zip_bytes)
        assert not project_dir.exists()

    def test_zip_with_absolute_path_is_rejected(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            if os.name == "nt":
                zf.writestr("C:/Windows/Temp/evil.sh", "#!/bin/bash\necho pwned\n")
            else:
                zf.writestr("/tmp/evil.sh", "#!/bin/bash\necho pwned\n")
        zip_bytes = buf.getvalue()

        with pytest.raises(ValueError, match="path traversal"):
            unzip_to_temporary_file(zip_bytes)


@pytest.mark.unittest
@pytest.mark.training_experiences_test
class TestSafeTarExtract:
    """Tests for tar path traversal prevention in _safe_tar_extractall."""

    def test_normal_tar_extracts_successfully(self):
        with tempfile.TemporaryDirectory() as dest:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tar:
                data = b"normal content"
                info = tarfile.TarInfo(name="vm-bootstrapper")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            buf.seek(0)

            with tarfile.open(fileobj=buf, mode="r") as tar:
                _safe_tar_extractall(tar, dest)

            assert os.path.exists(os.path.join(dest, "vm-bootstrapper"))

    def test_tar_with_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as dest:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tar:
                data = b"evil content"
                info = tarfile.TarInfo(name="../../evil_script.sh")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            buf.seek(0)

            with tarfile.open(fileobj=buf, mode="r") as tar:
                with pytest.raises(ValueError):
                    _safe_tar_extractall(tar, dest)

    def test_tar_with_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as dest:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tar:
                info = tarfile.TarInfo(name="evil_link")
                info.type = tarfile.SYMTYPE
                info.linkname = "/etc/passwd"
                tar.addfile(info)
            buf.seek(0)

            with tarfile.open(fileobj=buf, mode="r") as tar:
                with pytest.raises(ValueError):
                    _safe_tar_extractall(tar, dest)

    def test_tar_with_hardlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as dest:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w") as tar:
                info = tarfile.TarInfo(name="evil_hardlink")
                info.type = tarfile.LNKTYPE
                info.linkname = "/etc/shadow"
                tar.addfile(info)
            buf.seek(0)

            with tarfile.open(fileobj=buf, mode="r") as tar:
                with pytest.raises(ValueError):
                    _safe_tar_extractall(tar, dest)
