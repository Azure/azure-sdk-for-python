# ESRP Release Process

Up until [this PR](https://github.com/Azure/azure-sdk-for-python/pull/29004) the azure-sdk-for-python team released packages to `PyPI` using our own PyPI account. After that PR, our releases will be handled by the central ESRP team.

This process change should not affect the release process whatsoever. There will be no change in release experience. Owners will still queue an `internal` build for their service, then approve each individual package for release as necessary.

The primary visible effect of these release changes is that these packages will be published by the `Microsoft` pypi account, _not_  `azure-sdk` account that has been used until now.

Further details on ESRP release methods is available at [docs.opensource.microsoft.com](https://docs.opensource.microsoft.com/releasing/publish-binaries/python/).

## Package Withdrawal - Yanking/Deleting

For package yank or deletion requests, directly contact the `python` team via email @ `python@microsoft.com`. Include the `package name`, the `version`, and the `reason` in the request email. There is no Python-team IcM escalation route for package withdrawal.

Yanking discourages installation of an affected release; [deprecation](https://github.com/Azure/azure-sdk-for-python/blob/main/doc/deprecation_process.md) communicates that a package should no longer be used but leaves it available to install. These package-management actions are separate from security incident response. Neither yanking nor deletion makes published content private again or undoes publication: mirrors, caches, and scanners may already have copied the files.

If a published package exposes credentials or sensitive information, prioritize revoking or rotating exposed credentials and remediating the exposure immediately. Do not wait for a yank or deletion request to be processed. File any security incident against the owning service team through that team's incident-response process, not against the Python team.
