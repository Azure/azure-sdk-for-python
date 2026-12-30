# -------------------------------------------------------------------------
# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License. See License.txt in the project root for
# license information.
# -------------------------------------------------------------------------
"""Tests that read the package's build configuration files and check key settings.

Nothing is compiled. A wrong value here, such as the wrong Python version, a
missing processor type, or the wrong library version, would produce a package
that installs but is wrong, and such mistakes are often found only after release.

The source archive leaves this file out because some of these tests read files that
exist only in the repository.
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def _read_toml(path):
    """Read one configuration file and return its contents."""
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib

    with path.open("rb") as stream:
        return tomllib.load(stream)


@pytest.mark.parametrize(
    "module_names",
    [
        ("test_query_plan_packaging_unit.py",),
        ("test_build_configuration_unit.py",),
        ("test_query_plan_packaging_unit.py", "test_build_configuration_unit.py"),
        ("test_build_configuration_unit.py", "test_query_plan_packaging_unit.py"),
    ],
    ids=["query-plan-only", "configuration-only", "query-plan-first", "configuration-first"],
)
def test_build_helpers_import_without_retaining_checkout_path(tmp_path, module_names):
    """Each build test file can be loaded first, on its own or together with the other,
    without relying on PYTHONPATH.

    The check runs in a fresh Python process, so a helper module already loaded by
    this test run cannot hide an import error. Loading a test file must not leave
    the checkout folder on ``sys.path`` or require the build backend's dependencies.
    """
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            """
import runpy
import sys
from pathlib import Path

original_path = list(sys.path)
sys.modules["maturin"] = None
sys.modules["tomli"] = None
assert "azure_cosmos_package_builder" not in sys.modules
for argument in sys.argv[1:]:
    test_path = Path(argument)
    runpy.run_path(str(test_path))
    assert sys.path == original_path
    assert "azure_cosmos_package_builder" not in sys.modules
