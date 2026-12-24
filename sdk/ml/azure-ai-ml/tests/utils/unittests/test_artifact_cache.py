# ---------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# ---------------------------------------------------------

import errno
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
from test_utilities.artifact_fixtures import (
    _MODULE,
    _PARAMETERS,
    artifact_cache,
    check_artifact_tool_environment,
    download,
)

from azure.ai.ml._utils._artifact_utils import ArtifactCache, _is_reserved_windows_name, _run_azure_cli
from azure.ai.ml._utils._executable_utils import find_executable_on_path
from azure.ai.ml.entities._component._additional_includes import AdditionalIncludes

pytestmark = [pytest.mark.unittest, pytest.mark.core_sdk_test]


def _cache_path(cache, parameters):
    return (
        cache.cache_directory
        / cache._format_organization_name(parameters["organization"])
        / parameters["project"]
        / parameters["feed"]
        / parameters["name"]
        / parameters["version"]
    )


def _directory_link(link, target, run=subprocess.run):
    if os.name == "nt":
        run(
            [os.environ["COMSPEC"], "/c", "mklink", "/J", str(link), str(target)],
            check=True,
            capture_output=True,
        )
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.mark.parametrize("method", ["get", "set"])
@pytest.mark.parametrize("field", ["project", "feed", "name", "version"])
@pytest.mark.parametrize(
    "value",
    [
        "",
        ".",
        "..",
        "../outside",
        r"..\outside",
        "/outside",
        r"\outside",
        r"C:\outside",
        "C:outside",
        r"\\server\share",
        r"\\?\C:\outside",
        "name:stream",
        "name.",
        "name ",
        "NUL",
        "CON.txt",
        "NUL.*",
        "CON.*",
        "name\x00",
        "name\n",
        "name\t",
        "name?",
        "name|",
        42,
    ],
)
def test_invalid_cache_components_rejected_before_access(artifact_cache, tmp_path, mocker, method, field, value):
    parameters = dict(_PARAMETERS, **{field: value})
    check = mocker.patch.object(artifact_cache, "_check_artifacts", side_effect=AssertionError("Unexpected cache read"))
    run = mocker.patch(f"{_MODULE}.subprocess.run", side_effect=AssertionError("Unexpected process"))
    staging = mocker.patch(f"{_MODULE}.tempfile.mkdtemp", return_value=str(tmp_path / "unused"))

    with pytest.raises(ValueError, match="Artifact"):
        getattr(artifact_cache, method)(**parameters)

    check.assert_not_called()
    run.assert_not_called()
    staging.assert_not_called()


@pytest.mark.parametrize("field", ["feed", "name", "version"])
def test_required_cache_components_cannot_be_none(artifact_cache, mocker, field):
    run = mocker.patch(f"{_MODULE}.subprocess.run")
    with pytest.raises(ValueError, match="Artifact"):
        artifact_cache.get(**dict(_PARAMETERS, **{field: None}), resolve=False)
    run.assert_not_called()


@pytest.mark.parametrize("organization", ["", 42])
def test_cache_rejects_invalid_organization_type(artifact_cache, organization):
    with pytest.raises(ValueError, match="organization"):
        artifact_cache.get(**dict(_PARAMETERS, organization=organization), resolve=False)


@pytest.mark.parametrize("method", ["get", "set"])
def test_cache_rejects_absolute_paths_without_touching_outside_files(artifact_cache, tmp_path, mocker, method):
    outside = tmp_path / "outside"
    outside.mkdir()
    canary = outside / "canary.txt"
    canary.write_text("unchanged", encoding="utf-8")
    run = mocker.patch(f"{_MODULE}.subprocess.run", side_effect=AssertionError("Unexpected process"))

    with pytest.raises(ValueError, match="Artifact"):
        getattr(artifact_cache, method)(**dict(_PARAMETERS, version=str(outside)))

    assert canary.read_text(encoding="utf-8") == "unchanged"
    assert list(outside.iterdir()) == [canary]
    run.assert_not_called()


