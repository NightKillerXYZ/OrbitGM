# OrbitLab (OrbitGM)

🌐 **Official website:** [orbitgm.onrender.com](https://orbitgm.onrender.com/)

OrbitLab is an independent educational orbital-mechanics desktop application powered by NASA's General Mission Analysis Tool (GMAT).

Version 2.3.1 Beta supports guided orbital experiments, interactive 2D and 3D visualisations, data export and verified Earth-origin flyby presets. OrbitLab is not affiliated with NASA and is not intended for flight operations.

## Run the source preview on Windows

1. Install Python 3.13, Microsoft Edge WebView2 and GMAT R2026a from their official distributions.
2. Run `py -3.13 -m venv .venv`.
3. Run `.venv\Scripts\python.exe -m pip install -r requirements.txt`.
4. Set `GMAT_PATH` to the absolute path of GMAT's `bin\GmatConsole.exe`, or place the GMAT distribution under `tools/gmat`.
5. Run `Start-OrbitLab.cmd`.

The source preview runs a local deterministic demo with real GMAT simulations. No hosted-model key or paid compute is required.

## Beta limitations

The hosted AI interpreter and self-contained installer are not yet available in the source preview. Custom interplanetary transfers, orbital capture and landing are not supported by the Beta chat workflow. Learn, Physics and Understanding are planned features.

## Third-party assets

Planet textures are optional local assets. See the texture credits and use fallback rendering where asset rights are not established. GMAT binaries are not included in this repository. The vendored Three.js licence is included.

## Release information

This repository excludes private model credentials, training and evaluation datasets, notebooks, local environments, run output and development-only folders.

A packaged Windows release will be published separately once verified.
