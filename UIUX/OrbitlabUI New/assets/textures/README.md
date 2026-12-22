# Planet textures for the 3D orbit view

`view3d.js` reads one optional file per central body, relative to
`UIUX/OrbitlabUI Main/`:

- `assets/textures/earth.jpg`
- `assets/textures/moon.jpg`
- `assets/textures/mars.jpg`
- `assets/textures/venus.jpg`
- `assets/textures/jupiter.jpg`
- `assets/textures/sun.jpg`
- `assets/textures/neptune.jpg`
- `assets/textures/saturn.jpg`
- `assets/textures/mercury.jpg` (built from real Mariner-10 regions of the
  vendored file; see below)

Rules: files must be equirectangular (2:1) JPGs; when a file is missing the
view falls back to a plain shaded sphere in the body's colour — or to a
procedural canvas texture where one exists (Uranus) — and keeps working:
a missing texture never throws. The eight GMAT-copied files plus the
built `mercury.jpg` are now included in the repo; per-file provenance is
in `CREDITS.md`. Uranus has no usable vendored texture (the GMAT file is a
flat solid blue), so Uranus renders procedurally instead (see `view3d.js`
`uranusGlobePixel`).

GMAT ships usable equirectangular textures with author credits in the file
names; suggested sources (credit the authors when you copy them):

- Earth: `earth.jpg` — JPL/Caltech (Blue Marble).
- Moon: `moon.jpg` — Bjorn Jonsson / Celestia Motherlode.
- Mars: `mars.jpg` — JPL/Caltech.
- Mercury: built from real Mariner-10 regions of the GMAT file (blank gaps
  excluded); do not replace it with the raw half-blank vendored file. The
  procedural `mercuryPixel` in `view3d.js` remains the fallback.
- Venus/Jupiter/Sun/Neptune/Saturn: matching `*.jpg` from the GMAT texture set or
  Celestia Motherlode (keep the original author credit).

Do not commit large binary textures without checking their licence first.
