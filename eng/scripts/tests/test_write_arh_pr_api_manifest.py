import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import write_arh_pr_api_manifest

HEAD_SHA = "0123456789abcdef0123456789abcdef01234567"
API_HASH = "a" * 64


class WriteArhPrApiManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.artifact_dir = pathlib.Path(self.temp_dir.name) / "staging"
        (self.artifact_dir / "PackageInfo").mkdir(parents=True)
        self.output_dir = pathlib.Path(self.temp_dir.name) / "evidence"

    def add_package(self, name, version="1.10.0", api_hash=API_HASH, metadata=True, metadata_hash=None, **info):
        properties = {"Name": name, "Version": version, "DirectoryPath": f"sdk/example/{name}", **info}
        if api_hash is not None:
            properties["ApiHash"] = api_hash
        (self.artifact_dir / "PackageInfo" / f"{name}.json").write_text(json.dumps(properties), encoding="utf-8-sig")
        if metadata:
            package_dir = self.artifact_dir / name
            package_dir.mkdir()
            (package_dir / "api.metadata.yml").write_text(
                f"apiHash: {metadata_hash or api_hash}\npackageVersion: {version}\nparserVersion: 0.3.20\n",
                encoding="utf-8",
            )

    def write(self, head_sha=HEAD_SHA):
        path = write_arh_pr_api_manifest.write_manifest(self.artifact_dir, head_sha, self.output_dir)
        return json.loads(path.read_text(encoding="utf-8"))

    def assert_fails(self, pattern, head_sha=HEAD_SHA):
        with self.assertRaisesRegex(ValueError, pattern):
            self.write(head_sha)
        self.assertFalse(self.output_dir.exists())

    def test_writes_v1_manifest_and_omits_packages_without_api_metadata(self):
        self.add_package("azure-example")
        self.add_package("azure-mgmt-example", api_hash=None, metadata=False)
        self.add_package("azure-other", api_hash="", metadata=False)

        manifest = self.write()

        self.assertEqual(
            manifest,
            {
                "schemaVersion": 1,
                "pullRequestHeadSha": HEAD_SHA,
                "packages": [
                    {
                        "packageName": "azure-example",
                        "packageVersion": "1.10.0",
                        "packageRelativePath": "sdk/example/azure-example",
                        "apiHash": API_HASH,
                    }
                ],
            },
        )
        self.assertEqual([p.name for p in self.output_dir.iterdir()], ["manifest.json"])

    def test_writes_empty_package_list(self):
        self.assertEqual(self.write()["packages"], [])

    def test_rejects_invalid_head_sha(self):
        for head_sha in ("", HEAD_SHA[:-1], HEAD_SHA.upper(), "$(System.PullRequest.SourceCommitId)"):
            with self.subTest(head_sha=head_sha):
                self.assert_fails("pullRequestHeadSha", head_sha)

    def test_rejects_api_hash_without_metadata(self):
        self.add_package("azure-example", metadata=False)
        self.assert_fails("has ApiHash but")

    def test_rejects_metadata_without_api_hash(self):
        self.add_package("azure-example", api_hash=None, metadata_hash=API_HASH)
        self.assert_fails("has no ApiHash")

    def test_rejects_metadata_without_package_info(self):
        (self.artifact_dir / "azure-orphan").mkdir()
        (self.artifact_dir / "azure-orphan" / "api.metadata.yml").write_text(
            f"apiHash: {API_HASH}\npackageVersion: 1.0.0\n", encoding="utf-8"
        )
        self.assert_fails("no corresponding PackageInfo")

    def test_rejects_package_info_disagreeing_with_metadata(self):
        self.add_package("azure-example", metadata_hash="b" * 64)
        self.assert_fails("ApiHash does not match")

    def test_rejects_version_disagreeing_with_metadata(self):
        self.add_package("azure-example")
        (self.artifact_dir / "azure-example" / "api.metadata.yml").write_text(
            f"apiHash: {API_HASH}\npackageVersion: 1.1\n", encoding="utf-8"
        )
        self.assert_fails("Version does not match")

    def test_rejects_missing_or_invalid_fields(self):
        cases = (
            ({"DirectoryPath": ""}, "DirectoryPath"),
            ({"DirectoryPath": "sdk\\example\\azure-example"}, "repository-relative"),
            ({"DirectoryPath": "/sdk/example/azure-example"}, "repository-relative"),
            ({"DirectoryPath": "sdk/../azure-example"}, "repository-relative"),
            ({"version": ""}, "packageVersion"),
            ({"api_hash": "not-a-hash"}, "SHA-256"),
        )
        for overrides, pattern in cases:
            with self.subTest(overrides=overrides):
                self.setUp()
                self.add_package("azure-example", **overrides)
                self.assert_fails(pattern)

    def test_rejects_duplicate_identities(self):
        self.add_package("azure-example")
        self.add_package("azure_example")
        self.assert_fails("Duplicate package 'azure_example'")

        self.setUp()
        self.add_package("azure-example")
        self.add_package("azure-other", DirectoryPath="sdk/example/azure-example")
        self.assert_fails("Duplicate package path")

    def test_rejects_non_empty_output_directory(self):
        self.add_package("azure-example")
        self.output_dir.mkdir()
        (self.output_dir / "other.txt").write_text("", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "must be empty"):
            self.write()


if __name__ == "__main__":
    unittest.main()