""",
            *(str(Path(__file__).resolve().with_name(name)) for name in module_names),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_wheel_targets_and_build_settings():
    """pyproject.toml lists the expected wheels: one wheel per platform for Python
    3.10 and later, for Windows (x64, ARM64), Linux (x64, ARM64; none for
    musl-based Linux such as Alpine) and macOS (ARM64). It also pins maturin
    1.15.0 as the build tool and builds with the exact library versions in
    Cargo.lock. No wheel is built.
    """
    config = _read_toml(PACKAGE_ROOT / "pyproject.toml")
    wheels = config["tool"]["cibuildwheel"]
    assert wheels["build"] == ["cp310-*"]
    assert wheels["skip"] == ["*-musllinux*"]
    assert wheels["windows"]["archs"] == ["AMD64", "ARM64"]
    assert wheels["linux"]["archs"] == ["x86_64", "aarch64"]
    assert {"AZURE_COSMOS_BUILD_PYTHON_COMMIT", "BUILD_SOURCEVERSION"} <= set(wheels["linux"]["environment-pass"])
    assert wheels["macos"]["archs"] == ["arm64"]
    assert wheels["linux"]["manylinux-x86_64-image"] == "manylinux_2_28"
    assert wheels["linux"]["manylinux-aarch64-image"] == "manylinux_2_28"
    assert config["build-system"]["requires"] == ["maturin==1.15.0", "packaging>=24.2"]
    assert config["build-system"]["build-backend"] == "azure_cosmos_package_builder"
    assert (PACKAGE_ROOT / "azure_cosmos_package_builder.py").is_file()
    assert config["build-system"]["backend-path"] == ["."]
    assert config["tool"]["maturin"]["locked"] is True
    assert config["tool"]["maturin"]["module-name"] == "azure.cosmos._rust"
    assert config["tool"]["maturin"]["features"] == ["pyo3/extension-module"]


def _version_file_matches(version_file_value, release_version):
    """Return True if the version in _version.py agrees with the release version.

    Nightly builds rewrite only _version.py, to the release number followed by
    "a" and the build number (for example 5.0.0a20261211001), so that form is
    accepted too.
    """
    if version_file_value == release_version:
        return True
    nightly = re.fullmatch(r"(\d+\.\d+\.\d+)a\d+", version_file_value)
    release_number = re.match(r"\d+\.\d+\.\d+", release_version)
    return bool(nightly and release_number and nightly.group(1) == release_number.group(0))


@pytest.mark.parametrize(
    "version_file_value, expected",
    [
        ("5.0.0b1", True),
        ("5.0.0a20261211001", True),
        ("5.0.0b2", False),
        ("5.0.1a20261211001", False),
        ("4.17.2", False),
    ],
)
def test_version_file_comparison_accepts_nightly_builds(version_file_value, expected):
    """A nightly build's version still counts as the same release; any other
    difference does not."""
    assert _version_file_matches(version_file_value, "5.0.0b1") is expected


def test_package_version_is_the_same_everywhere():
    """The version in pyproject.toml (used for the wheel and source archive name),
    azure/cosmos/_version.py (reported at run time), the first release heading
    in CHANGELOG.md and api.metadata.yml (the API review record) all show the
    same version, so a release cannot ship with a version number that differs
    between files.
    """
    release_version = _read_toml(PACKAGE_ROOT / "pyproject.toml")["project"]["version"]

    version_file = (PACKAGE_ROOT / "azure" / "cosmos" / "_version.py").read_text(encoding="utf-8")
    version_values = re.findall(r"""^VERSION\s*=\s*["']([^"']+)["']""", version_file, flags=re.MULTILINE)
    assert len(version_values) == 1, "_version.py must set VERSION exactly once"
    assert _version_file_matches(version_values[0], release_version), (
        f"_version.py has {version_values[0]} but pyproject.toml has {release_version}"
    )

    changelog = (PACKAGE_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    first_heading = re.search(r"^#{2,3}\s+(\d+\.\d+\.\d+\S*)\s+\(", changelog, flags=re.MULTILINE)
    assert first_heading is not None, "CHANGELOG.md has no release heading"
    assert first_heading.group(1) == release_version, (
        f"The first release in CHANGELOG.md is {first_heading.group(1)} but pyproject.toml has {release_version}"
    )

    api_metadata = (PACKAGE_ROOT / "api.metadata.yml").read_text(encoding="utf-8")
    api_versions = re.findall(r"^packageVersion:\s*(\S+)\s*$", api_metadata, flags=re.MULTILINE)
    assert api_versions == [release_version], (
        f"api.metadata.yml has packageVersion {api_versions} but pyproject.toml has {release_version}. "
        "Regenerate api.md and api.metadata.yml."
    )


def test_driver_library_is_pinned_with_expected_features():
    """The compiled module uses the exact driver release recorded in Cargo.lock.
    Customer builds turn on only the expected features. The test-only features
    (fault injection and an in-memory test service) are used only when running
    the compiled module's own tests (cargo test). A test build with the
    test-probes feature also turns them on, so the Python tests can inject
    failures and run against the in-memory test service.
    """
    workspace = _read_toml(PACKAGE_ROOT / "Cargo.toml")
    binding = _read_toml(PACKAGE_ROOT / "azure_cosmos_rust" / "Cargo.toml")
    driver = workspace["workspace"]["dependencies"]["azure_data_cosmos_driver"]
    for group in ("dependencies", "dev-dependencies"):
        dependency = binding[group]["azure_data_cosmos_driver"]
        assert dependency["workspace"] is True
        assert "path" not in dependency
    assert binding["dependencies"]["azure_data_cosmos_driver"]["features"] == ["unstable_patch"]
    assert binding["dev-dependencies"]["azure_data_cosmos_driver"]["features"] == [
        "__internal_in_memory_emulator", "fault_injection"
    ]
    assert binding["features"] == {
        "default": ["extension-module"],
        "extension-module": ["pyo3/extension-module"],
        "native-query-plan": ["azure_data_cosmos_driver/__internal_native_query_plan"],
        "test-probes": [
            "azure_data_cosmos_driver/fault_injection", "azure_data_cosmos_driver/__internal_in_memory_emulator"
        ],
    }
    assert set(binding["dependencies"]["pyo3"]["features"]) == {
        "abi3-py310", "generate-import-lib"
    }
    lock = _read_toml(PACKAGE_ROOT / "Cargo.lock")
    locked_drivers = [package for package in lock["package"] if package["name"] == "azure_data_cosmos_driver"]
    assert len(locked_drivers) == 1
    assert driver == f"={locked_drivers[0]['version']}"
    # Every crate, including the driver, comes from crates.io. Only the
    # package's own crate has no source.
    not_from_crates_io = {
        package["name"] for package in lock["package"]
        if package.get("source") != "registry+https://github.com/rust-lang/crates.io-index"
    }
    assert not_from_crates_io == {"azure_cosmos_rust"}


def test_minimum_compiler_version_matches_toolchain():
    """Contributors and official builds use the same Rust version.

    The minimum compiler version in Cargo.toml (``rust-version``) sets the version.
    ms-rust-toolchain.toml always selects the Microsoft build of that version.
    rust-toolchain.toml is valid in one of two states:

    - In a checkout, it selects public Rust of that version, which anyone can install
      with rustup, with the same profile as the Microsoft file.
    - In an official build, it is an exact copy of ms-rust-toolchain.toml, because
      the pipeline copies that file over it before installing Rust.
    """
    version = _read_toml(PACKAGE_ROOT / "Cargo.toml")["workspace"]["package"]["rust-version"]
    microsoft_path = PACKAGE_ROOT / "ms-rust-toolchain.toml"
    active_path = PACKAGE_ROOT / "rust-toolchain.toml"
    microsoft = _read_toml(microsoft_path)["toolchain"]
    assert microsoft["channel"] == "ms-prod-" + version
    if active_path.read_bytes() == microsoft_path.read_bytes():
        return
    active = _read_toml(active_path)["toolchain"]
    assert active == dict(microsoft, channel=version)


def test_windows_arm64_build_settings():
    """Windows ARM64 wheels are built on an x64 machine, so the build must name the
    target processor (``CARGO_BUILD_TARGET``) and the folder with the ARM64 Python
    library (``PYO3_CROSS_LIB_DIR``). The whole override list is compared, so an
    extra override is also caught.
    """
    config = _read_toml(PACKAGE_ROOT / "pyproject.toml")
    overrides = config["tool"]["cibuildwheel"]["overrides"]
    assert overrides == [{
        "select": "*-win_arm64",
        "environment": {
            "CARGO_BUILD_TARGET": "aarch64-pc-windows-msvc",
            "PYO3_CROSS_LIB_DIR": "$PYTHON_ARM64_LIB_DIR",
        },
    }]


def test_source_archive_lists_build_files():
    """The source archive settings include the package builder, type stub,
    license, Rust version file, docs, samples and test files. They leave out the
    scratch output that test workloads write and the tests that need repository
    files the archive does not have. The two scripts the Linux wheel
    build runs exist in the checkout; they are not in the archive. No archive is
    built.
    """
    maturin = _read_toml(PACKAGE_ROOT / "pyproject.toml")["tool"]["maturin"]
    source_inputs = {
        entry["path"] for entry in maturin["include"]
        if entry["format"] == "sdist"
    }
    assert {
        "azure_cosmos_package_builder.py",
        "azure_cosmos_wheel_notices.py",
        "azure/cosmos/_rust.pyi",
        "LICENSE",
        "rust-toolchain.toml",
        "*.md",
        "doc/**/*.rst",
        "samples/**/*.py",
        "samples/**/*.md",
        "tests/**/*.py",
    } <= source_inputs
    assert "tests/workloads/**" in maturin["exclude"]
    assert not any(path.startswith("tests/workloads/") for path in source_inputs)
    for name in ("test_build_configuration_unit.py", "test_ci_selection_unit.py", "test_required_ci_unit.py"):
        assert (PACKAGE_ROOT / "tests" / "common" / name).is_file()
        assert {"path": f"tests/common/{name}", "format": "sdist"} in maturin["exclude"]
    for name in ("install-msrustup.sh", "configure-cargo-feed.sh"):
        assert (PACKAGE_ROOT / "scripts" / name).is_file()


def test_wheel_leaves_out_shared_azure_namespace_file():
    """The azure folder is shared by all azure-* packages, so the wheel must not
    include ``azure/__init__.py``."""
    excludes = _read_toml(PACKAGE_ROOT / "pyproject.toml")["tool"]["maturin"]["exclude"]
    namespace_rules = [
        entry for entry in excludes
        if (entry if isinstance(entry, str) else entry["path"]) == "azure/__init__.py"
    ]
    assert namespace_rules == [{"path": "azure/__init__.py", "format": "wheel"}]


def test_type_stub_matches_extension_exports():
    """The type stub ``_rust.pyi`` declares exactly the names the compiled extension
    exports, including the two build labels. Editors and type checkers read the
    stub, so a name missing from either side would only show up when called.
    Skipped when the extension is not built.
    """
    extension = pytest.importorskip("azure.cosmos._rust")
    stub = ast.parse(Path(extension.__file__).with_name("_rust.pyi").read_text(encoding="utf-8"))
    declared = {
        node.name for node in stub.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    } | {
        node.target.id for node in stub.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    }
    exported = {name for name in vars(extension) if not name.startswith("__")}
    exported |= {name for name in ("__python_commit__", "__driver_version__") if hasattr(extension, name)}
    assert {"__python_commit__", "__driver_version__"} <= exported
    probes = {
        "_AsyncOperationProbe",
        "_create_in_memory_emulator_runtime",
        "_debug_attempt_count",
        "_debug_diagnostics_json_count",
        "_debug_cached_account_regions",
        "_debug_fault_injection_rule_hit_count",
        "_debug_operation_count",
        "_debug_retry_count",
        "_debug_set_fault_injection_rule_enabled",
    }
    assert not declared.intersection(probes), "Test-only exports must not be in the customer stub"
    assert exported - declared in (set(), probes)
    assert sorted(declared - exported) == []
    for label in ("__python_commit__", "__driver_version__"):
        assert isinstance(getattr(extension, label), str) and getattr(extension, label)
