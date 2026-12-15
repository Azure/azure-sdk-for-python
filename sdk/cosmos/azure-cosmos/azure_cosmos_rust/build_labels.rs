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

/// The azure-sdk-for-python commit. A value set by the person building wins.
/// Otherwise use the commit Azure Pipelines is building.
pub fn python_commit(explicit: Option<&str>, build_source_version: Option<&str>) -> String {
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
    fn python_commit_prefers_the_explicit_value() {
        assert_eq!(python_commit(Some("abc"), Some("def")), "abc");
        assert_eq!(python_commit(Some(""), Some("def")), "def");
        assert_eq!(python_commit(None, None), UNKNOWN);
    }
}
