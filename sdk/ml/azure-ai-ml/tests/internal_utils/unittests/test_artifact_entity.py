import os
from pathlib import Path
from typing import Any, List, Optional
from unittest.mock import MagicMock, patch

import pytest

from azure.ai.ml import Input, load_component, load_data, load_job
from azure.ai.ml._artifacts._artifact_utilities import _check_and_upload_path, _get_snapshot_path_info
from azure.ai.ml._internal.entities.component import InternalComponent
from azure.ai.ml._utils._asset_utils import get_object_hash, get_upload_files_from_folder
from azure.ai.ml._utils._path_containment import (
    ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR,
    LocalPathContainmentError,
    spec_file_root,
    upload_spec_root,
)
from azure.ai.ml.entities._assets import Code, Data, Environment, Model
from azure.ai.ml.entities._assets.environment import BuildContext
from azure.ai.ml.entities._component._additional_includes import AdditionalIncludes
from azure.ai.ml.entities._component.code import ComponentIgnoreFile
from azure.ai.ml.entities._load_functions import load_code


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestArtifactEntity:
    def test_eq_neq(self) -> None:
        data = Data(name="name", version="16", path=".")
        same_data = Data(name="name", version="16", path=".")
        diff_data = Data(name=data.name, version=data.version, path=data.path, description="different dataset")

        assert data == same_data != diff_data