@pytest.mark.parametrize("method", ["get", "set"])
def test_cache_rejects_directory_links_outside_root(artifact_cache, tmp_path, mocker, method):
    outside = tmp_path / "cache-other"
    outside.mkdir()
    canary = outside / "canary.txt"
    canary.write_text("unchanged", encoding="utf-8")
    organization_path = artifact_cache.cache_directory / artifact_cache._format_organization_name(
        _PARAMETERS["organization"]
    )
    _directory_link(organization_path, outside)
    run = mocker.patch(f"{_MODULE}.subprocess.run", side_effect=AssertionError("Unexpected process"))

    with pytest.raises(ValueError, match="cache"):
        getattr(artifact_cache, method)(**_PARAMETERS)

    assert canary.read_text(encoding="utf-8") == "unchanged"
    assert list(outside.iterdir()) == [canary]
    run.assert_not_called()


def test_cache_rejects_checksum_link_outside_root(artifact_cache, tmp_path, mocker):
    path = _cache_path(artifact_cache, _PARAMETERS)
    path.mkdir(parents=True)
    checksum = artifact_cache._get_checksum_path(path)
    outside = tmp_path / "outside"
    outside.mkdir()
    _directory_link(checksum, outside)
    run = mocker.patch(f"{_MODULE}.subprocess.run")

    with pytest.raises(ValueError, match="cache"):
        artifact_cache.get(**_PARAMETERS)

    assert outside.is_dir()
    run.assert_not_called()


@pytest.mark.parametrize("scope", ["project", "organization", "Project"])
def test_cache_download_checksum_and_hit(artifact_cache, download, scope):
    parameters = dict(_PARAMETERS, scope=scope)
    path = artifact_cache.get(**parameters)
    assert path == _cache_path(artifact_cache, parameters).resolve()
    assert (path / "payload.txt").read_text(encoding="utf-8") == "package content"
    assert artifact_cache._check_artifacts(path)
    assert artifact_cache.get(**parameters) == path
    assert download.call_count == 1
    command = download.call_args.args[0]
    assert command[command.index("--scope") + 1] == scope.lower()


def test_cache_resolve_false_does_not_download(artifact_cache, download):
    assert artifact_cache.get(**_PARAMETERS, resolve=False) is None
    download.assert_not_called()


@pytest.mark.parametrize("resolve", [False, True])
def test_cache_hit_does_not_retry(artifact_cache, download, mocker, resolve):
    path = artifact_cache.set(**_PARAMETERS)
    check = mocker.spy(artifact_cache, "_check_artifacts")
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    assert artifact_cache.get(**_PARAMETERS, resolve=resolve) == path

    check.assert_called_once_with(path)
    sleep.assert_not_called()
    assert download.call_count == 1


def test_cache_resolve_false_preserves_incomplete_cache(artifact_cache, download, mocker):
    path = _cache_path(artifact_cache, _PARAMETERS)
    path.mkdir(parents=True)
    payload = path / "payload.txt"
    payload.write_text("package content", encoding="utf-8")
    check = mocker.spy(artifact_cache, "_check_artifacts")
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    assert artifact_cache.get(**_PARAMETERS, resolve=False) is None

    check.assert_called_once_with(path)
    sleep.assert_not_called()
    download.assert_not_called()
    assert payload.read_text(encoding="utf-8") == "package content"


def test_cache_defaults_are_resolved_before_download(artifact_cache, download):
    parameters = {key: value for key, value in _PARAMETERS.items() if key not in ("organization", "project")}
    path = artifact_cache.set(**parameters)
    assert path == _cache_path(artifact_cache, _PARAMETERS).resolve()
    command = download.call_args.args[0]
    assert command[command.index("--org") + 1] == _PARAMETERS["organization"]
    assert command[command.index("--project") + 1] == _PARAMETERS["project"]


def test_download_preserves_valid_legacy_organization(artifact_cache, download):
    parameters = dict(_PARAMETERS, organization="https://TEST-ORG.VISUALSTUDIO.COM:443/")
    assert artifact_cache.set(**parameters) == _cache_path(artifact_cache, parameters).resolve()
    command = download.call_args.args[0]
    assert command[command.index("--org") + 1] == parameters["organization"]


def test_download_rejects_unsupported_scope(artifact_cache, download):
    with pytest.raises(ValueError, match="Artifact scope"):
        artifact_cache.set(**dict(_PARAMETERS, scope="workspace"))
    download.assert_not_called()


