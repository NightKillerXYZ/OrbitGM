# Reviewed flyby viewer checks

Launch Start-OrbitLab.cmd with the installed GMAT console on Windows. Use Chat to send

> Simulate an Earth-to-Saturn flyby departing 2028-07-10 with a 500 kg spacecraft from a 400 km Earth parking orbit.

Select 3D and scrub the timeline. Overview shows the Earth, Sun, moving destination and spacecraft. Closest approach pauses at the verified minimum. In the planetary close-up the line shows spacecraft position minus the simultaneous target position at each report time, translated to the target's current location. Follow places the camera aboard the spacecraft. Perspective also offers Chase and fixed viewpoints. Returning to Overview preserves time. Lunar closest approach retains the existing onboard view.

## Data contract

The reviewed GMAT Track report uses elapsed seconds followed by four six-component states in km and km/s. The columns are spacecraft and destination in CruiseFrame, spacecraft in TargetFrame, and a companion state in CruiseFrame. Both frames use MJ2000Eq axes. For a planetary flyby the origin is the Sun and the companion is Earth. For the Moon the origin is Earth and the companion is the Sun. No generic report parser guesses body identity from repeated column suffixes. The 2022 lunar example keeps its own paired Earth-centred report.

The overview uses a single display rotation. Interpolation between samples uses cubic Hermite positions and velocities. At the verified minimum the clock uses the verifier's UTC conversion. Markers are enlarged. The XY projection can overlap the disc even when a spacecraft passes above it. The numerical range uses all three dimensions. The 2D disc and trajectory use the same km scale.

For gas and ice giants the target is the system barycentre. The verification step separately checks the planet centre. Textures, ring appearance, spin phase and brightness are illustrative. Lighting uses the reported Sun direction when available, with fill light for legibility. Ordinary single-body orbits without solar telemetry retain studio lighting. The point-mass model excludes ring interactions, terrain, collision with moons, capture burns and fuel limits.

## Reproduce locally

Use the release environment with its requirements installed, Node, GMAT R2026a, and optionally Playwright with Microsoft Edge for the last two checks. From the checkout root in PowerShell, set GMAT_PATH to the absolute path to GmatConsole.exe, then run

```powershell
$env:ORBITLAB_DEMO_MODE = 'true'
$env:ORBITLAB_PRIVATE_PATCH = '0'
$env:ORBITLAB_MINISTRAL_CANARY = '0'
$env:ORBITLAB_VIEWER_EVIDENCE = '1'
.venv/Scripts/python.exe -B -m unittest discover -s tests -v
uv run --offline --no-project --with playwright python -B tests/capture_viewer.py
.venv/Scripts/python.exe -B tests/check_viewer_projection.py
```

The integration test runs eight fresh local transfers and compares the JavaScript interpolation to independent SciPy splines of the numeric GMAT reports. Setting ORBITLAB_VIEWER_EVIDENCE saves only synthetic cases under ignored .runs/viewer-check. The browser test serves the bundled UI on loopback in a temporary browser profile and replays those files. It checks 16 views. The final check applies the camera matrices and frame rotation independently to the raw interpolated coordinates. It checks normalized device coordinates before rasterization. It does not measure individual pixels or establish physical accuracy beyond the source ephemerides.
