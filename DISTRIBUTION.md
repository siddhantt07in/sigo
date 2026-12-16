# PyPI distribution

SIGO currently supports installation from source. Do not claim PyPI availability until the project and version are visible on PyPI.

## Maintainer setup

Confirm that the distribution name `sigo` is available or that you own its PyPI project. A missing search result does not guarantee availability. Do not publish under a name owned by another project.

For a new project, sign into PyPI and configure a pending trusted publisher at https://pypi.org/manage/account/publishing/. For an existing owned project configure its trusted publisher in project settings.

- Project name: sigo
- Owner: siddhantt07in
- Repository: sigo
- Workflow filename: publish-pypi.yml
- Environment: pypi

Configure the GitHub `pypi` environment with main-branch deployment restrictions and required approval if supported. Do not store PyPI passwords or permanent tokens in the repository.

After reviewing and merging the workflow, run it on main with an existing verified release tag and publication unchecked. Review the build, metadata checks and installed CLI smoke tests. Only enable publication once ownership/name availability, release provenance, and publisher configuration are verified. The publishing job is isolated from the build and uses a short-lived identity token.

After a successful publish, verify the public project links and install the precise version in a clean environment. Keep GitHub source-install instructions until this succeeds.

Official documentation: https://docs.pypi.org/trusted-publishers/