@pytest.mark.parametrize(
    "directory, launcher, python_path, installer, flag",
    [
        ("wbin", "az.CMD", "python.exe", "MSI", "-IBm"),
        ("bin", "az.cmd", "python.exe", "ZIP", "-IBm"),
        ("shims", "az.cmd", "python.exe", "ZIP", "-IBm"),
        ("Scripts", "az.BAT", "Scripts/python.exe", "PIP", "-Im"),
        ("Scripts", "az.bat", "python.exe", "PIP", "-Im"),
    ],
)
def test_windows_download_uses_cli_python(
    artifact_cache, download, tmp_path, monkeypatch, mocker, directory, launcher, python_path, installer, flag
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AZURE_DEVOPS_EXT_ARTIFACTTOOL_OVERRIDE_PATH", "test-tool")
    launcher_path = tmp_path / directory / launcher
    launcher_path.parent.mkdir()
    launcher_path.touch()
    if directory == "shims":
        zip_bin = tmp_path / "bin"
        zip_bin.mkdir()
        (zip_bin / "az.cmd").touch()
        monkeypatch.setenv("AZURE_CLI_PATH", str(zip_bin))
    python = tmp_path / python_path
    python.touch()
    mocker.patch(f"{_MODULE}.os", wraps=os, environ=os.environ).name = "nt"
    mocker.patch(f"{_MODULE}.find_executable_on_path", return_value=str(launcher_path))
    mocker.stop(artifact_cache.check_artifact_extension)
    write_package = download.side_effect
    download.side_effect = lambda command, **kwargs: (
        write_package(command, **kwargs) if "--path" in command else mocker.Mock(returncode=0)
    )

    artifact_cache.set(**_PARAMETERS)

    probe = download.call_args_list[0]
    assert probe.args[0] == [str(python), flag, "azure.cli", "artifacts", "--help", "--yes"]
    command = download.call_args.args[0]
    assert command[:4] == [str(python), flag, "azure.cli", "artifacts"]
    assert command[command.index("--project") + 1] == _PARAMETERS["project"]
    assert download.call_args.kwargs["env"]["AZ_INSTALLER"] == installer
    assert download.call_args.kwargs["env"]["AZURE_DEVOPS_EXT_ARTIFACTTOOL_OVERRIDE_PATH"] == "test-tool"


def test_cli_runner_preserves_exit_code_and_diagnostics_with_non_utf8_output():
    command = [sys.executable, "-c", "import sys; sys.stderr.buffer.write(b'CLI error: \\xe9'); sys.exit(7)"]
    result = _run_azure_cli(command, encoding="utf-8")

    assert result.returncode == 7
    assert result.stderr == "CLI error: \ufffd"


@pytest.mark.parametrize(
    "directory, launcher, cli_path",
    [
        ("wbin", "az.cmd", None),
        ("Scripts", "az.bat", None),
        ("shims", "az.cmd", None),
        ("shims", "az.cmd", "bin"),
        ("shims", "az.cmd", "wbin"),
    ],
)
def test_windows_download_rejects_unusable_batch_launcher(
    artifact_cache, download, tmp_path, monkeypatch, mocker, directory, launcher, cli_path
):
    monkeypatch.delenv("AZURE_CLI_PATH", raising=False)
    if cli_path:
        monkeypatch.chdir(tmp_path)
        candidate = tmp_path / cli_path
        candidate.mkdir()
        (candidate / "az.cmd").touch()
        (tmp_path / "python.exe").touch()
        monkeypatch.setenv("AZURE_CLI_PATH", cli_path if cli_path == "bin" else str(candidate))
    mocker.patch(f"{_MODULE}.os", wraps=os, environ=os.environ).name = "nt"
    launcher_path = tmp_path / directory / launcher
    mocker.patch(f"{_MODULE}.find_executable_on_path", return_value=str(launcher_path))

    with pytest.raises(RuntimeError, match="ahead of it on PATH") as exc:
        artifact_cache.set(**_PARAMETERS)
    assert str(launcher_path) in str(exc.value)
    download.assert_not_called()


@pytest.mark.parametrize("launcher", [os.path.join(".", "az.cmd"), "az.exe", "az"])
def test_cli_runner_rejects_launcher_in_working_directory(tmp_path, monkeypatch, mocker, launcher):
    directory = tmp_path / "bin"
    directory.mkdir()
    monkeypatch.chdir(directory)
    (directory / "az.exe").touch()
    (tmp_path / "python.exe").touch()
    mocker.patch(f"{_MODULE}.os", wraps=os, environ=os.environ).name = "nt"
    run = mocker.patch(f"{_MODULE}.subprocess.run")

    with pytest.raises(RuntimeError, match="must be an absolute path"):
        _run_azure_cli([launcher, "artifacts", "--help", "--yes"])
    run.assert_not_called()


def _planted_and_installed_program(tmp_path, monkeypatch, name):
    name = name + ".exe" if os.name == "nt" else name
    working_directory = tmp_path / "repo"
    working_directory.mkdir()
    (working_directory / name).write_bytes(b"")
    program = tmp_path / "installed" / name
    program.parent.mkdir()
    program.write_bytes(b"")
    program.chmod(0o755)
    monkeypatch.chdir(working_directory)
    monkeypatch.setenv("PATH", str(program.parent))
    return program


def test_download_runs_azure_cli_from_path(artifact_cache, download, tmp_path, monkeypatch, mocker):
    az = _planted_and_installed_program(tmp_path, monkeypatch, "az")
    mocker.patch(f"{_MODULE}.find_executable_on_path", wraps=find_executable_on_path)

    artifact_cache.set(**_PARAMETERS)

    assert Path(download.call_args.args[0][0]) == az


def test_git_origin_lookup_runs_git_from_path(tmp_path, monkeypatch, mocker):
    git = _planted_and_installed_program(tmp_path, monkeypatch, "git")
    run = mocker.patch(
        f"{_MODULE}.subprocess.run",
        return_value=mocker.Mock(returncode=0, stdout="https://dev.azure.com/org/project/_git/repo\n"),
    )

    assert ArtifactCache.get_organization_project_by_git() == ("https://dev.azure.com/org", "project")
    assert Path(run.call_args.args[0][0]) == git

    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(RuntimeError, match="git isn't installed"):
        ArtifactCache.get_organization_project_by_git()
    run.assert_called_once()


def test_invalid_cache_is_replaced(artifact_cache, download):
    path = artifact_cache.get(**_PARAMETERS)
    (path / "payload.txt").write_text("stale", encoding="utf-8")
    assert artifact_cache.get(**_PARAMETERS) == path
    assert artifact_cache._check_artifacts(path)
    assert (path / "payload.txt").read_text(encoding="utf-8") == "package content"
    assert download.call_count == 2


@pytest.mark.parametrize("version", ["*", "1.*", "1.2.*", "1.2.3-preview.1"])
def test_version_selectors_have_safe_distinct_cache_keys(artifact_cache, download, version):
    path = artifact_cache.get(**dict(_PARAMETERS, version=version))
    assert "*" not in path.name
    assert artifact_cache._check_artifacts(path)
    assert artifact_cache.get(**dict(_PARAMETERS, version=version)) == path
    command = download.call_args.args[0]
    assert command[command.index("--version") + 1] == version
    if "*" in version:
        literal_path = artifact_cache.get(**dict(_PARAMETERS, version=version.replace("*", "%2A")))
        assert literal_path != path


@pytest.mark.parametrize(
    "version, cache_name", [("*", "%2A"), ("1.*", "1.%2A"), ("1.2.*", "1.2.%2A"), ("%2A", "%252A")]
)
def test_reserved_filename_check_uses_encoded_cache_component(mocker, version, cache_name):
    reserved_check = mocker.patch(f"{_MODULE}._is_reserved_windows_name", wraps=_is_reserved_windows_name)

    assert ArtifactCache._cache_path_component(version, "version") == cache_name
    reserved_check.assert_called_once_with(cache_name)


def test_cache_preserves_project_spaces_and_unicode(artifact_cache, download):
    parameters = dict(_PARAMETERS, project="Research \u03b1")
    path = artifact_cache.get(**parameters)
    assert path == _cache_path(artifact_cache, parameters).resolve()
    assert artifact_cache._check_artifacts(path)


def test_cache_does_not_hide_storage_errors(artifact_cache, download, mocker):
    mocker.patch(f"{_MODULE}.os.rename", side_effect=PermissionError("test write denied"))
    with pytest.raises(PermissionError, match="test write denied"):
        artifact_cache.set(**_PARAMETERS)
    assert not list(artifact_cache.cache_directory.glob("tmp*"))


def test_download_reports_missing_azure_cli(artifact_cache, download, mocker):
    mocker.patch(f"{_MODULE}.find_executable_on_path", return_value=None)
    with pytest.raises(RuntimeError, match="Azure CLI is required"):
        artifact_cache.set(**_PARAMETERS)
    download.assert_not_called()
    assert not list(artifact_cache.cache_directory.iterdir())


def test_new_cache_instance_can_read_cached_artifact_without_cli(artifact_cache, download, monkeypatch, mocker):
    path = artifact_cache.set(**_PARAMETERS)
    monkeypatch.setattr(ArtifactCache, "_instance", None)
    check = mocker.patch.object(ArtifactCache, "check_artifact_extension")
    find_executable = mocker.patch(f"{_MODULE}.find_executable_on_path", return_value=None)
    download.reset_mock()

    assert ArtifactCache().get(**_PARAMETERS) == path
    check.assert_not_called()
    find_executable.assert_not_called()
    download.assert_not_called()


def test_constructor_rejects_cache_root_other_users_can_access(tmp_path, monkeypatch, mocker):
    cache_root = tmp_path / "azure-ai-ml"
    monkeypatch.setattr(ArtifactCache, "_instance", None)
    monkeypatch.setattr(ArtifactCache, "DEFAULT_DISK_CACHE_DIRECTORY", cache_root / "components" / "artifacts")
    mocker.patch.object(ArtifactCache, "check_artifact_extension")
    mocker.patch(f"{_MODULE}.get_base_directory_for_cache", return_value=cache_root)
    mocker.patch(f"{_MODULE}.ensure_private_directory", return_value=False)

    with pytest.raises(RuntimeError, match="only the current user can access") as error:
        ArtifactCache()
    assert cache_root.as_posix() in str(error.value)
    assert ("LOCALAPPDATA" if os.name == "nt" else "TMPDIR") in str(error.value)
    assert not (cache_root / "components").exists()


def test_constructor_checks_cache_root_the_default_directory_was_built_from(tmp_path, monkeypatch, mocker):
    default_root = tmp_path / "default"
    monkeypatch.setattr(ArtifactCache, "_instance", None)
    monkeypatch.setattr(ArtifactCache, "_DEFAULT_CACHE_ROOT", default_root)
    monkeypatch.setattr(ArtifactCache, "DEFAULT_DISK_CACHE_DIRECTORY", default_root / "components" / "artifacts")
    mocker.patch.object(ArtifactCache, "check_artifact_extension")
    # The base directory changed after import, for example because the temporary directory changed.
    mocker.patch(f"{_MODULE}.get_base_directory_for_cache", return_value=tmp_path / "current")
    ensure_private_directory = mocker.patch(f"{_MODULE}.ensure_private_directory", return_value=False)

    with pytest.raises(RuntimeError, match="only the current user can access"):
        ArtifactCache()
    ensure_private_directory.assert_called_once_with(default_root)
    assert not (default_root / "components").exists()


def test_constructor_rejects_cache_directory_redirected_outside_cache_root(tmp_path, monkeypatch, mocker):
    cache_root = tmp_path / "azure-ai-ml"
    shared_directory = tmp_path / "shared"
    cache_root.mkdir()
    shared_directory.mkdir()
    _directory_link(cache_root / "components", shared_directory)
    monkeypatch.setattr(ArtifactCache, "_instance", None)
    monkeypatch.setattr(ArtifactCache, "DEFAULT_DISK_CACHE_DIRECTORY", cache_root / "components" / "artifacts")
    mocker.patch.object(ArtifactCache, "check_artifact_extension")
    mocker.patch(f"{_MODULE}.get_base_directory_for_cache", return_value=cache_root)
    mocker.patch(f"{_MODULE}.ensure_private_directory", return_value=True)

    with pytest.raises(RuntimeError, match="only the current user can access"):
        ArtifactCache()
    assert not list(shared_directory.iterdir())


def test_extension_check_retries_failure_and_remembers_success(artifact_cache, tmp_path, mocker):
    mocker.stop(artifact_cache.check_artifact_extension)
    launcher = str(tmp_path / "az.exe")
    alternate_launcher = str(tmp_path / "alternate" / "az.exe")
    run = mocker.patch(
        f"{_MODULE}.subprocess.run",
        side_effect=[mocker.Mock(returncode=1), mocker.Mock(returncode=0), mocker.Mock(returncode=0)],
    )

    with pytest.raises(RuntimeError, match="Auto-installation failed"):
        artifact_cache.check_artifact_extension(launcher)

    artifact_cache.check_artifact_extension(launcher)
    artifact_cache.check_artifact_extension(launcher)
    assert run.call_count == 2
    artifact_cache.check_artifact_extension(alternate_launcher)
    assert run.call_count == 3
    run.assert_called_with(
        [alternate_launcher, "artifacts", "--help", "--yes"],
        capture_output=True,
        encoding=None,
        errors=None,
        check=False,
        env=None,
    )


def test_direct_set_preserves_an_existing_valid_cache(artifact_cache, download):
    path = artifact_cache.set(**_PARAMETERS)
    assert artifact_cache.set(**_PARAMETERS) == path
    assert artifact_cache._check_artifacts(path)
    assert not list(artifact_cache.cache_directory.glob("tmp*"))


@pytest.mark.parametrize("method", ["get", "set"])
def test_concurrent_cache_writer_waits_for_checksum(artifact_cache, download, mocker, method):
    contender_cache = object.__new__(ArtifactCache)
    contender_cache.__init__(cache_directory=artifact_cache.cache_directory)
    checksum_pending = Event()
    collision_checked = Event()
    publish_checksum = Event()
    replace = os.replace
    check_artifacts = contender_cache._check_artifacts

    def paused_replace(source, destination):
        checksum_pending.set()
        assert publish_checksum.wait(timeout=5)
        replace(source, destination)

    def checked_collision(path):
        valid = check_artifacts(path)
        if not valid:
            collision_checked.set()
        return valid

    mocker.patch(f"{_MODULE}.os.replace", side_effect=paused_replace)
    mocker.patch.object(contender_cache, "_check_artifacts", side_effect=checked_collision)
    with ThreadPoolExecutor(max_workers=2) as executor:
        winner = executor.submit(artifact_cache.set, **_PARAMETERS)
        try:
            assert checksum_pending.wait(timeout=5)
            contender = executor.submit(getattr(contender_cache, method), **_PARAMETERS)
            assert collision_checked.wait(timeout=5)
        finally:
            publish_checksum.set()
        path = winner.result(timeout=5)
        assert contender.result(timeout=5) == path

    assert artifact_cache._check_artifacts(path)
    assert download.call_count == (1 if method == "get" else 2)
    assert not list(artifact_cache.cache_directory.glob("tmp*"))


def test_get_retries_incomplete_cache_before_replacing(artifact_cache, download, mocker):
    path = _cache_path(artifact_cache, _PARAMETERS)
    path.mkdir(parents=True)
    (path / "incomplete.txt").write_text("incomplete", encoding="utf-8")
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    assert artifact_cache.get(**_PARAMETERS) == path.resolve()

    assert sleep.call_count == artifact_cache._CACHE_PUBLISH_RETRIES
    assert all(call.args == (artifact_cache._CACHE_PUBLISH_RETRY_DELAY,) for call in sleep.call_args_list)
    assert artifact_cache._check_artifacts(path)
    assert not (path / "incomplete.txt").exists()
    assert download.call_count == 1
    assert not list(artifact_cache.cache_directory.glob("tmp*"))


def test_get_rechecks_publication_after_final_retry(artifact_cache, download, mocker):
    path = _cache_path(artifact_cache, _PARAMETERS)
    path.mkdir(parents=True)
    payload = path / "payload.txt"
    payload.write_text("package content", encoding="utf-8")
    sleeps = 0

    def publish_after_last_sleep(_delay):
        nonlocal sleeps
        sleeps += 1
        if sleeps == artifact_cache._CACHE_PUBLISH_RETRIES:
            artifact_cache._get_checksum_path(path).write_text(
                artifact_cache.hash_files_content([payload]), encoding="utf-8"
            )

    mocker.patch(f"{_MODULE}.time.sleep", side_effect=publish_after_last_sleep)

    assert artifact_cache.get(**_PARAMETERS) == path.resolve()
    assert sleeps == artifact_cache._CACHE_PUBLISH_RETRIES
    assert artifact_cache._check_artifacts(path)
    download.assert_not_called()


def test_get_waits_for_transient_checksum_sharing_violation(artifact_cache, download, mocker):
    path = artifact_cache.set(**_PARAMETERS)
    check = mocker.patch.object(
        artifact_cache,
        "_check_artifacts",
        side_effect=[False, PermissionError(errno.EACCES, "checksum being published"), True],
    )
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    assert artifact_cache.get(**_PARAMETERS) == path
    assert check.call_count == 3
    sleep.assert_called_once_with(artifact_cache._CACHE_PUBLISH_RETRY_DELAY)
    assert download.call_count == 1


def test_get_retries_initial_checksum_sharing_violation(artifact_cache, download, mocker):
    path = artifact_cache.set(**_PARAMETERS)
    check = mocker.patch.object(
        artifact_cache,
        "_check_artifacts",
        side_effect=[PermissionError(errno.EACCES, "checksum being published"), True],
    )
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    assert artifact_cache.get(**_PARAMETERS) == path

    assert check.call_count == 2
    sleep.assert_called_once_with(artifact_cache._CACHE_PUBLISH_RETRY_DELAY)
    assert (path / "payload.txt").read_text(encoding="utf-8") == "package content"
    assert download.call_count == 1


def test_get_does_not_hide_persistent_initial_checksum_permission_errors(artifact_cache, download, mocker):
    path = artifact_cache.set(**_PARAMETERS)
    read_error = PermissionError(errno.EACCES, "checksum read denied")
    check = mocker.patch.object(artifact_cache, "_check_artifacts", side_effect=read_error)
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    with pytest.raises(PermissionError, match="checksum read denied") as error:
        artifact_cache.get(**_PARAMETERS)

    assert error.value is read_error
    assert check.call_count == artifact_cache._CACHE_PUBLISH_RETRIES
    assert sleep.call_count == artifact_cache._CACHE_PUBLISH_RETRIES - 1
    assert all(call.args == (artifact_cache._CACHE_PUBLISH_RETRY_DELAY,) for call in sleep.call_args_list)
    assert (path / "payload.txt").read_text(encoding="utf-8") == "package content"
    assert download.call_count == 1


def test_cache_resolve_false_does_not_retry_checksum_permission_errors(artifact_cache, download, mocker):
    path = artifact_cache.set(**_PARAMETERS)
    check = mocker.patch.object(
        artifact_cache, "_check_artifacts", side_effect=PermissionError(errno.EACCES, "checksum read denied")
    )
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    with pytest.raises(PermissionError, match="checksum read denied"):
        artifact_cache.get(**_PARAMETERS, resolve=False)

    check.assert_called_once_with(path)
    sleep.assert_not_called()
    assert (path / "payload.txt").read_text(encoding="utf-8") == "package content"
    assert download.call_count == 1


@pytest.mark.parametrize("resolve", [False, True])
def test_get_does_not_retry_unrelated_checksum_errors(artifact_cache, download, mocker, resolve):
    path = artifact_cache.set(**_PARAMETERS)
    check = mocker.patch.object(
        artifact_cache, "_check_artifacts", side_effect=OSError(errno.EIO, "checksum read failed")
    )
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    with pytest.raises(OSError, match="checksum read failed"):
        artifact_cache.get(**_PARAMETERS, resolve=resolve)

    check.assert_called_once_with(path)
    sleep.assert_not_called()
    assert (path / "payload.txt").read_text(encoding="utf-8") == "package content"
    assert download.call_count == 1


def test_get_does_not_hide_persistent_checksum_permission_errors(artifact_cache, download, mocker):
    path = artifact_cache.set(**_PARAMETERS)
    check = mocker.patch.object(
        artifact_cache,
        "_check_artifacts",
        side_effect=[False]
        + [PermissionError(errno.EACCES, "checksum read denied")] * artifact_cache._CACHE_PUBLISH_RETRIES,
    )
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    with pytest.raises(PermissionError, match="checksum read denied"):
        artifact_cache.get(**_PARAMETERS)

    assert check.call_count == artifact_cache._CACHE_PUBLISH_RETRIES + 1
    assert sleep.call_count == artifact_cache._CACHE_PUBLISH_RETRIES - 1
    assert (path / "payload.txt").read_text(encoding="utf-8") == "package content"
    assert download.call_count == 1


def test_get_revalidates_destination_while_waiting(artifact_cache, download, tmp_path, mocker):
    path = _cache_path(artifact_cache, _PARAMETERS)
    path.mkdir(parents=True)
    organization_path = artifact_cache.cache_directory / artifact_cache._format_organization_name(
        _PARAMETERS["organization"]
    )
    outside = tmp_path / "outside"
    outside.mkdir()
    canary = outside / "canary.txt"
    canary.write_text("unchanged", encoding="utf-8")

    def replace_parent(_delay):
        organization_path.rename(tmp_path / "original")
        _directory_link(organization_path, outside)

    mocker.patch(f"{_MODULE}.time.sleep", side_effect=replace_parent)

    with pytest.raises(ValueError, match="cache"):
        artifact_cache.get(**_PARAMETERS)

    assert list(outside.iterdir()) == [canary]
    assert canary.read_text(encoding="utf-8") == "unchanged"
    download.assert_not_called()


def test_incomplete_cache_publication_has_bounded_retries(artifact_cache, download, mocker):
    path = _cache_path(artifact_cache, _PARAMETERS)
    path.mkdir(parents=True)
    canary = path / "existing.txt"
    canary.write_text("unchanged", encoding="utf-8")
    sleep = mocker.patch(f"{_MODULE}.time.sleep")
    check = mocker.spy(artifact_cache, "_check_artifacts")

    with pytest.raises(OSError) as error:
        artifact_cache.set(**_PARAMETERS)

    assert error.value.errno in (errno.EEXIST, errno.ENOTEMPTY)
    assert check.call_count == artifact_cache._CACHE_PUBLISH_RETRIES
    assert sleep.call_count == artifact_cache._CACHE_PUBLISH_RETRIES
    assert all(call.args == (artifact_cache._CACHE_PUBLISH_RETRY_DELAY,) for call in sleep.call_args_list)
    assert canary.read_text(encoding="utf-8") == "unchanged"
    assert not list(artifact_cache.cache_directory.glob("tmp*"))


def test_cache_waits_for_transient_checksum_sharing_violation(artifact_cache, download, mocker):
    path = artifact_cache.set(**_PARAMETERS)
    check = mocker.patch.object(
        artifact_cache,
        "_check_artifacts",
        side_effect=[PermissionError(errno.EACCES, "checksum being published"), True],
    )
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    assert artifact_cache.set(**_PARAMETERS) == path
    assert check.call_count == 2
    sleep.assert_called_once_with(artifact_cache._CACHE_PUBLISH_RETRY_DELAY)


def test_cache_does_not_hide_persistent_checksum_permission_errors(artifact_cache, download, mocker):
    artifact_cache.set(**_PARAMETERS)
    check = mocker.patch.object(
        artifact_cache, "_check_artifacts", side_effect=PermissionError(errno.EACCES, "checksum read denied")
    )
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    with pytest.raises(PermissionError, match="checksum read denied"):
        artifact_cache.set(**_PARAMETERS)

    assert check.call_count == artifact_cache._CACHE_PUBLISH_RETRIES
    assert sleep.call_count == artifact_cache._CACHE_PUBLISH_RETRIES - 1


@pytest.mark.parametrize("error_code", [errno.EACCES, errno.EIO])
def test_valid_cache_does_not_hide_unrelated_storage_errors(artifact_cache, download, mocker, error_code):
    path = artifact_cache.set(**_PARAMETERS)
    mocker.patch(f"{_MODULE}.os.rename", side_effect=OSError(error_code, "test storage failure"))
    sleep = mocker.patch(f"{_MODULE}.time.sleep")

    with pytest.raises(OSError, match="test storage failure"):
        artifact_cache.set(**_PARAMETERS)

    sleep.assert_not_called()
    assert artifact_cache._check_artifacts(path)


def test_cache_uses_configured_root(artifact_cache, tmp_path, download):
    artifact_cache.__init__(cache_directory=tmp_path / "configured")
    path = artifact_cache.get(**_PARAMETERS)
    assert path == _cache_path(artifact_cache, _PARAMETERS).resolve()
    assert artifact_cache._check_artifacts(path)
    assert not list(artifact_cache.DEFAULT_DISK_CACHE_DIRECTORY.iterdir())


def test_cache_revalidates_destination_after_download(artifact_cache, download, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    write_package = download.side_effect

    def replace_parent(command, **kwargs):
        result = write_package(command, **kwargs)
        organization_path = artifact_cache.cache_directory / artifact_cache._format_organization_name(
            _PARAMETERS["organization"]
        )
        _directory_link(organization_path, outside)
        return result

    download.side_effect = replace_parent
    with pytest.raises(ValueError, match="cache"):
        artifact_cache.set(**_PARAMETERS)
    assert not list(outside.iterdir())


def test_additional_includes_uses_cache_validation(artifact_cache, tmp_path, mocker):
    run = mocker.patch(f"{_MODULE}.subprocess.run", side_effect=AssertionError("Unexpected process"))
    config = dict(_PARAMETERS, type="artifact", project=str(tmp_path / "outside"))
    with pytest.raises(ValueError, match="Artifact"):
        AdditionalIncludes._get_artifacts_by_config(config)
    run.assert_not_called()
