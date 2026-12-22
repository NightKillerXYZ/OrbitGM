# Planet texture credits

These files were copied byte for byte (no resize, no recompression) from the
installed NASA GMAT's `data/graphics/texture` folder
(GMAT, Apache 2.0, https://github.com/nasa/GMAT). No licence or readme file
sits next to the textures in that folder, so no further licence terms are
recorded here beyond GMAT's own Apache 2.0 licence.

| In this folder | Original GMAT file name | Author credit (from the original file name) | Size |
|---|---|---|---|
| `earth.jpg` | `ModifiedBlueMarble.jpg` | not named in the file name (Blue Marble source) | 2319.9 KB |
| `moon.jpg` | `Moon_HermesCelestiaMotherlode.jpg` | Hermes, Celestia Motherlode contributors | 234.1 KB |
| `mars.jpg` | `Mars_JPLCaltechUSGS.jpg` | JPL/Caltech, USGS | 794.8 KB |
| `venus.jpg` | `Venus_BjornJonsson.jpg` | Bjorn Jonsson | 57.9 KB |
| `jupiter.jpg` | `Jupiter_HermesCelestiaMotherlode.jpg` | Hermes, Celestia Motherlode contributors | 406.8 KB |
| `sun.jpg` | `Sun.jpg` | not named in the file name | 26.3 KB |
| `neptune.jpg` | `Neptune_BjornJonsson.jpg` | Bjorn Jonsson (via GMAT) | 77.0 KB |
| `saturn.jpg` | `Saturn_gradiusCelestiaMotherlode.jpg` | gradius, via Celestia Motherlode (via GMAT) | 48.7 KB |
| `mercury.jpg` | built from `Mercury_JPLCaltech.jpg` (JPL/Caltech, Mariner 10, via GMAT) | JPL/Caltech (real photo regions only; blank Mariner gaps excluded, see below) | 365.6 KB |

Total: 4435075 bytes (~4.2 MB).

`mercury.jpg` is NOT the vendored file: `Mercury_JPLCaltech.jpg`
(405.5 KB) is half blank (right half flat white, mean 216 vs 131 left).
The shipped file was built offline from that source's valid photographic
regions only (left ~47% + right-edge strip; measured per-block variance):
mirror-tiled clean 360-px band for a seamless wrap, low-frequency albedo
variation + fine grain against visible repetition, polar blend, neutral
grey tone. Procedural fallback (`mercuryPixel`) remains if it ever fails
to load.
