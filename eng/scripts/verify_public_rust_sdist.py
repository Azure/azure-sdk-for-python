# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

"""Build a staged Rust sdist with only public package sources."""

import argparse
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory

from check_rust_artifacts import check_wheel

CRATES_MIRROR = "CARGO_REGISTRIES_AZURE_SDK_FOR_RUST_PUBLIC"


def verify_sdist(archive: Path, directory: Path) -> None:
    with tarfile.open(archive, "r:gz") as source:
        if not any(
            member.isfile()
            and (path := PurePosixPath(member.name)).name == "rust-toolchain.toml"
            and len(path.parts) == 2
            for member in source
        ):
            sys.exit(f"{archive.name}: missing the root rust-toolchain.toml")

    # Use the public rustup proxies and installed compiler from this job, but no
    # Cargo cache/configuration or checkout directory. Network-isolated agents reach
    # crates.io and PyPI only through the job's public mirrors, so keep those.
    for parent in directory.parents:
        for name in ("config", "config.toml"):
            if (config := parent / ".cargo" / name).is_file():
                sys.exit(f"Cannot isolate the public sdist build from ancestor Cargo configuration: {config}")
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.upper().startswith(
            ("CARGO_", "MSRUSTUP_", "RUSTUP_", "PIP_", "UV_", "PYTHON", "RUSTC", "RUSTFLAGS")
        )
    }
    cargo_home = directory / "cargo"
    environment.update(
        RUSTUP_HOME=os.environ["RUSTUP_HOME"],
        PATH=os.pathsep.join((str(Path(os.environ["CARGO_HOME"]) / "bin"), os.environ["PATH"])),
        CARGO_HOME=str(cargo_home),
        PIP_CONFIG_FILE=os.devnull,
        PIP_INDEX_URL=os.environ.get("PIP_INDEX_URL", "https://pypi.org/simple/"),
        TMPDIR=str(directory),
        TMP=str(directory),
        TEMP=str(directory),
    )
    if index := os.environ.get(f"{CRATES_MIRROR}_INDEX"):
        environment.update(
            {name: value for name, value in os.environ.items() if name.upper().startswith(CRATES_MIRROR)}
        )
        cargo_home.mkdir()
        (cargo_home / "config.toml").write_text(
            f'[registries.azure-sdk-for-rust-public]\nindex = "{index}"\n\n'
            '[source.crates-io]\nreplace-with = "azure-sdk-for-rust-public"\n'
        )
    # Windows jobs fetch git dependencies with the git CLI, which honors core.longpaths.
    if fetch_with_cli := os.environ.get("CARGO_NET_GIT_FETCH_WITH_CLI"):
        environment["CARGO_NET_GIT_FETCH_WITH_CLI"] = fetch_with_cli
    if ca_bundle := environment.get("SSL_CERT_FILE"):
        environment.update(CARGO_HTTP_SSL_CAINFO=ca_bundle, PIP_CERT=ca_bundle)
    staged = directory / archive.name
    shutil.copyfile(archive, staged)
    wheels = directory / "wheel"
    venv = directory / "venv"
    # The pipeline's uv-created venv may not have pip installed.
    subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], cwd=directory, env=environment, check=True)
    pip_python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        [
            str(pip_python),
            "-I",
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-cache-dir",
            "--wheel-dir",
            str(wheels),
            str(staged),
        ],
        cwd=directory,
        env=environment,
        check=True,
    )
    built_wheels = list(wheels.glob("*.whl"))
    if len(built_wheels) != 1:
        sys.exit(f"{archive.name}: expected one rebuilt wheel, found {len(built_wheels)}.")
    if errors := check_wheel(built_wheels[0], "public", require_rust=True):
        sys.exit("\n".join(errors))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("rust_package", type=Path)
    parser.add_argument("temp_directory", type=Path)
    args = parser.parse_args()
    package_artifacts = args.artifacts / args.rust_package.name
    package_info = args.artifacts / "PackageInfo" / f"{args.rust_package.name}.json"
    if not package_info.is_file() and not package_artifacts.exists():
        print(f"No build artifacts targeted for {args.rust_package.name}.")
        return
    archives = list(package_artifacts.glob("*.tar.gz"))
    if len(archives) != 1:
        sys.exit(f"Expected one sdist in {package_artifacts}, found {len(archives)}.")
    with TemporaryDirectory(prefix="public-rust-sdist-", dir=args.temp_directory.resolve()) as directory:
        verify_sdist(archives[0], Path(directory))


if __name__ == "__main__":
    main()
