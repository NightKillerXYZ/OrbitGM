# OrbitLab (OrbitGM)

🌐 **Official website:** [orbitgm.onrender.com](https://orbitgm.onrender.com/)

OrbitLab is an independent educational orbital-mechanics desktop application powered by NASA's General Mission Analysis Tool (GMAT). It lets students describe orbital experiments in ordinary language, explore real GMAT results and inspect the underlying simulation. OrbitLab is not affiliated with NASA and is not intended for flight operations.

## Download for Windows

[Download OrbitLab 2.3.1 Beta (portable Windows x64 ZIP)](https://github.com/NightKillerXYZ/OrbitGM/releases/tag/v2.3.1-beta-portable).

The currently published portable preview bundles Python and GMAT and runs local experiments without a paid inference account. It predates the latest source changes below. The portable archive is not a signed Windows installer; Windows Smart App Control may block the downloaded command launcher. Keep device security enabled. A trusted-signed distribution is planned.

## What's new in the source

- Interactive 2D and 3D visualisations, improved camera framing and labelled spacecraft and destination views for reviewed flybys.
- Real GMAT simulation, editable Prompt Builder, guided examples, mission templates, telemetry, and data export.
- Optional on-device experiment history: reopen saved answers without rerunning interpretation or GMAT. History is off by default and is not uploaded.
- Browser-based account sign-in using Clerk. Sign-in is optional for local experiments. The hosted interpreter is disabled by default; with an authorised, correctly configured gateway, verified accounts have a default allowance of 50 hosted interpretations per week. Local experiments and History reopens use no hosted credits.

## Run the source preview on Windows

1. Install Python 3.13, Microsoft Edge WebView2 and GMAT R2026a from their official distributions.
2. In the repository folder, run `py -3.13 -m venv .venv`.
3. Run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
4. Set `GMAT_PATH` to the absolute path of GMAT's `bin\GmatConsole.exe`, or place the GMAT distribution under `tools/gmat`.
5. Launch the source preview with `.\Start-OrbitLab.cmd` in PowerShell if your device permits it.

The local deterministic preview uses real GMAT simulations. No hosted-model key or paid compute is required. See [Desktop accounts](DESKTOP-ACCOUNTS.md) for developer configuration and [Local history](DIAGNOSTICS.md) for privacy and retention details.

## Beta limitations

Earth-origin flybys use reviewed departure dates and a 400 km parking orbit; arbitrary custom transfers, orbital capture and landing are not supported in the Beta chat workflow. Above-surface low-altitude coasts may be explored with warnings about physical limitations. Learn, Physics and Understanding are planned features. Review simulation assumptions and generated scripts before relying on results.

## Privacy and code signing policy

- [Privacy policy](https://orbitgm.onrender.com/privacy.html): local history, optional hosted interpretation and sign-in.
- [Code signing policy](https://orbitgm.onrender.com/code-signing.html): the currently published ZIP is unsigned; the SignPath Foundation application and signing are pending. Do not disable Windows security to install the beta.

## Licence

The original OrbitLab desktop source code in this repository is licensed under the [Apache License, Version 2.0](LICENSE). Separately licensed third-party components and assets retain their respective licences and notices; this licence does not grant rights to third-party materials beyond those permitted by their original licences. Private model weights, adapters, datasets, credentials, and hosted service configuration are not included or licensed by this repository.

## Third-party assets and release information

Planet textures are optional local assets. See the texture credits and use fallback rendering where asset rights are not established. GMAT binaries are not included in this repository; consult the original GMAT distribution and its notices. The vendored Three.js licence is included.

The repository excludes private model credentials, training/evaluation datasets, model adapters, notebooks, local environments, run output, and private hosting configuration. The hosted AI service and its private model are not part of the public release.
