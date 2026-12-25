import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import desktop_app as d
import webview
assert Path(os.environ["GMAT_PATH"]).is_file()
port=d.find_free_port()
backend=d.start_server(port)
try:
    d.wait_for_health("http://127.0.0.1:"+str(port),30)
finally:
    backend.stop()