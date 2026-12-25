# Windows MSIX build (unsigned preparation)

This is an unsigned local-preview build for preparation of a potential SignPath Foundation application; it is not a signed, public or approved release. It uses public source and dependencies, and explicitly disables hosted AI credentials. The test publisher identity must be replaced with the signing provider's exact approved certificate subject before the first official release. Do not distribute the unsigned MSIX as a trusted installer.

The local PowerShell build script requires CPython 3.13.5 x64, Windows SDK (MakeAppx), a pinned GMAT R2026a Windows zip from the official distribution, and the checked-in dependency version list. GitHub Actions is manually dispatched on a standard GitHub-hosted Windows runner, using a clean source checkout and a fresh dependency installation. It produces an unsigned MSIX and SHA-256 file as an Actions artifact. No signing key, account token, model data, or publishing step is included.

To reproduce locally using a verified Python runtime and the official GMAT ZIP:

    .\packaging\Build-WindowsMsix.ps1 -PythonHome <python-directory> -GmatZip <gmat-win-R2026a.zip>

The optional UsePreparedRuntime switch is for locally validating an already-prepared runtime only, not for CI provenance. The workflow does not use it.

Before applying: confirm upstream binary redistribution and image rights, publish a privacy policy and pending code signing policy, verify actual project reputation and GitHub-hosted build provenance, and obtain Foundation approval. The project must meet https://signpath.org/terms. No attribution claiming SignPath already provides signatures may appear until accepted.