@pytest.fixture
def spec_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project dir containing a spec dir with a ``src`` folder, and a sibling ``outside`` folder."""
    monkeypatch.delenv(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR, raising=False)
    project = tmp_path / "project"
    (project / "src").mkdir(parents=True)
    (project / "src" / "main.py").write_text("print('hi')")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "external.txt").write_text("external")
    return project


def _write_code_spec(project: Path, path_value: str) -> Path:
    spec = project / "code.yml"
    spec.write_text(f"name: my-code\nversion: '1'\npath: {path_value}\n")
    return spec


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestArtifactPathContainment:
    def test_relative_escape_rejected(self, spec_project: Path) -> None:
        with pytest.raises(LocalPathContainmentError, match="outside of the spec root directory"):
            load_code(_write_code_spec(spec_project, "../outside"))

    def test_absolute_path_outside_rejected(self, spec_project: Path) -> None:
        outside = (spec_project.parent / "outside").resolve().as_posix()
        with pytest.raises(LocalPathContainmentError, match="'path'"):
            load_code(_write_code_spec(spec_project, outside))

    def test_params_override_escape_rejected(self, spec_project: Path) -> None:
        with pytest.raises(LocalPathContainmentError):
            load_code(_write_code_spec(spec_project, "./src"), params_override=[{"path": "../outside"}])

    def test_in_project_path_allowed(self, spec_project: Path) -> None:
        code = load_code(_write_code_spec(spec_project, "./src"))
        assert Path(code.path) == (spec_project / "src").resolve()

    def test_opt_in_allows_external_path(self, spec_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR, "true")
        code = load_code(_write_code_spec(spec_project, "../outside"))
        assert Path(code.path) == (spec_project.parent / "outside").resolve()

    @pytest.mark.parametrize(
        "remote_path",
        [
            "azureml://datastores/workspaceblobstore/paths/data/",
            "https://account.blob.core.windows.net/container/data/",
            "abfss://fs@account.dfs.core.windows.net/data/",
            "wasbs://container@account.blob.core.windows.net/data/",
        ],
    )
    def test_remote_uris_unaffected(self, spec_project: Path, remote_path: str) -> None:
        spec = spec_project / "data.yml"
        spec.write_text(f"name: my-data\nversion: '1'\ntype: uri_folder\npath: {remote_path}\n")
        assert load_data(spec).path == remote_path

    def test_sdk_constructed_entity_unaffected(self, spec_project: Path) -> None:
        code = Code(name="my-code", path="../outside", base_path=str(spec_project))
        assert Path(code.path) == (spec_project.parent / "outside").resolve()

    def test_job_code_escape_rejected(self, spec_project: Path) -> None:
        spec = spec_project / "job.yml"
        spec.write_text(
            "type: command\ncommand: python main.py\ncode: ../outside\n"
            "environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\ncompute: azureml:cpu-cluster\n"
        )
        # must not silently fall back to treating the value as an "azureml:" reference
        with pytest.raises(LocalPathContainmentError, match="'code'"):
            load_job(spec)

    def test_symlink_escape_rejected(self, spec_project: Path) -> None:
        link = spec_project / "link"
        try:
            os.symlink(spec_project.parent / "outside", link, target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("symlinks are not supported in this environment")
        with pytest.raises(LocalPathContainmentError):
            load_code(_write_code_spec(spec_project, "./link"))


_JOB_HEADER = (
    "type: command\ncommand: python main.py\ncode: ./src\n"
    "environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\ncompute: azureml:cpu-cluster\n"
)


def _symlink_or_skip(target: Path, link: Path) -> None:
    try:
        os.symlink(target, link, target_is_directory=target.is_dir())
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not supported in this environment")


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestPathContainmentPolicy:
    def test_git_root_allows_sibling_dir(self, spec_project: Path) -> None:
        (spec_project.parent / ".git").mkdir()
        code = load_code(_write_code_spec(spec_project, "../outside"))
        assert Path(code.path) == (spec_project.parent / "outside").resolve()

    def test_git_file_marks_root(self, spec_project: Path) -> None:
        # git worktrees/submodules use a ".git" file instead of a directory
        (spec_project.parent / ".git").write_text("gitdir: elsewhere")
        load_code(_write_code_spec(spec_project, "../outside"))

    def test_escape_from_git_root_rejected(self, spec_project: Path) -> None:
        repo = spec_project.parent / "outside"
        (repo / ".git").mkdir()
        spec_dir = repo / "specs"
        spec_dir.mkdir()
        with pytest.raises(LocalPathContainmentError, match="git repository"):
            load_code(_write_code_spec(spec_dir, "../../project/src"))

    def test_nested_component_file_outside_root_rejected(self, spec_project: Path) -> None:
        outside = spec_project.parent / "outside"
        (outside / "component.yml").write_text(
            "type: command\nname: c\ncommand: echo hi\n"
            "environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\n"
        )
        spec = spec_project / "pipeline.yml"
        spec.write_text("type: pipeline\njobs:\n  a:\n    type: command\n    component: ../outside/component.yml\n")
        with pytest.raises(LocalPathContainmentError):
            load_job(spec)

    def test_nested_component_code_checked_against_top_level_root(self, spec_project: Path) -> None:
        components = spec_project / "components"
        components.mkdir()
        (components / "component.yml").write_text(
            "type: command\nname: c\ncommand: echo hi\ncode: ../../outside\n"
            "environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\n"
        )
        spec = spec_project / "pipeline.yml"
        spec.write_text("type: pipeline\njobs:\n  a:\n    type: command\n    component: ./components/component.yml\n")
        with pytest.raises(LocalPathContainmentError, match="'code'"):
            load_job(spec)

        # the component's own code dir is resolved against the component file, and allowed within the root
        (components / "component.yml").write_text(
            "type: command\nname: c\ncommand: echo hi\ncode: ../src\n"
            "environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\n"
        )
        load_job(spec)

    @pytest.mark.parametrize(
        "path_value",
        ["azureml:/../../outside", "foo:/../../outside", "file:../outside"],
    )
    def test_scheme_like_local_paths_rejected(self, spec_project: Path, path_value: str) -> None:
        spec = spec_project / "data.yml"
        spec.write_text(f"name: my-data\nversion: '1'\ntype: uri_folder\npath: {path_value}\n")
        with pytest.raises(LocalPathContainmentError):
            load_data(spec)

    def test_mlflow_run_uri_unaffected(self, spec_project: Path) -> None:
        spec = spec_project / "data.yml"
        spec.write_text("name: my-data\nversion: '1'\ntype: uri_folder\npath: runs:/run-id/model\n")
        load_data(spec)

    @pytest.mark.parametrize("input_path", ["../outside", "{outside}", "file:../outside"])
    def test_job_input_escape_rejected(self, spec_project: Path, input_path: str) -> None:
        input_path = input_path.format(outside=(spec_project.parent / "outside").resolve().as_posix())
        spec = spec_project / "job.yml"
        spec.write_text(_JOB_HEADER + f"inputs:\n  x:\n    type: uri_folder\n    path: {input_path}\n")
        with pytest.raises(LocalPathContainmentError, match="inputs"):
            load_job(spec)

    def test_job_input_override_escape_rejected(self, spec_project: Path) -> None:
        spec = spec_project / "job.yml"
        spec.write_text(_JOB_HEADER + "inputs:\n  x:\n    type: uri_folder\n    path: ./src\n")
        load_job(spec)
        with pytest.raises(LocalPathContainmentError):
            load_job(spec, params_override=[{"inputs.x.path": "../outside"}])

    def test_job_input_remote_and_primitive_values_allowed(self, spec_project: Path) -> None:
        spec = spec_project / "job.yml"
        spec.write_text(
            _JOB_HEADER + "inputs:\n"
            "  a:\n    type: uri_folder\n    path: azureml:my-data:1\n"
            "  b:\n    type: uri_folder\n    path: azureml://datastores/blob/paths/data/\n"
            "  c:\n    type: uri_file\n    path: https://example.com/data.csv\n"
            "  d: 1\n"
            "  e: ../not-a-path\n"
        )
        load_job(spec)

    def test_pipeline_node_input_escape_rejected(self, spec_project: Path) -> None:
        spec = spec_project / "pipeline.yml"
        spec.write_text(
            "type: pipeline\ninputs:\n  p: 1\njobs:\n  a:\n    type: command\n    command: echo ${{inputs.x}}\n"
            "    environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\n"
            "    inputs:\n      x:\n        type: uri_folder\n        path: ../outside\n"
            "      y: ${{parent.inputs.p}}\n"
        )
        with pytest.raises(LocalPathContainmentError):
            load_job(spec)

    def test_missing_zip_include_stem_symlink_rejected(self, spec_project: Path) -> None:
        _symlink_or_skip(spec_project.parent / "outside", spec_project / "shared")
        spec = spec_project / "component.yml"
        spec.write_text(
            "type: command\nname: c\ncommand: echo hi\ncode: ./src\nadditional_includes:\n  - ./shared.zip\n"
            "environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\n"
        )
        with pytest.raises(LocalPathContainmentError, match="additional_includes"):
            load_component(spec)

    @pytest.mark.usefixtures("enable_internal_components")
    def test_internal_component_sidecar_escape_rejected(self, spec_project: Path) -> None:
        spec = spec_project / "component.yml"
        spec.write_text(
            "$schema: https://componentsdk.azureedge.net/jsonschema/CommandComponent.json\n"
            "name: c\nversion: 0.0.1\ntype: CommandComponent\ninputs: {}\noutputs: {}\ncommand: echo hi\n"
        )
        (spec_project / "component.additional_includes").write_text("../outside\n")
        with pytest.raises(LocalPathContainmentError, match="additional_includes"):
            load_component(spec)

        (spec_project / "component.additional_includes").write_text("./src\n")
        load_component(spec)


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestAdditionalIncludesCopyBoundary:
    def test_copy_skips_fully_ignored_directory(self, spec_project: Path) -> None:
        src = (spec_project / "src").resolve()
        _symlink_or_skip(spec_project.parent / "outside", src / "extras")
        (src / ".amlignore").write_text("extras/\n")
        dst = spec_project / "dst"

        AdditionalIncludes._copy(src, dst, ignore_file=ComponentIgnoreFile(src), boundary=src)

        assert sorted(path.name for path in dst.iterdir()) == [".amlignore", "main.py"]

    def test_copy_rejects_symlink_out_of_boundary(self, spec_project: Path) -> None:

        _symlink_or_skip(spec_project.parent / "outside" / "external.txt", spec_project / "src" / "linked.txt")
        dst = spec_project.parent / "dst"
        with pytest.raises(LocalPathContainmentError):
            AdditionalIncludes._copy(
                spec_project / "src",
                dst,
                ignore_file=ComponentIgnoreFile(spec_project / "src"),
                boundary=(spec_project / "src").resolve(),
            )
        assert not (dst / "linked.txt").exists()

    def test_copy_allows_symlink_inside_boundary(self, spec_project: Path) -> None:

        _symlink_or_skip(spec_project / "src" / "main.py", spec_project / "src" / "alias.py")
        dst = spec_project.parent / "dst"
        AdditionalIncludes._copy(
            spec_project / "src",
            dst,
            ignore_file=ComponentIgnoreFile(spec_project / "src"),
            boundary=(spec_project / "src").resolve(),
        )
        assert (dst / "alias.py").read_text() == "print('hi')"

    def test_build_code_rejects_include_with_escaping_symlink(self, spec_project: Path) -> None:
        shared = spec_project / "shared"
        shared.mkdir()
        spec = spec_project / "component.yml"
        spec.write_text(
            "type: command\nname: c\ncommand: echo hi\ncode: ./src\nadditional_includes:\n  - ./shared\n"
            "environment: azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1\n"
        )
        component = load_component(spec)
        _symlink_or_skip(spec_project.parent / "outside" / "external.txt", shared / "linked.txt")
        with pytest.raises(LocalPathContainmentError):
            with component._build_code():
                pass


@pytest.fixture
def sibling_link_project(spec_project: Path) -> Path:
    """``src/util.py`` links to ``shared/util.py``, a sibling of ``src`` inside the spec root."""
    shared = spec_project / "shared"
    shared.mkdir()
    (shared / "util.py").write_text("x = 1")
    _symlink_or_skip(shared / "util.py", spec_project / "src" / "util.py")
    return spec_project


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestCodeHashSymlinkRoot:
    def test_load_code_accepts_in_repo_sibling_symlink(self, sibling_link_project: Path) -> None:
        code = load_code(_write_code_spec(sibling_link_project, "./src"))
        assert code._hash_sha256

    def test_anonymous_asset_hash_accepts_in_repo_link(self, sibling_link_project: Path) -> None:
        src = sibling_link_project / "src"
        with spec_file_root(sibling_link_project):
            assert Model(path=src).name
            assert Environment(build=BuildContext(path=src))._upload_hash

    def test_internal_snapshot_checks_path_before_hashing(self, spec_project: Path) -> None:
        src = (spec_project / "src").resolve()
        with (
            patch(
                "azure.ai.ml._internal.entities.component.validate_symlink_in_upload_root",
                side_effect=LocalPathContainmentError("invalid path", "invalid path"),
            ) as validate,
            patch("azure.ai.ml._internal.entities._merkle_tree._get_hash") as hash_file,
        ):
            with pytest.raises(LocalPathContainmentError):
                InternalComponent._get_snapshot_id(src, ComponentIgnoreFile(src))
            validate.assert_called_once_with(str(src / "main.py"), src)
            hash_file.assert_not_called()

    @pytest.mark.parametrize(
        "rules",
        ["/extras/\n!/main.py\n", "/extras/\n!other/**/*.py\n", "!/extras/external.txt\n/extras/\n"],
        ids=["anchored-sibling", "disjoint-subtree", "later-exclusion"],
    )
    def test_hashes_skip_ignored_directory_with_negation(self, spec_project: Path, rules: str) -> None:
        src = spec_project / "src"
        (src / ".amlignore").write_text(rules)
        expected_snapshot = InternalComponent._get_snapshot_id(src, ComponentIgnoreFile(src))
        linked_directory = src / "extras"
        linked_directory.mkdir()
        expected_hash = get_object_hash(src, ComponentIgnoreFile(src))
        linked_directory.rmdir()
        _symlink_or_skip(spec_project.parent / "outside", linked_directory)

        assert InternalComponent._get_snapshot_id(src, ComponentIgnoreFile(src)) == expected_snapshot
        assert get_object_hash(src, ComponentIgnoreFile(src)) == expected_hash

    def test_load_code_rejects_out_of_repo_symlink(self, spec_project: Path) -> None:
        _symlink_or_skip(spec_project.parent / "outside" / "external.txt", spec_project / "src" / "linked.txt")
        with pytest.raises(LocalPathContainmentError):
            load_code(_write_code_spec(spec_project, "./src"))

    def test_python_built_code_rejects_sibling_symlink(self, sibling_link_project: Path) -> None:
        with pytest.raises(LocalPathContainmentError):
            Code(name="my-code", path=str(sibling_link_project / "src"))

    def test_python_built_code_keeps_outer_upload_spec_root(self, sibling_link_project: Path) -> None:
        with upload_spec_root(sibling_link_project):
            code = Code(name="my-code", path=str(sibling_link_project / "src"))
        assert code._hash_sha256


_ENV = "azureml:AzureML-sklearn-1.0-ubuntu20.04-py38-cpu:1"


@pytest.fixture
def git_project(spec_project: Path) -> Path:
    """``spec_project`` as a git repository with a nested ``a/b`` spec dir, an ``a/shared`` folder and an
    ``a/b/lnk`` symlink to the outside folder."""
    (spec_project / ".git").mkdir()
    (spec_project / "a" / "b").mkdir(parents=True)
    (spec_project / "a" / "shared").mkdir()
    (spec_project / "a" / "shared" / "data.txt").write_text("data")
    _symlink_or_skip(spec_project.parent / "outside", spec_project / "a" / "b" / "lnk")
    return spec_project


def _pipeline_with_top_level_input(path_value: str) -> str:
    return (
        f"type: pipeline\ninputs:\n  x:\n    type: uri_folder\n    path: {path_value}\n"
        f"jobs:\n  a:\n    type: command\n    command: echo ${{{{inputs.i}}}}\n    environment: {_ENV}\n"
        "    inputs:\n      i: ${{parent.inputs.x}}\n"
    )


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestJobInputBasePath:
    def test_pipeline_top_level_input_resolved_against_spec_dir(self, git_project: Path) -> None:
        spec = git_project / "a" / "b" / "pipeline.yml"
        spec.write_text(_pipeline_with_top_level_input("../shared"))
        job = load_job(spec)
        assert job._spec_root == git_project.resolve()
        assert job.component._spec_root == git_project.resolve()

        spec.write_text(_pipeline_with_top_level_input("./lnk"))
        with pytest.raises(LocalPathContainmentError, match="inputs"):
            load_job(spec)

    @pytest.mark.parametrize("path_value,allowed", [("../shared", True), ("./lnk", False)])
    def test_nested_pipeline_component_node_input(self, git_project: Path, path_value: str, allowed: bool) -> None:
        (git_project / "a" / "b" / "pc.yml").write_text(
            f"type: pipeline\nname: pc\njobs:\n  n:\n    type: command\n    command: echo ${{{{inputs.i}}}}\n"
            f"    environment: {_ENV}\n    inputs:\n      i:\n        type: uri_folder\n        path: {path_value}\n"
        )
        spec = git_project / "pipeline.yml"
        spec.write_text("type: pipeline\njobs:\n  p:\n    type: pipeline\n    component: ./a/b/pc.yml\n")
        if allowed:
            component = load_job(spec).jobs["p"].component
            assert component._spec_root == git_project.resolve()
        else:
            with pytest.raises(LocalPathContainmentError, match="inputs"):
                load_job(spec)

    def test_python_constructed_job_has_no_spec_root(self, spec_project: Path) -> None:
        from azure.ai.ml import command

        job = command(command="echo hi", environment=_ENV, inputs={"x": Input(type="uri_folder", path="../outside")})
        assert getattr(job, "_spec_root", None) is None

    @pytest.mark.parametrize("path_value", ["./lnk", "{outside}"])
    def test_submit_rejects_input_outside_captured_root(self, git_project: Path, path_value: str) -> None:
        from azure.ai.ml.operations._job_operations import JobOperations

        path_value = path_value.format(outside=(git_project.parent / "outside").resolve().as_posix())
        entry = Input(type="uri_folder", path=path_value)
        with patch("azure.ai.ml.operations._job_operations._upload_and_generate_remote_uri") as upload:
            with pytest.raises(LocalPathContainmentError, match="inputs"):
                JobOperations._resolve_job_input(
                    MagicMock(), entry, str(git_project / "a" / "b"), spec_root=git_project.resolve()
                )
            upload.assert_not_called()

    def test_submit_uploads_input_inside_captured_root(
        self, git_project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from azure.ai.ml.operations._job_operations import JobOperations

        with patch(
            "azure.ai.ml.operations._job_operations._upload_and_generate_remote_uri", return_value="azureml://x"
        ) as upload:
            JobOperations._resolve_job_input(
                MagicMock(),
                Input(type="uri_folder", path="../shared"),
                str(git_project / "a" / "b"),
                spec_root=git_project.resolve(),
            )
            # entities not loaded from a spec file, or the opt-in, skip the check
            JobOperations._resolve_job_input(
                MagicMock(), Input(type="uri_folder", path="./lnk"), str(git_project / "a" / "b")
            )
            monkeypatch.setenv(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR, "true")
            JobOperations._resolve_job_input(
                MagicMock(),
                Input(type="uri_folder", path="./lnk"),
                str(git_project / "a" / "b"),
                spec_root=git_project.resolve(),
            )
        assert upload.call_count == 3


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestYamlFileReferenceContainment:
    @pytest.mark.parametrize("env_ref", ["file:../outside/env.yml", "file:{outside}/env.yml"])
    def test_file_prefixed_yaml_outside_root_rejected(self, spec_project: Path, env_ref: str) -> None:
        outside = spec_project.parent / "outside"
        (outside / "env.yml").write_text("image: mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu20.04\n")
        env_ref = env_ref.format(outside=outside.resolve().as_posix())
        spec = spec_project / "job.yml"
        spec.write_text(f"type: command\ncommand: echo hi\nenvironment: {env_ref}\n")
        with pytest.raises(LocalPathContainmentError, match="'file'"):
            load_job(spec)

    def test_file_prefixed_yaml_inside_root_allowed(self, spec_project: Path) -> None:
        (spec_project / "env.yml").write_text("image: mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu20.04\n")
        spec = spec_project / "job.yml"
        spec.write_text("type: command\ncommand: echo hi\nenvironment: file:./env.yml\n")
        assert load_job(spec).environment.image == "mcr.microsoft.com/azureml/openmpi4.1.0-ubuntu20.04"


def _write_internal_component(project: Path, environment: str) -> Path:
    spec = project / "component.yml"
    spec.write_text(
        "$schema: https://componentsdk.azureedge.net/jsonschema/CommandComponent.json\n"
        "name: c\nversion: 0.0.1\ntype: CommandComponent\ninputs: {}\noutputs: {}\ncommand: echo hi\n"
        f"environment:\n{environment}"
    )
    return spec


@pytest.mark.unittest
@pytest.mark.core_sdk_test
@pytest.mark.usefixtures("enable_internal_components")
class TestInternalEnvironmentContainment:
    @pytest.mark.parametrize(
        "environment",
        [
            "  conda:\n    pip_requirements_file: ../outside/external.txt\n",
            "  conda:\n    conda_dependencies_file: {outside}/external.txt\n",
            "  docker:\n    build:\n      dockerfile: file:../outside/external.txt\n",
        ],
    )
    def test_dependency_file_outside_root_rejected(self, spec_project: Path, environment: str) -> None:
        environment = environment.format(outside=(spec_project.parent / "outside").resolve().as_posix())
        with pytest.raises(LocalPathContainmentError, match="environment"):
            load_component(_write_internal_component(spec_project, environment))

    def test_dependency_file_in_repo_allowed(self, spec_project: Path) -> None:
        (spec_project.parent / ".git").mkdir()
        (spec_project.parent / "outside" / "requirements.txt").write_text("numpy\n")
        component = load_component(
            _write_internal_component(
                spec_project, "  conda:\n    pip_requirements_file: ../outside/requirements.txt\n"
            )
        )
        with component._build_code():
            pass
        assert component.environment.conda["conda_dependencies"]["dependencies"][1] == {"pip": ["numpy"]}

    def test_inline_dockerfile_unaffected(self, spec_project: Path) -> None:
        load_component(
            _write_internal_component(spec_project, "  docker:\n    build:\n      dockerfile: FROM ubuntu\n")
        )

    def test_resolve_confined_to_allowed_root(self, spec_project: Path) -> None:
        from azure.ai.ml._internal.entities.environment import InternalEnvironment

        environment = InternalEnvironment(conda={"pip_requirements_file": "../outside/external.txt"})
        with pytest.raises(LocalPathContainmentError):
            environment.resolve(spec_project, allowed_roots=[("spec root directory", spec_project)])
        # a None root doesn't allow everything
        with pytest.raises(LocalPathContainmentError):
            environment.resolve(spec_project, allowed_roots=[("spec root directory", spec_project), ("other", None)])
        # python-constructed environments keep the previous behavior
        InternalEnvironment(conda={"pip_requirements_file": "../outside/external.txt"}).resolve(spec_project)

    def test_dependency_file_in_spec_root_allowed_with_additional_includes(self, spec_project: Path) -> None:
        (spec_project / "shared").mkdir()
        (spec_project / "reqs").mkdir()
        requirements = (spec_project / "reqs" / "requirements.txt").resolve()
        requirements.write_text("numpy\n")
        spec = _write_internal_component(
            spec_project, f"  conda:\n    pip_requirements_file: {requirements.as_posix()}\n"
        )
        (spec_project / "component.additional_includes").write_text("./shared\n")
        component = load_component(spec)
        with component._build_code():
            pass
        assert component.environment.conda["conda_dependencies"]["dependencies"][1] == {"pip": ["numpy"]}

    def test_dependency_file_outside_enforced_roots_rejected_on_build(self, spec_project: Path) -> None:
        (spec_project / "shared").mkdir()
        spec = _write_internal_component(spec_project, "  conda:\n    pip_requirements_file: requirements.txt\n")
        (spec_project / "requirements.txt").write_text("numpy\n")
        (spec_project / "component.additional_includes").write_text("./shared\n")
        component = load_component(spec)
        outside = (spec_project.parent / "outside" / "external.txt").resolve()
        component.environment.conda = {"pip_requirements_file": outside.as_posix()}
        with pytest.raises(LocalPathContainmentError) as e:
            with component._build_code():
                pass
        message = e.value.message
        assert f"the spec root directory '{spec_project.resolve().as_posix()}'" in message
        assert "the merged code directory '" in message
        assert "outside of the spec root directory" not in message


def _write_flow_run(project: Path, additional_include: str) -> Path:
    flow_dir = project / "flow"
    flow_dir.mkdir(exist_ok=True)
    (flow_dir / "flow.dag.yaml").write_text(
        f"inputs: {{}}\noutputs: {{}}\nnodes: []\nadditional_includes:\n  - {additional_include}\n"
    )
    spec = project / "run.yaml"
    spec.write_text("$schema: https://azuremlschemas.azureedge.net/promptflow/latest/Run.schema.json\nflow: ./flow\n")
    return spec


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestFlowAndCopyAdditionalIncludesContainment:
    def test_flow_run_additional_include_escape_rejected(self, spec_project: Path) -> None:
        with pytest.raises(LocalPathContainmentError, match="additional_includes"):
            load_component(_write_flow_run(spec_project, "../../outside"))

    def test_flow_run_additional_include_in_root_allowed(self, spec_project: Path) -> None:
        component = load_component(_write_flow_run(spec_project, "../src"))
        assert component.additional_includes == ["../src"]

    def test_flow_run_additional_include_escape_opt_in(
        self, spec_project: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR, "true")
        load_component(_write_flow_run(spec_project, "../../outside"))

    def test_merge_checks_include_against_captured_spec_root(self, spec_project: Path) -> None:
        spec = spec_project / "component.yml"
        spec.write_text(
            "type: command\nname: c\ncommand: echo hi\ncode: ./src\nadditional_includes:\n  - ./src\n"
            f"environment: {_ENV}\n"
        )
        component = load_component(spec)
        # includes changed after loading are checked against the spec root captured on load
        component.additional_includes = ["../outside"]
        with pytest.raises(LocalPathContainmentError, match="additional_includes"):
            with component._build_code():
                pass

    def test_merge_without_spec_root_unchecked(self, spec_project: Path) -> None:
        includes = AdditionalIncludes(origin_code_value=None, base_path=spec_project, configs=["../outside"])
        with includes.merge_local_code_and_additional_includes() as merged:
            assert (merged / "outside" / "external.txt").is_file()


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestUploadIgnoreFile:
    def test_spec_dir_amlignore_not_applied_to_subfolder(self, spec_project: Path) -> None:
        (spec_project / ".amlignore").write_text("src/main.py\n")
        code = load_code(_write_code_spec(spec_project, "./src"))
        assert not code._ignore_file.is_file_excluded(spec_project / "src" / "main.py")


@pytest.fixture
def symlink_repo(spec_project: Path) -> Path:
    """``spec_project`` as a git repository whose ``src`` folder contains an in-repo ``shared -> ../shared`` symlink
    and whose ``ext`` folder contains a ``linked -> ../../outside`` symlink to a folder outside of the repository."""
    (spec_project / ".git").mkdir()
    (spec_project / "shared").mkdir()
    (spec_project / "shared" / "util.py").write_text("x = 1")
    _symlink_or_skip(spec_project / "shared", spec_project / "src" / "shared")
    (spec_project / "ext").mkdir()
    (spec_project / "ext" / "main.py").write_text("print('hi')")
    _symlink_or_skip(spec_project.parent / "outside", spec_project / "ext" / "linked")
    (spec_project / "other").mkdir()
    (spec_project / "other" / "o.py").write_text("o = 1")
    return spec_project


def _write_component(project: Path, code: str, additional_includes: Optional[List[str]] = None) -> Path:
    spec = project / "component.yml"
    content = f"type: command\nname: c\ncommand: echo hi\ncode: {code}\nenvironment: {_ENV}\n"
    if additional_includes:
        content += "additional_includes:\n" + "".join(f"  - {include}\n" for include in additional_includes)
    spec.write_text(content)
    return spec


def _write_job(project: Path, code: str) -> Path:
    spec = project / "job.yml"
    spec.write_text(
        f"type: command\ncommand: python main.py\ncode: {code}\nenvironment: {_ENV}\ncompute: azureml:cpu-cluster\n"
    )
    return spec


def _write_sweep_job(project: Path, code: str) -> Path:
    spec = project / "sweep.yml"
    spec.write_text(
        "type: sweep\nsampling_algorithm: random\nsearch_space:\n  lr:\n    type: uniform\n    min_value: 0.001\n"
        "    max_value: 0.1\nobjective:\n  primary_metric: accuracy\n  goal: maximize\n"
        f"trial:\n  command: python main.py --lr ${{{{search_space.lr}}}}\n  code: {code}\n  environment: {_ENV}\n"
        "compute: azureml:cpu-cluster\nlimits:\n  max_total_trials: 2\n"
    )
    return spec


class _UploadReached(Exception):
    pass


def _walk_then_stop(local_path: str, *_: Any, **kwargs: Any) -> None:
    # stands in for the actual upload, which walks the folder to upload
    get_upload_files_from_folder(local_path, ignore_file=kwargs["ignore_file"])
    raise _UploadReached()


def _resolve_job_code(job: Any) -> Any:
    from azure.ai.ml.operations._job_operations import JobOperations

    operations = MagicMock()
    operations._build_code_for_job = JobOperations._build_code_for_job
    resolved = JobOperations._resolve_arm_id_for_command_job.__get__(operations)
    if job.type == "sweep":
        resolved = JobOperations._resolve_arm_id_for_sweep_job.__get__(operations)
    resolved_assets = []
    resolved(job, lambda value, **_: resolved_assets.append(value) or value)
    code = resolved_assets[0]
    assert isinstance(code, Code)
    # the code asset is hashed again before it is uploaded
    _get_snapshot_path_info(code)
    return code


@pytest.mark.unittest
@pytest.mark.core_sdk_test
class TestSymlinkSpecRoot:
    @pytest.mark.parametrize("additional_includes", [None, ["./other"]])
    def test_component_code_in_repo_symlink_allowed(self, symlink_repo: Path, additional_includes: Any) -> None:
        component = load_component(_write_component(symlink_repo, "./src", additional_includes))
        with component._build_code() as code:
            assert code._spec_root == symlink_repo.resolve()
            _get_snapshot_path_info(code)
            assert (Path(code.path) / "shared" / "util.py").is_file()

    @pytest.mark.parametrize("additional_includes", [None, ["./other"]])
    def test_component_code_out_of_repo_symlink_rejected(self, symlink_repo: Path, additional_includes: Any) -> None:
        component = load_component(_write_component(symlink_repo, "./ext", additional_includes))
        with pytest.raises(LocalPathContainmentError, match="symbolic link"):
            with component._build_code():
                pass

    def test_component_additional_include_out_of_repo_symlink_rejected(self, symlink_repo: Path) -> None:
        component = load_component(_write_component(symlink_repo, "./src", ["./ext"]))
        with pytest.raises(LocalPathContainmentError, match="symbolic link"):
            with component._build_code():
                pass

    @pytest.mark.parametrize("write_spec", [_write_job, _write_sweep_job])
    def test_job_code_in_repo_symlink_allowed(self, symlink_repo: Path, write_spec: Any) -> None:
        code = _resolve_job_code(load_job(write_spec(symlink_repo, "./src")))
        assert code._spec_root == symlink_repo.resolve()

    @pytest.mark.parametrize("write_spec", [_write_job, _write_sweep_job])
    def test_job_code_out_of_repo_symlink_rejected(self, symlink_repo: Path, write_spec: Any) -> None:
        job = load_job(write_spec(symlink_repo, "./ext"))
        with pytest.raises(LocalPathContainmentError, match="symbolic link"):
            _resolve_job_code(job)

    @pytest.mark.parametrize("path_value,allowed", [("./src", True), ("./ext", False)])
    def test_data_upload_symlinks(self, symlink_repo: Path, path_value: str, allowed: bool) -> None:
        spec = symlink_repo / "data.yml"
        spec.write_text(f"name: d\nversion: '1'\ntype: uri_folder\npath: {path_value}\n")
        data = load_data(spec)
        with patch("azure.ai.ml._artifacts._artifact_utilities.upload_artifact", side_effect=_walk_then_stop):
            with pytest.raises(_UploadReached if allowed else LocalPathContainmentError):
                _check_and_upload_path(data, MagicMock(), "data")

    def test_python_code_symlink_outside_folder_requires_opt_in(
        self, symlink_repo: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from azure.ai.ml.entities import CommandComponent

        # no spec root is known for entities constructed in Python, so only the uploaded folder is allowed
        with pytest.raises(LocalPathContainmentError, match="symbolic link"):
            Code(path=str((symlink_repo / "src").resolve()))
        component = CommandComponent(name="c", command="echo hi", code=str(symlink_repo / "src"), environment=_ENV)
        with pytest.raises(LocalPathContainmentError, match="symbolic link"):
            with component._build_code():
                pass

        monkeypatch.setenv(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR, "true")
        Code(path=str((symlink_repo / "src").resolve()))
        with component._build_code() as code:
            assert getattr(code, "_spec_root", None) is None

    def test_spec_root_captured_while_opted_in(self, symlink_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR, "true")
        component = load_component(_write_component(symlink_repo, "./ext"))
        assert component._spec_root == symlink_repo.resolve()
        monkeypatch.delenv(ALLOW_EXTERNAL_ARTIFACT_PATHS_ENV_VAR)
        with pytest.raises(LocalPathContainmentError, match="symbolic link"):
            with component._build_code():
                pass

    def test_artifact_include_symlink_limited_to_download_folder(self, symlink_repo: Path) -> None:
        dst = symlink_repo.parent / "dst"
        with upload_spec_root(symlink_repo.resolve()):
            # spec root is allowed for local content, but not for downloaded artifacts
            AdditionalIncludes._copy(
                symlink_repo / "src",
                dst,
                ignore_file=ComponentIgnoreFile(symlink_repo / "src"),
                boundary=(symlink_repo / "src").resolve(),
            )
            with pytest.raises(LocalPathContainmentError, match="symbolic link"):
                AdditionalIncludes._copy(
                    symlink_repo / "src",
                    symlink_repo.parent / "dst2",
                    ignore_file=ComponentIgnoreFile(symlink_repo / "src"),
                    boundary=(symlink_repo / "src").resolve(),
                    allow_spec_root=False,
                )
