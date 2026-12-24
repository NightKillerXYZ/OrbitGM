"""OrbitLab desktop launcher: backend + Edge WebView2 window, no browser.

Starts ``orbitlab_backend.api.app:app`` with uvicorn on a free 127.0.0.1 port
in a background thread, waits for GET /api/health, then shows the
OrbitLab New interface in its own resizable pywebview window. When the window
closes, the server is shut down.

Never prints environment variables, keys, tokens or headers.
"""
import argparse
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote


def _repo_paths():
    """(repo root, phase4_backend), absolute, derived from this file."""
    here = os.path.abspath(os.path.dirname(__file__))
    root = os.path.abspath(os.path.join(here, os.pardir))
    return root, os.path.join(root, "phase4_backend")


def ensure_repo_on_path():
    """Insert repo root + phase4_backend at the front of sys.path.

    Makes ``python scripts/desktop_app.py`` work from any working directory
    (uvicorn's thread otherwise cannot import orbitlab_backend's
    phase3_ai_interpreter dependency). Idempotent, absolute paths only.
    """
    root, backend = _repo_paths()
    # Insert backend first so the repo root ends up at position 0.
    for entry in (os.path.join(root, "simulation_engine"), backend, root):
        try:
            while entry in sys.path:
                sys.path.remove(entry)
        except Exception:
            pass
        try:
            sys.path.insert(0, entry)
        except Exception:
            pass
    return root, backend


REPO_ROOT, BACKEND_DIR = ensure_repo_on_path()

import uvicorn

APP_MODULE = "orbitlab_backend.api.app:app"
WINDOW_TITLE = "OrbitLab 2.3.1 Beta"
DESKTOP_UI_PATH = "/OrbitlabUI New/"
WINDOW_WIDTH = 1400
WINDOW_HEIGHT = 900
HEALTH_TIMEOUT_S = 30.0
PYWEBVIEW_PIP = "python -m pip install pywebview"


