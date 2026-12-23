import logging
from packaging.version import InvalidVersion, Version, parse
import sys
from urllib3 import Retry, PoolManager
import json
import os
from typing import List


def get_pypi_xmlrpc_client():
    """This is actually deprecated client."""
    import xmlrpc.client

    return xmlrpc.client.ServerProxy("https://pypi.python.org/pypi", use_datetime=True)


class PyPIClient:
    """Unified package-index client.

    By default, reads ``PIP_INDEX_URL`` to decide the backend:
    * If the URL contains ``pkgs.dev.azure.com`` → Azure Artifacts REST API.
    * Otherwise → PyPI JSON API (``https://pypi.org``).

    Pass ``force_pypi=True`` to ignore ``PIP_INDEX_URL`` and select the PyPI
    JSON backend. Requests use ``host`` (public PyPI by default), so an
    explicitly supplied host is still honored.
    """

    def __init__(self, host="https://pypi.org", force_pypi=False):
        index_url = os.environ.get("PIP_INDEX_URL", "")

        # Lazy import to avoid circular deps at module level.
        from pypi_tools.azdo import parse_pip_index_url, AzureArtifactsClient

        azdo_cfg = None if force_pypi else (parse_pip_index_url(index_url) if index_url else None)

        if azdo_cfg is not None:
            self._backend = "azdo"
            self._azdo = AzureArtifactsClient(azdo_cfg)
        else:
            self._backend = "pypi"
            self._host = host
            self._http = PoolManager(
                retries=Retry(total=3, raise_on_status=True),
                ca_certs=os.getenv("REQUESTS_CA_BUNDLE", None),
            )

    def _pypi_http(self):
        """Lazy PoolManager for pypi.org fallback when on AzDO backend."""
        if not hasattr(self, "_pypi_http_pool"):
            self._pypi_http_pool = PoolManager(
                retries=Retry(total=3, raise_on_status=True),
                ca_certs=os.getenv("REQUESTS_CA_BUNDLE", None),
            )
        return self._pypi_http_pool

    def _pypi_json_request(self, path, *, strict=False):
        """GET from pypi.org JSON API, using the active backend's http pool if on pypi, else fallback."""
        if self._backend == "pypi":
            url = "{host}{path}".format(host=self._host, path=path)
            response = self._http.request("get", url)
        else:
            url = "https://pypi.org{path}".format(path=path)
            response = self._pypi_http().request("get", url)
        if strict:
            if response.status == 404:
                return None
            if response.status != 200:
                raise ValueError(f"PyPI request failed with HTTP {response.status}: {url}")
        data = json.loads(response.data.decode("utf-8"))
        if strict and not isinstance(data, dict):
            raise ValueError(f"Invalid PyPI JSON response: {url}")
        return data

    # ------------------------------------------------------------------
    # PyPI JSON endpoints (fall back to pypi.org when on AzDO backend)
    # ------------------------------------------------------------------

    def project(self, package_name, *, strict=False):
        if self._backend != "pypi":
            raise NotImplementedError("project() is only available against pypi.org")
        if strict:
            return self._pypi_json_request("/pypi/{}/json".format(package_name), strict=True)
        return self._pypi_json_request("/pypi/{}/json".format(package_name))

    def project_release(self, package_name, version):
        return self._pypi_json_request("/pypi/{}/{}/json".format(package_name, version))

    # ------------------------------------------------------------------
    # Shared interface
    # ------------------------------------------------------------------

    def filter_packages_for_compatibility(self, package_name, version_set):
        if self._backend != "pypi":
            raise NotImplementedError(
                "filter_packages_for_compatibility() requires pypi.org (needs requires_python metadata)"
            )
        from packaging.specifiers import InvalidSpecifier, SpecifierSet

        results: List[Version] = []
        for version in version_set:
            requires_python = self.project_release(package_name, version)["info"]["requires_python"]
            if requires_python:
                try:
                    if parse(".".join(map(str, sys.version_info[:3]))) in SpecifierSet(requires_python):
                        results.append(version)
                except InvalidSpecifier:
                    logging.warn(f"Invalid python_requires {requires_python!r} for package {package_name}=={version}")
                    continue
            else:
                results.append(version)
        return results

    def get_ordered_versions(self, package_name, filter_by_compatibility=False, *, strict=False) -> List[Version]:
        if self._backend == "azdo":
            if strict:
                raise ValueError("Strict release lookup requires the PyPI backend")
            versions = self._azdo.get_ordered_versions(package_name)
            if filter_by_compatibility:
                logging.warning(
                    "filter_by_compatibility is not supported against Azure Artifacts; returning unfiltered versions"
                )
            return versions

        project = self.project(package_name, strict=True) if strict else self.project(package_name)
        if strict:
            if project is None:
                return []
            if not isinstance(project, dict) or not isinstance(project.get("releases"), dict):
                raise ValueError(f"Invalid PyPI release history for {package_name}")
        versions: List[Version] = []
        for package_version, files in project["releases"].items():
            if strict and (
                not isinstance(files, list)
                or any(not isinstance(f, dict) or ("yanked" in f and not isinstance(f["yanked"], bool)) for f in files)
            ):
                raise ValueError(f"Invalid PyPI release files for {package_name} {package_version}")
            try:
                if strict:
                    Version(package_version)
                if not files or all(f.get("yanked", False) for f in files):
                    continue
                versions.append(parse(package_version))
            except InvalidVersion:
                if strict:
                    raise
                logging.warn(f"Invalid version {package_version} for package {package_name}")
                continue
        versions.sort()

        if filter_by_compatibility:
            return self.filter_packages_for_compatibility(package_name, versions)

        return versions

    def get_relevant_versions(self, package_name):
        """Return a tuple: (latest release, latest stable)"""
        versions = self.get_ordered_versions(package_name)
        stable_releases = [version for version in versions if not version.is_prerelease]
        return (versions[-1], stable_releases[-1])

    def get_latest_download_uri(self, package_name, allow_prerelease=False):
        """Return ``(version_str, sdist_download_uri)`` for the latest version.

        Works against both backends:

        * **AzDO Artifacts** — discovers the latest version via the Feed REST API
          and resolves the sdist URL on ``pkgs.dev.azure.com``. The PEP 503 Simple
          index is intentionally avoided because it only serves stale, locally
          cached versions.
        * **PyPI** — reads the JSON API and returns the latest version's sdist URL.
        """
        if self._backend == "azdo":
            return self._azdo.get_latest_download_uri(package_name, allow_prerelease=allow_prerelease)

        versions = self.get_ordered_versions(package_name)
        if not versions:
            return None, None

        if allow_prerelease:
            latest_version = str(versions[-1])
        else:
            stable = [version for version in versions if not version.is_prerelease]
            latest_version = str(stable[-1] if stable else versions[-1])

        data = self.project(package_name)
        files = data.get("releases", {}).get(latest_version) or []
        sdist = next((f for f in files if f.get("packagetype") == "sdist"), None)
        if sdist:
            return latest_version, sdist["url"]
        return latest_version, None


def retrieve_versions_from_pypi(package_name: str) -> List[str]:
    """
    Retrieve all published versions for the package from the active index.

    :param str package_name: The name of the package.
    :rtype: List[str]
    :return: List of all version strings (sorted ascending).
    """
    try:
        client = PyPIClient()
        all_versions = client.get_ordered_versions(package_name)
        return [str(v) for v in all_versions]
    except Exception as ex:
        logging.warning("Failed to retrieve package data for %s: %s", package_name, ex)
        return []
