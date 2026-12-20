//! Picks the two labels that `build.rs` builds into the module: the
//! azure-sdk-for-python commit and the azure_data_cosmos_driver release.
//!
//! Support engineers and scripts read them as `_rust.__python_commit__` and
//! `_rust.__driver_version__` to tell which sources a package was built from.

/// The driver's package name in `Cargo.lock`.
pub const DRIVER_PACKAGE: &str = "azure_data_cosmos_driver";
/// Used when the label cannot be found.
pub const UNKNOWN: &str = "unknown";
/// The two ways `Cargo.lock` names crates.io.
const CRATES_IO_SOURCES: [&str; 2] = [
    "registry+https://github.com/rust-lang/crates.io-index",
    "sparse+https://index.crates.io/",
];

/// Reads the Python revision saved in a source archive. Returns `None` when the
/// file does not exist, as in a git checkout.
pub fn archived_commit(path: &std::path::Path) -> Option<String> {
    match std::fs::read_to_string(path) {
        Ok(revision) => {
            println!("cargo:rerun-if-changed={}", path.display());
            Some(revision)
        }
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => None,
        Err(error) => panic!("Cannot read the PYTHON_COMMIT file in the source archive: {error}"),
    }
}

/// Use the revision saved in the source archive first. A customer who builds the
/// archive in their own pipeline has `BUILD_SOURCEVERSION` set to their own commit,
/// not ours. Without `PYTHON_COMMIT`, try `AZURE_COSMOS_BUILD_PYTHON_COMMIT`,
/// then `BUILD_SOURCEVERSION`. If both are missing or blank, use `unknown`.
pub fn python_commit(
    archived: Option<&str>,
    explicit: Option<&str>,
    build_source_version: Option<&str>,
) -> String {
    if let Some(revision) = archived.map(str::trim) {
        assert!(
            !revision.is_empty() && !revision.contains(['\r', '\n']),
            "The PYTHON_COMMIT file in the source archive must contain one non-empty line."
        );
        return revision.to_string();
    }
    [explicit, build_source_version]
        .into_iter()
        .flatten()
        .map(str::trim)
        .find(|value| !value.is_empty())
        .unwrap_or(UNKNOWN)
        .to_string()
}

/// The azure_data_cosmos_driver release, read from `Cargo.lock` as
/// `azure_data_cosmos_driver@<version>`. The driver must come from crates.io,
/// so a driver from any other source, such as a git commit or a local folder,
/// gives `unknown`, and the release pipeline rejects the package.
pub fn driver_version(cargo_lock: Option<&str>) -> String {
    let Some(cargo_lock) = cargo_lock else {
        return UNKNOWN.to_string();
    };
    for package in cargo_lock.split("[[package]]").skip(1) {
        if package_field(package, "name") != Some(DRIVER_PACKAGE) {
            continue;
        }
        let from_crates_io = package_field(package, "source")
            .is_some_and(|source| CRATES_IO_SOURCES.contains(&source));
        return match package_field(package, "version") {
            Some(version) if from_crates_io && !version.is_empty() => {
                format!("{DRIVER_PACKAGE}@{version}")
            }
            _ => UNKNOWN.to_string(),
        };
    }
    UNKNOWN.to_string()
}

/// Returns the value of `key` in one `[[package]]` section of `Cargo.lock`.
fn package_field<'a>(package: &'a str, key: &str) -> Option<&'a str> {
    package.lines().find_map(|line| {
        let (name, value) = line.split_once('=')?;
        (name.trim() == key).then(|| value.trim().trim_matches('"'))
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A small `Cargo.lock` with the driver entry using `driver_source`.
    fn cargo_lock_with_driver(driver_source: Option<&str>) -> String {
        let source = driver_source
            .map(|value| format!("source = \"{value}\"\n"))
            .unwrap_or_default();
        format!(
            "version = 4\n\n[[package]]\nname = \"azure_data_cosmos_driver_macros\"\n\
             version = \"1.0.0\"\nsource = \"{}\"\n\n\
             [[package]]\nname = \"{DRIVER_PACKAGE}\"\nversion = \"1.1.1\"\n{source}\
             dependencies = [\n \"serde\",\n]\n",
            CRATES_IO_SOURCES[0]
        )
    }

    #[test]
    fn driver_label_names_the_crates_io_release() {
        for source in CRATES_IO_SOURCES {
            assert_eq!(
                driver_version(Some(&cargo_lock_with_driver(Some(source)))),
                format!("{DRIVER_PACKAGE}@1.1.1")
            );
        }
    }

    #[test]
    fn driver_label_is_unknown_for_any_other_source() {
        for source in [
            Some("git+https://github.com/Azure/azure-sdk-for-rust?rev=abc#abc"),
            Some("path+file:///driver"),
            Some("registry+https://example.com/other-index"),
            None,
        ] {
            assert_eq!(
                driver_version(Some(&cargo_lock_with_driver(source))),
                UNKNOWN
            );
        }
        assert_eq!(driver_version(Some("version = 4\n")), UNKNOWN);
        assert_eq!(driver_version(None), UNKNOWN);
    }

    #[test]
    fn missing_archive_revision_allows_a_checkout_build() {
        let path =
            std::env::temp_dir().join(format!("missing-PYTHON_COMMIT-{}", std::process::id()));
        assert_eq!(archived_commit(&path), None);
    }

    #[test]
    #[should_panic(expected = "Cannot read the PYTHON_COMMIT file in the source archive:")]
    fn unreadable_archive_revision_is_not_treated_as_missing() {
        archived_commit(std::path::Path::new("."));
    }

    #[test]
    fn python_commit_prefers_the_archive_then_the_override_then_the_pipeline() {
        assert_eq!(
            python_commit(Some("abc\n"), Some("def"), Some("ghi")),
            "abc"
        );
        assert_eq!(python_commit(None, Some("def"), Some("ghi")), "def");
        assert_eq!(python_commit(None, Some("  "), Some("ghi")), "ghi");
        assert_eq!(python_commit(None, None, None), UNKNOWN);
    }

    #[test]
    #[should_panic(expected = "must contain one non-empty line")]
    fn blank_archive_revision_does_not_fall_back_to_the_pipeline() {
        python_commit(Some("  "), None, Some("ghi"));
    }

    #[test]
    #[should_panic(expected = "must contain one non-empty line")]
    fn multiline_archive_revision_is_rejected() {
        python_commit(Some("abc\ndef"), None, None);
    }
}
