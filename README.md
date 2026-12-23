# OrbitLab (OrbitGM)
🌐 **Official website:** [OrbitLab](https://orbitgm.onrender.com/)
OrbitLab is an independent educational orbital-mechanics desktop application, powered by NASA's General Mission Analysis Tool (GMAT). The 2.3.1 Beta source supports guided orbital experiments, interactive views, data export and reviewed Earth-origin flyby presets. It is not intended for flight operations and is not affiliated with NASA.

## Run the source preview on Windows
1. Install Python 3.13, Microsoft Edge WebView2, and GMAT R2026a from its official distribution.
2. In this folder, run `py -3.13 -m venv .venv` then ` .venv\Scripts\python.exe -m pip install -r requirements.txt`.
3. Set `GMAT_PATH` to the absolute path of GMAT's `bin\GmatConsole.exe` (or place the GMAT distribution under `tools/gmat`).
4. Run `Start-OrbitLab.cmd`. This launches the local deterministic demo and real GMAT; no hosted-model key or paid compute is required.

The hosted AI interpreter and official self-contained installer are not yet connected to this source preview. Complex custom interplanetary transfers, capture and landing are not supported by the Beta chat workflow. Learn, Physics and Understanding are planned.

Planet textures are optional local assets. See the texture credits and use the fallback rendering when the original asset rights are not established. GMAT's binary distribution is not committed to the source repository; consult the original GMAT distribution and its notices. The vendored Three.js licence is included.

This repository excludes private model credentials, training/evaluation datasets, notebooks, local environments, run output and development-only folders. A packaged Windows release will be issued separately when verified.
