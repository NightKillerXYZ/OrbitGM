"""Prepare optional viewer assets from the installed or bundled GMAT distribution.

Copied locally, not downloaded or committed. See the original distribution
README and the per-file credits bundled with the UI.
"""
from pathlib import Path
import shutil
import os
import tempfile

TEXTURES = {
    "earth.jpg": "ModifiedBlueMarble.jpg",
    "moon.jpg": "Moon_HermesCelestiaMotherlode.jpg",
    "mars.jpg": "Mars_JPLCaltechUSGS.jpg",
    "venus.jpg": "Venus_BjornJonsson.jpg",
    "jupiter.jpg": "Jupiter_HermesCelestiaMotherlode.jpg",
    "sun.jpg": "Sun.jpg",
    "neptune.jpg": "Neptune_BjornJonsson.jpg",
    "saturn.jpg": "Saturn_gradiusCelestiaMotherlode.jpg",
}

def prepare_assets(gmat_console=None, root=None):
    root=Path(root) if root else Path(__file__).resolve().parents[1]
    console=Path(gmat_console) if gmat_console else root/"tools"/"gmat"/"bin"/"GmatConsole.exe"
    graphics=console.expanduser().resolve().parent.parent/"data"/"graphics"
    assets=root/"UIUX"/"OrbitlabUI New"/"assets"
    pairs=[(graphics/"texture"/source,assets/"textures"/target) for target,source in TEXTURES.items()]
    pairs.append((graphics/"models"/"DefaultSC.3ds",assets/"models"/"spacecraft.3ds"))
    ready=[]
    for src,dst in pairs:
        if dst.is_file() and dst.stat().st_size:
            ready.append(dst.name)
            continue
        if not src.is_file():
            continue
        tmp=None
        try:
            dst.parent.mkdir(parents=True,exist_ok=True)
            fd,temp=tempfile.mkstemp(prefix=".orbitlab-asset-",dir=dst.parent)
            os.close(fd)
            tmp=Path(temp)
            shutil.copy2(src,tmp)
            os.replace(tmp,dst)
            ready.append(dst.name)
        except OSError:
            # Assets are optional. An unwritable installation retains the fallback.
            pass
        finally:
            if tmp is not None and tmp.exists():
                tmp.unlink(missing_ok=True)
    return ready

if __name__=="__main__":
    print("Local viewer assets ready:",", ".join(prepare_assets(os.getenv("GMAT_PATH"))))
