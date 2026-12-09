from packaging.version import Version

from ci_tools.scenario.dependency_resolution import (
    MAXIMUM_VERSION_SPECIFIC_OVERRIDES,
    MINIMUM_VERSION_GENERIC_OVERRIDES,
    process_bounded_versions,
)

PKGPNAME = "azure-eventhub-checkpointstoreblob"

CRYPTO_VERSIONS = [
    "40.0.2",
    "41.0.0",
    "44.0.1",
    "49.0.0",
    "50.0.0",
    "50.0.1",
    "50.0.2",
    "51.0.0",
    "51.0.1",
]


def test_cryptography_maximum_excludes_msal_incompatible_versions():
    # MSAL >= 1.37.0 requires cryptography<51, so every 51.x version must be filtered out.
    result = process_bounded_versions(PKGPNAME, "cryptography", list(CRYPTO_VERSIONS))

    assert "51.0.0" not in result
    assert "51.0.1" not in result
    assert max(Version(v) for v in result) == Version("50.0.2")


def test_cryptography_maximum_bound_is_inclusive():
    bound = MAXIMUM_VERSION_SPECIFIC_OVERRIDES[PKGPNAME]["cryptography"]

    assert bound in process_bounded_versions(PKGPNAME, "cryptography", [bound])


def test_cryptography_maximum_leaves_generic_minimum_intact():
    # The security floor from MINIMUM_VERSION_GENERIC_OVERRIDES must still apply on top of the cap.
    result = process_bounded_versions(PKGPNAME, "cryptography", list(CRYPTO_VERSIONS))
    floor = Version(MINIMUM_VERSION_GENERIC_OVERRIDES["cryptography"])

    assert "40.0.2" not in result
    assert all(Version(v) >= floor for v in result)
    assert "41.0.0" in result


def test_maximum_override_is_scoped_to_the_originating_package():
    # Other packages that depend on cryptography must not inherit the cap.
    for other in ["azure-eventhub", "azure-eventhub-checkpointstoreblob-aio", "azure-identity"]:
        assert "51.0.0" in process_bounded_versions(other, "cryptography", list(CRYPTO_VERSIONS))


def test_unrelated_packages_are_unchanged():
    versions = ["0.6.1", "0.7.0", "1.0.0"]

    # isodate and urllib3 carry no bound in either override dictionary.
    assert process_bounded_versions(PKGPNAME, "isodate", list(versions)) == versions
    assert process_bounded_versions(PKGPNAME, "urllib3", list(versions)) == versions