class DesktopExports:
    """Save only an existing run's generated artefact via a native dialog."""
    _KINDS={"oem":("CCSDS-OEM","oem"),"stk":("STK","e"),"spk":("SPK","bsp"),"report":("report","txt"),"csv":("csv","csv")}

    def __init__(self, base_url, ui_path="/OrbitlabUI Main/"):
        self._base_url=base_url
        self._ui_path=ui_path
        self._window=None

    def _storage_path(self, name):
        from pathlib import Path
        import os
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / ("OrbitLab-Beta" if name == "appearance.json" else "OrbitLab-School-Preview")
        root.mkdir(parents=True, exist_ok=True)
        return root / name

    def _read_local(self, name, expected, default):
        import json
        from pathlib import Path
        if not self._trusted_page():
            raise PermissionError("Untrusted page")
        path = self._storage_path(name)
        legacy = Path(_repo_paths()[0]) / "UIUX" / "OrbitlabUI New" / name
        source = path if path.exists() else legacy
        if not source.exists(): return default
        value = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(value, expected): raise ValueError("Invalid saved data")
        return value

    def _write_local(self, name, value, expected):
        import json, os, tempfile
        if not self._trusted_page(): raise PermissionError("Untrusted page")
        if not isinstance(value, expected): raise ValueError("Invalid saved data")
        path = self._storage_path(name)
        fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".orbitlab-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(value, out, ensure_ascii=False, allow_nan=False)
            os.replace(temp, path)
        finally:
            if os.path.exists(temp): os.unlink(temp)

    def load_appearance(self):
        return self._read_local("appearance.json", dict, {})

    def save_appearance(self, value):
        import re
        if (not isinstance(value, dict) or set(value) != {"style", "colour", "name"}
                or value["style"] not in ("satellite", "probe", "capsule")
                or not isinstance(value["colour"], str)
                or not re.fullmatch(r"#[0-9a-fA-F]{6}", value["colour"])
                or not isinstance(value["name"], str) or len(value["name"]) > 24):
            raise ValueError("Invalid appearance")
        return self._write_local("appearance.json", value, dict)

    def load_missions(self): return self._read_local("missions.json", list, None)
    def save_missions(self, items): return self._write_local("missions.json", items, list)
    def load_profile(self): return self._read_local("profile.json", dict, {})
    def save_profile(self, profile): return self._write_local("profile.json", profile, dict)

    def _bind(self, window):
        self._window=window

    def _trusted_page(self):
        from urllib.parse import urlsplit,unquote
        if not self._window: return False
        try:
            current=urlsplit(self._window.get_current_url() or "")
            base=urlsplit(self._base_url)
            path=unquote(current.path)
            return (current.scheme==base.scheme and current.netloc==base.netloc and
                    path in (self._ui_path,self._ui_path+"index.html"))
        except Exception:
            return False

    def account_control(self, action):
        if not self._trusted_page():
            return None
        from orbitlab_backend.desktop_account import session
        return session.control(action)

    def account_allowance(self):
        if not self._trusted_page():
            return None
        from orbitlab_backend.desktop_account import session
        return session.allowance()

    def account_ticket(self, text):
        if not self._trusted_page():
            return None
        from orbitlab_backend.desktop_account import session
        return session.issue(text)

    def history_control(self, action):
        if not self._trusted_page():
            return None
        from orbitlab_backend.local_history import history
        try:
            return history.control(action)
        except Exception:
            return dict(enabled=False, failed=True, items=[])

    def history_save(self, entry):
        if not self._trusted_page():
            return "unavailable"
        from orbitlab_backend.local_history import history
        try:
            return history.save(entry)
        except Exception:
            return "unavailable"

    def history_open(self, key):
        if not self._trusted_page():
            return None
        from orbitlab_backend.local_history import history
        try:
            return history.get(key)
        except Exception:
            return None

    def history_delete(self, key):
        if not self._trusted_page():
            return False
        from orbitlab_backend.local_history import history
        try:
            history.delete(key)
            return True
        except Exception:
            return False

    def diagnostic_ticket(self, original, blocked=None):
        if not self._trusted_page():
            return None
        from orbitlab_backend.diagnostics import history
        try:
            ticket = history.issue(original)
            if ticket and blocked in ("sweep_limit", "duration", "full_coast"):
                item = history.take(ticket)
                if item:
                    item[-1].data["request"] = "chat"
                    item[-1].run.update(status="blocked" if blocked == "sweep_limit" else "clarification",
                                        stage="setup", error=blocked)
                    history.finish(item)
                return None
            return ticket
        except Exception:
            history.failed = True
            return None

    def diagnostic_control(self, action):
        if not self._trusted_page():
            return None
        from orbitlab_backend.diagnostics import history
        try:
            if action in ("enable", "disable"):
                history.enable(action == "enable")
            elif action == "clear":
                history.clear()
            elif action not in ("review", "state"):
                return None
            items = history.rows() if action == "review" else []
            return dict(enabled=history.enabled, failed=history.failed, items=items)
        except Exception:
            return dict(enabled=history.enabled, failed=True, items=[])

    def diagnostic_export(self, ids):
        if not self._trusted_page():
            return "unavailable"
        from orbitlab_backend.diagnostics import history
        from pathlib import Path
        import webview
        try:
            history.export(ids)  # Validate selection before showing a Save dialog.
            target = self._window.create_file_dialog(
                webview.FileDialog.SAVE, save_filename="orbitlab-review.jsonl",
                file_types=("Selected examples (*.jsonl)",))
            if not target:
                return "cancelled"
            path = Path(target if isinstance(target, str) else target[0])
            if path.suffix.lower() != ".jsonl" or not self._trusted_page():
                return "unavailable"
            content = history.export(ids)
            with path.open("x", encoding="utf8") as out:
                out.write(content)
            return "saved"
        except FileExistsError:
            return "exists"
        except Exception:
            return "unavailable"

    def save_lab_file(self, name, content):
        import webview
        from pathlib import Path
        if not self._trusted_page() or name not in (
            "mission.json", "samples.csv", "OrbitLab_Ephemeris.e",
            "OrbitLab_Eclipse_E1.txt", "OrbitLab_Contact_C1.txt"
        ) or not isinstance(content, str):
            return "unavailable"
        ext = Path(name).suffix
        target = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename=name,
                                                 file_types=(f"Lab file (*{ext})",))
        if not target or not self._trusted_page():
            return "cancelled"
        path = Path(target[0] if isinstance(target, (list, tuple)) else target)
        if path.suffix.lower() != ext:
            return "wrong extension"
        path.write_bytes(content.encode("utf-8"))
        return "saved"

    def save_export(self, job_id, kind):
        import csv,io,uuid
        from pathlib import Path
        try:
            if not self._trusted_page() or not isinstance(job_id,str) or not isinstance(kind,str) or kind not in self._KINDS:
                return {"status":"unavailable"}
            try:
                if str(uuid.UUID(job_id))!=job_id.lower(): return {"status":"unavailable"}
            except (ValueError,AttributeError):
                return {"status":"unavailable"}
            from orbitlab_backend.api.store import store
            job=store.get(job_id)
            if not job or job.status!="success" or not isinstance(job.result,dict): return {"status":"unavailable"}
            fmt,ext=self._KINDS[kind]
            if kind=="csv":
                points=(job.result.get("trajectory") or {}).get("points") or []
                if not points: return {"status":"unavailable"}
                fields=("elapsed_secs","x_km","y_km","z_km","vx_km_s","vy_km_s","vz_km_s","altitude_km")
                output=io.StringIO(newline="");writer=csv.writer(output,lineterminator="\r\n");writer.writerow(fields)
                for point in points:
                    if not isinstance(point,dict): return {"status":"unavailable"}
                    writer.writerow([point.get(field,"") for field in fields])
                payload=output.getvalue().encode("utf-8")
            else:
                exports=job.result.get("exports") or {}
                entry=next((v for v in exports.values() if isinstance(v,dict) and ((kind=="report" and v.get("kind")=="report") or (kind!="report" and v.get("kind")=="ephemeris" and v.get("format")==fmt))),None)
                if not entry or not isinstance(entry.get("content"),str) or not entry["content"]: return {"status":"unavailable"}
                payload=entry["content"].encode("latin-1" if kind=="spk" else "utf-8")
            import webview
            target=self._window.create_file_dialog(webview.FileDialog.SAVE,save_filename="orbitlab-"+kind+"."+ext,file_types=("OrbitLab file (*."+ext+")",))
            if not target: return {"status":"cancelled"}
            if not self._trusted_page(): return {"status":"unavailable"}
            path=target[0] if isinstance(target,(list,tuple)) else target
            Path(path).write_bytes(payload)
            return {"status":"saved"}
        except Exception:
            return {"status":"error"}


