//! Picks the two commit labels that `build.rs` builds into the module: the
//! azure-sdk-for-python commit and the azure_data_cosmos_driver commit.
//!
//! Support engineers and scripts read them as `_rust.__python_commit__` and
//! `_rust.__driver_commit__` to tell which sources a package was built from.

/// The driver's package name in `Cargo.lock`.
pub const DRIVER_PACKAGE: &str = "azure_data_cosmos_driver";
/// Used when the commit cannot be found.
pub const UNKNOWN: &str = "unknown";
/// The driver was built from a local folder, not from a git commit.
pub const LOCAL: &str = "local";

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

/// The azure_data_cosmos_driver commit. A value set by the person building
/// wins. Otherwise read the driver's source from `Cargo.lock`: a git source
/// gives its pinned commit, and a registry source such as crates.io gives
/// `azure_data_cosmos_driver@<version>`, the driver's release tag in
/// azure-sdk-for-rust. A driver entry with no `source` was built from a local
/// folder.
pub fn driver_commit(explicit: Option<&str>, cargo_lock: Option<&str>) -> String {
    if let Some(value) = explicit.map(str::trim).filter(|value| !value.is_empty()) {
        return value.to_string();
    }
    let Some(cargo_lock) = cargo_lock else {
        return UNKNOWN.to_string();
    };
    for package in cargo_lock.split("[[package]]").skip(1) {
        if package_field(package, "name") != Some(DRIVER_PACKAGE) {
            continue;
        }
        return match package_field(package, "source") {
            None => LOCAL.to_string(),
            Some(source) if source.starts_with("registry+") || source.starts_with("sparse+") => {
                match package_field(package, "version") {
                    Some(version) if !version.is_empty() => format!("{DRIVER_PACKAGE}@{version}"),
                    _ => UNKNOWN.to_string(),
                }
            }
            Some(source) => git_commit(source).unwrap_or(UNKNOWN).to_string(),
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

/// Returns the 40-character commit from a `git+...#<commit>` source.
fn git_commit(source: &str) -> Option<&str> {
    let commit = source.strip_prefix("git+")?.rsplit_once('#')?.1;
    (commit.len() == 40 && commit.bytes().all(|byte| byte.is_ascii_hexdigit())).then_some(commit)
}

#[cfg(test)]
mod tests {
    use super::*;

    const SHA: &str = "b485409baf6e24ce198b028fb6d1c5a54a0e6d4c";

    /// A small `Cargo.lock` with the driver entry using `driver_source`.
    fn cargo_lock_with_driver(driver_source: Option<&str>) -> String {
        let source = driver_source
            .map(|value| format!("source = \"{value}\"\n"))
            .unwrap_or_default();
        format!(
            "version = 4\n\n[[package]]\nname = \"azure_data_cosmos_driver_macros\"\n\
             version = \"1.0.0\"\nsource = \"git+https://example/repo#{}\"\n\n\
             [[package]]\nname = \"{DRIVER_PACKAGE}\"\nversion = \"1.1.0\"\n{source}\
             dependencies = [\n \"serde\",\n]\n",
            "0".repeat(40)
        )
    }

    #[test]
    fn driver_commit_comes_from_the_pinned_git_source() {
        let source = format!("git+https://github.com/Azure/azure-sdk-for-rust?rev={SHA}#{SHA}");
        assert_eq!(
            driver_commit(None, Some(&cargo_lock_with_driver(Some(&source)))),
            SHA
        );
    }

    #[test]
    fn driver_commit_names_the_release_for_a_registry_source() {
        for registry in [
            "registry+https://github.com/rust-lang/crates.io-index",
            "sparse+https://index.crates.io/",
        ] {
            assert_eq!(
                driver_commit(None, Some(&cargo_lock_with_driver(Some(registry)))),
                format!("{DRIVER_PACKAGE}@1.1.0")
            );
        }
    }

    #[test]
    fn driver_commit_reports_local_and_unknown_sources() {
        assert_eq!(
            driver_commit(None, Some(&cargo_lock_with_driver(None))),
            LOCAL
        );
        assert_eq!(
            driver_commit(
                None,
                Some(&cargo_lock_with_driver(Some("path+file:///driver")))
            ),
            UNKNOWN
        );
        assert_eq!(driver_commit(None, Some("version = 4\n")), UNKNOWN);
        assert_eq!(driver_commit(None, None), UNKNOWN);
    }

    #[test]
    fn explicit_values_win_and_blank_values_are_ignored() {
        assert_eq!(
            driver_commit(Some("abc"), Some(&cargo_lock_with_driver(None))),
            "abc"
        );
        assert_eq!(
            driver_commit(Some(" "), Some(&cargo_lock_with_driver(None))),
            LOCAL
        );
        assert_eq!(python_commit(Some("abc"), Some("def")), "abc");
        assert_eq!(python_commit(Some(""), Some("def")), "def");
        assert_eq!(python_commit(None, None), UNKNOWN);
    }
}
