"""Optional isolated browser check. Serve bundled assets only, with no application API."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright


class Assets(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def capture(folder):
    handler = partial(Assets, directory="UIUX")
    with ThreadingHTTPServer(("127.0.0.1",0), handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever,daemon=True).start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            browser = pw.chromium.launch(channel="msedge", headless=True)
            page = browser.new_page(viewport={"width":1500,"height":880})
            page.route("**/*",lambda route: route.continue_() if route.request.url.startswith(origin+"/") else route.abort())
            page.goto(origin+"/OrbitlabUI%20New/")
            page.set_default_timeout(6000)
            for name in ("Saturn","Moon","Mars","Venus","Mercury","Jupiter","Uranus","Neptune"):
                data = json.loads((folder/(name+".json")).read_text(encoding="utf8"))
                page.evaluate("""result=>{
                    lastResult=result;
                    renderRealRun();
                    animPlaying=false;
                    syncPlayBtn();
                }""",data)
                if not page.evaluate("is3D()"):
                    page.click('[data-view="3D"]')
                page.wait_for_function("view3d?.cameraState()?.mode==='overview'")
                timeline = page.locator('#timelineKnob').locator('..').bounding_box()
                page.mouse.click(timeline["x"]+timeline["width"]*.51,timeline["y"]+timeline["height"]/2)
                for phase in ("overview","encounter"):
                    if phase=="encounter":
                        page.click("[data-nearest]")
                    state=page.evaluate("view3d.cameraState()")
                    assert state["mode"] == ("follow" if name=="Moon" and phase=="encounter" else phase)
                    if phase=="encounter":
                        assert abs(state["t"]-data["transfer"]["elapsed"])<1e-5
                    else:
                        assert page.locator(".obMoon").inner_text()==name
                        assert page.locator(".breadcrumbs b").first.inner_text()==f"Earth → {name} flyby"
                    (folder/f"{name}-{phase}.state.json").write_text(json.dumps(state,allow_nan=False))
                page.click('[data-mode="overview"]')
            browser.close()
        finally:
            server.shutdown()


if __name__=="__main__":
    capture(Path(".runs/viewer-check"))