def find_free_port(host="127.0.0.1"):
    """Return a currently free TCP port on the loopback interface only."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])
    finally:
        sock.close()


def fetch_health(url):
    """True when GET <url> answers HTTP 200, else False (never raises)."""
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            return int(getattr(resp, "status", 0)) == 200
    except Exception:
        return False


def wait_for_health(base_url, timeout=HEALTH_TIMEOUT_S, fetch=None,
                    clock=None, pause=None):
    """Wait until GET <base_url>/api/health answers.

    Raises TimeoutError with a clear message after ``timeout`` seconds.
    ``fetch``/``clock``/``pause`` are injectable so tests need no network.
    """
    fetch = fetch or fetch_health
    clock = clock or time.monotonic
    pause = pause or (lambda s: time.sleep(s))
    health_url = base_url.rstrip("/") + "/api/health"
    deadline = clock() + timeout
    while True:
        try:
            if fetch(health_url):
                return True
        except Exception:
            pass
        if clock() >= deadline:
            raise TimeoutError(
                "OrbitLab backend did not answer GET %s within %.0f s. "
                "Check the server log above for the startup error."
                % (health_url, timeout))
        pause(0.25)


def require_webview():
    """Import pywebview or exit 1 with the exact install command."""
    try:
        import webview
        return webview
    except ImportError:
        print("pywebview is not installed. Install the desktop extra with:",
              file=sys.stderr)
        print("    " + PYWEBVIEW_PIP, file=sys.stderr)
        raise SystemExit(1)


class Backend:
    """A background uvicorn server plus its thread."""

    def __init__(self, server, thread, errors=None):
        self.server = server
        self.thread = thread
        self._errors = errors if errors is not None else []

    def last_error(self):
        """Last server-thread failure line (class + message), else ""."""
        try:
            if self._errors:
                return str(self._errors[-1])
        except Exception:
            pass
        return ""

    def stop(self):
        """Ask the server loop to exit and wait for the thread (never raises)."""
        try:
            if self.server is not None:
                self.server.should_exit = True
        except Exception:
            pass
        try:
            if self.thread is not None:
                self.thread.join(timeout=10)
        except Exception:
            pass


def start_server(port):
    """Start uvicorn bound to 127.0.0.1 only; return a Backend."""
    config = uvicorn.Config(APP_MODULE, host="127.0.0.1", port=port,
                            log_level="warning")
    server = uvicorn.Server(config)
    errors = []

    def _run():
        try:
            server.run()
        except BaseException as exc:  # noqa: BLE001 - record, then let the thread end
            try:
                errors.append("%s: %s" % (type(exc).__name__, exc))
            except Exception:
                pass

    thread = threading.Thread(target=_run, daemon=True,
                              name="orbitlab-backend")
    thread.start()
    return Backend(server, thread, errors)


def describe_wait_failure(base_url, timeout, detail):
    """Timeout message; appends the server thread's last error line if any.

    Only the exception class name and message are included (never values,
    keys, tokens or headers).
    """
    msg = ("OrbitLab backend did not answer GET %s/api/health within %.0f s. "
           "Check the server log above for the startup error."
           % (base_url.rstrip("/"), timeout))
    if detail:
        msg += " Server thread failed: %s" % detail
    return msg


def apply_flags(args):
    """Apply CLI flags to the process environment (no values are printed)."""
    if getattr(args, "demo", False):
        os.environ["ORBITLAB_DEMO_MODE"] = "true"


def build_parser():
    parser = argparse.ArgumentParser(
        description="Run OrbitLab in its own desktop window (no browser).")
    parser.add_argument("--demo", action="store_true",
                        help="set ORBITLAB_DEMO_MODE=true before starting")
    parser.add_argument("--port", type=int, default=0,
                        help="local port to bind (default 0 = pick a free one)")
    return parser


def preview_bounds():
    x = y = None
    width, height = WINDOW_WIDTH, WINDOW_HEIGHT
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        user = ctypes.windll.user32
        area = wintypes.RECT()
        # WinForms scales logical sizes to the monitor DPI when creating the window.
        context = getattr(user, 'SetThreadDpiAwarenessContext', None)
        if context:
            context.restype = ctypes.c_void_p
        previous = context(ctypes.c_void_p(-1)) if context else None
        try:
            if user.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0):
                width = min(width, area.right - area.left - 32)
                height = min(height, area.bottom - area.top - 32)
                x = area.left + (area.right - area.left - width) // 2
                y = area.top + (area.bottom - area.top - height) // 2
        finally:
            if previous:
                context(ctypes.c_void_p(previous))
    return width, height, x, y



def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.port < 0 or args.port > 65535:
        parser.error("--port must be between 0 and 65535")
    apply_flags(args)
    # Both the private/source and portable launchers use this entry point.
    # Populate the optional viewer assets from the same local GMAT install.
    try:
        from orbitlab_backend.config import get_settings, resolve_gmat_console_path
        from scripts.prepare_portable_assets import prepare_assets
        console = resolve_gmat_console_path(get_settings().GMAT_PATH)
        ready = prepare_assets(console)
        if "earth.jpg" not in ready:
            print("Earth texture unavailable; 3D will use the fallback globe.")
    except Exception:
        print("Optional viewer assets unavailable; using fallback rendering.")
    webview = require_webview()
    port = args.port if args.port else find_free_port()
    base_url = "http://127.0.0.1:%d" % port
    print("Starting OrbitLab backend on %s ..." % base_url)
    backend = start_server(port)
    try:
        wait_for_health(base_url, HEALTH_TIMEOUT_S)
    except TimeoutError as exc:
        detail = backend.last_error()
        backend.stop()
        print(describe_wait_failure(base_url, HEALTH_TIMEOUT_S, detail),
              file=sys.stderr)
        return 1
    print("Backend is up. Opening the OrbitLab window ...")
    try:
        from orbitlab_backend.diagnostics import history
        if history.path.exists():
            try:
                with history.database():
                    pass  # Remove expired examples even when collection stays off.
            except Exception:
                history.failed = True
        api=DesktopExports(base_url, ui_path=DESKTOP_UI_PATH)
        width, height, x, y = preview_bounds()
        window=webview.create_window(WINDOW_TITLE, base_url + quote(DESKTOP_UI_PATH) + "?orbitlab_desktop=1",
                              width=width, height=height, x=x, y=y,
                              resizable=True, js_api=api)
        api._bind(window)
        webview.start()
    finally:
        backend.stop()
    print("OrbitLab window closed. Backend stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
