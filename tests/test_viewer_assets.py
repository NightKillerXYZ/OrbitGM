import tempfile
import unittest
from pathlib import Path
from scripts.prepare_portable_assets import prepare_assets, TEXTURES
class ViewerAssetTests(unittest.TestCase):
    def test_explicit_gmat_path_copies_and_preserves_local_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/"app"
            gmat=Path(temp)/"gmat with spaces"
            tex=gmat/"data"/"graphics"/"texture"
            tex.mkdir(parents=True)
            console=gmat/"bin"/"GmatConsole.exe"
            (tex/TEXTURES["earth.jpg"]).write_bytes(b"original texture")
            (tex/TEXTURES["mars.jpg"]).write_bytes(b"mars texture")
            self.assertEqual(set(prepare_assets(console,root)),{"earth.jpg","mars.jpg"})
            earth=root/"UIUX"/"OrbitlabUI New"/"assets"/"textures"/"earth.jpg"
            self.assertEqual(earth.read_bytes(),b"original texture")
            earth.write_bytes(b"custom local image")
            prepare_assets(console,root)
            self.assertEqual(earth.read_bytes(),b"custom local image")
