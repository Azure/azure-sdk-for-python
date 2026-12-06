//! Runs before Cargo compiles this crate. It does two jobs:
//!
//! 1. Builds two commit labels into the module: the azure-sdk-for-python commit
//!    and the azure_data_cosmos_driver commit. `build_commit.rs` picks them.
//! 2. When the package builder copies the QueryPlanInterop library files into the
//!    package, checks that each file was built for the same CPU as this build.
//!    QueryPlanInterop is the compiled library the driver uses to plan queries.
//!    A file's name does not say which CPU it is for (x64 and ARM64 files have the
//!    same name), so this reads the CPU from the file's header. The file is never
//!    loaded, so this does not check its dependencies or whether it works.
//!
//! The package builder decides which files to copy. This file checks exactly the
//! files it lists.

use std::env;
use std::fs;
use std::path::PathBuf;

mod build_commit;
mod query_plan_binary;

/// Folder that holds the QueryPlanInterop files to copy into the package.
const SOURCE_DIRECTORY_ENV: &str = "AZURE_COSMOS_QUERYPLANINTEROP_SOURCE_DIR";
/// Names of the files the package builder copied, one per line.
const STAGED_FILES_ENV: &str = "AZURE_COSMOS_QUERYPLANINTEROP_STAGED_FILES";
/// Sets the azure-sdk-for-python commit label.
const PYTHON_COMMIT_ENV: &str = "AZURE_COSMOS_BUILD_PYTHON_COMMIT";
/// Sets the azure_data_cosmos_driver commit label.
const RUST_DRIVER_COMMIT_ENV: &str = "AZURE_COSMOS_BUILD_RUST_DRIVER_COMMIT";
/// Azure Pipelines sets this to the commit being built.
const BUILD_SOURCE_VERSION_ENV: &str = "BUILD_SOURCEVERSION";

/// The main QueryPlanInterop library file name for each operating system.
fn primary_library_name(target_os: &str) -> &'static str {
    match target_os {
        "windows" => "Cosmos.QueryPlanInterop.dll",
        "linux" => "libqueryplaninterop.so",
        "macos" => "libqueryplaninterop.dylib",
        unsupported => panic!("QueryPlanInterop packaging is not supported on {unsupported}"),
    }
}

/// Finds the nearest `Cargo.lock` in this crate's folder or a folder above it.
fn find_cargo_lock() -> Option<PathBuf> {
    let manifest_directory = PathBuf::from(env::var_os("CARGO_MANIFEST_DIR")?);
    manifest_directory
        .ancestors()
        .map(|directory| directory.join("Cargo.lock"))
        .find(|path| path.is_file())
}

fn main() {
    embed_commit_labels();
    check_staged_query_plan_files();
}

/// Builds the two commit labels into the module. The labels name commits only.
/// They do not show local changes that were not committed.
fn embed_commit_labels() {
    let cargo_lock = find_cargo_lock();
    if let Some(path) = &cargo_lock {
        println!("cargo:rerun-if-changed={}", path.display());
    }
    for variable in [
        PYTHON_COMMIT_ENV,
        RUST_DRIVER_COMMIT_ENV,
        BUILD_SOURCE_VERSION_ENV,
    ] {
        println!("cargo:rerun-if-env-changed={variable}");
    }
    let python_commit = build_commit::python_commit(
        env::var(PYTHON_COMMIT_ENV).ok().as_deref(),
        env::var(BUILD_SOURCE_VERSION_ENV).ok().as_deref(),
    );
    let driver_commit = build_commit::driver_commit(
        env::var(RUST_DRIVER_COMMIT_ENV).ok().as_deref(),
        cargo_lock
            .and_then(|path| fs::read_to_string(path).ok())
            .as_deref(),
    );
    println!("cargo:rustc-env={PYTHON_COMMIT_ENV}={python_commit}");
    println!("cargo:rustc-env={RUST_DRIVER_COMMIT_ENV}={driver_commit}");
}

/// Checks the CPU of every QueryPlanInterop file the package builder copied.
/// Does nothing when no source folder is set.
fn check_staged_query_plan_files() {
    println!("cargo:rerun-if-env-changed={SOURCE_DIRECTORY_ENV}");
    println!("cargo:rerun-if-env-changed={STAGED_FILES_ENV}");

    let Some(source_directory) = env::var_os(SOURCE_DIRECTORY_ENV).map(PathBuf::from) else {
        return;
    };
    let Ok(staged_files) = env::var(STAGED_FILES_ENV) else {
        panic!(
            "{SOURCE_DIRECTORY_ENV} is set, but the list of copied library files is missing. \
             Build the package with its build backend (for example `python -m build`), not by \
             running Maturin directly."
        );
    };
    let staged_files: Vec<&str> = staged_files.split('\n').collect();
    let target_os =
        env::var("CARGO_CFG_TARGET_OS").expect("Cargo must provide CARGO_CFG_TARGET_OS");
    let target_arch =
        env::var("CARGO_CFG_TARGET_ARCH").expect("Cargo must provide CARGO_CFG_TARGET_ARCH");
    let target_pointer_width = env::var("CARGO_CFG_TARGET_POINTER_WIDTH")
        .expect("Cargo must provide CARGO_CFG_TARGET_POINTER_WIDTH");
    let primary_library = primary_library_name(&target_os);
    if !staged_files.contains(&primary_library) {
        panic!(
            "{SOURCE_DIRECTORY_ENV} must contain the target library {primary_library}; \
             staged files: {staged_files:?}"
        );
    }
    for name in staged_files {
        let path = source_directory.join(name);
        if !path.is_file() {
            panic!(
                "staged QueryPlanInterop file {} does not exist",
                path.display()
            );
        }
        query_plan_binary::validate_binary_architecture(
            &path,
            &target_os,
            &target_arch,
            &target_pointer_width,
        )
        .unwrap_or_else(|error| panic!("{error}"));
    }

    println!("cargo:rerun-if-changed={}", source_directory.display());
}
