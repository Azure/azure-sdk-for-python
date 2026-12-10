#!/usr/bin/env python

# ------------------------------------
# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.
# ------------------------------------
# pylint:disable=missing-docstring

# Shared metadata must match pyproject.toml; Maturin does not read setup.py.
from io import open
from setuptools import Distribution, find_packages, setup
from setuptools.errors import SetupError
from azure_cosmos_build_metadata import validate_version_metadata


class MetadataOnlyDistribution(Distribution):
    """Allow only the metadata commands egg_info and dist_info. Package builds go through pyproject.toml."""

    def run_commands(self):
        unsupported = set(self.commands) - {"egg_info", "dist_info"}
        if unsupported:
            raise SetupError(
                "setup.py is metadata-only; "
                f"unsupported commands: {', '.join(sorted(unsupported))}. "
                "Use python -m build --wheel or python -m build --sdist "
                "to build the package, or python -m pip install -e . "
                "for development."
            )
        super().run_commands()


# Change the PACKAGE_NAME only to change folder and different name
PACKAGE_NAME = "azure-cosmos"
PACKAGE_PPRINT_NAME = "Cosmos"

# a-b-c => a/b/c
PACKAGE_FOLDER_PATH = PACKAGE_NAME.replace("-", "/")
# a-b-c => a.b.c
NAMESPACE_NAME = PACKAGE_NAME.replace("-", ".")

version = validate_version_metadata()

with open("README.md", encoding="utf-8") as f:
    readme = f.read()

exclude_packages = [
    "tests",
    "samples",
    # Exclude packages that will be covered by PEP420 or nspkg
    "azure",
]

setup(
    distclass=MetadataOnlyDistribution,
    name=PACKAGE_NAME,
    version=version,
    include_package_data=True,
    description="Microsoft Azure {} Client Library for Python".format(PACKAGE_PPRINT_NAME),
    long_description=readme,
    long_description_content_type="text/markdown",
    license="MIT License",
    author="Microsoft Corporation",
    author_email="askdocdb@microsoft.com",
    maintainer="Microsoft",
    maintainer_email="askdocdb@microsoft.com",
    url="https://github.com/Azure/azure-sdk-for-python",
    project_urls={
        "Repository": "https://github.com/Azure/azure-sdk-for-python",
        "Changelog": "https://github.com/Azure/azure-sdk-for-python/blob/azure-cosmos_5.0.0b1/sdk/cosmos/azure-cosmos/CHANGELOG.md",
    },
    keywords="azure, azure sdk",
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Natural Language :: English",
        "Programming Language :: Python",
        "Programming Language :: Python :: 3 :: Only",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "License :: OSI Approved :: MIT License",
    ],
    zip_safe=False,
    packages=find_packages(exclude=exclude_packages),
    package_data={
        "azure.cosmos": ["py.typed", "_rust.pyi"],
        "azure.cosmos._query_advisor": ["query_advice_rules.json"],
    },
    python_requires=">=3.10",
    install_requires=[
        "azure-core>=1.30.0",
        "typing-extensions>=4.6.0"
    ],
    extras_require={
        "aio": [
            "azure-core[aio]>=1.30.0",
        ],
    },
)
