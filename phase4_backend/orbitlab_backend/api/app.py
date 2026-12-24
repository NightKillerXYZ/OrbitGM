"""FastAPI app for OrbitLab backend."""
from __future__ import annotations
import asyncio, logging, time, subprocess
from pathlib import Path
from typing import Dict, Any, Optional
from orbitlab_backend import diagnostics as diag
from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect, BackgroundTasks, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from orbitlab_backend.config import get_settings, resolve_gmat_gui_path
from orbitlab_backend.orchestrator.pipeline import Pipeline
from orbitlab_backend.orchestrator.errors import NeedsClarification, PipelineError
from orbitlab_backend.api.store import store

def _find_uiux_dir() -> Path | None:
    here = Path(__file__).resolve()
    for base in [here.parent.parent.parent.parent, Path.cwd(), Path.cwd() / "phase4_backend"]:
        cand = base / "UIUX"
        if cand.is_dir():
            return cand
    return None
from orbitlab_backend.api.run_cleanup import get_run_root, cleanup_old_run_dirs

logger=logging.getLogger("orbitlab.api")

def _is_local_request(request) -> bool:
    """True only for same-PC callers. Never trust client-supplied addresses."""
    try:
        client = getattr(request, "client", None)
        host = getattr(client, "host", "") if client is not None else ""
        return host in ("127.0.0.1", "::1")
    except Exception:
        return False

def resolve_gmat_gui() -> Optional[str]:
    """GUI path for "Open in GMAT": explicit setting wins, else GMAT.exe next
    to the resolved console (bundled folder included), if that file exists."""
    try:
        s = get_settings()
        return resolve_gmat_gui_path(getattr(s, "ORBITLAB_GMAT_GUI_PATH", None),
                                     getattr(s, "GMAT_PATH", None))
    except Exception:
        return None

def _open_gmat_feature_enabled() -> bool:
    """The UI button appears only when the flag is on AND GMAT.exe resolves."""
    try:
        s = get_settings()
        if not bool(getattr(s, "ORBITLAB_ALLOW_OPEN_GMAT", False)):
            return False
        gui = resolve_gmat_gui()
        return bool(gui) and Path(gui).is_file()
    except Exception:
        return False

class CreateExpRequest(BaseModel):
    text: str

def create_app() -> FastAPI:
    settings=get_settings()
    app=FastAPI(title="OrbitLab Backend", version="2.3.1")
    from .student import router
    app.include_router(router)
    from .school import router as school_router
    app.include_router(school_router)
    try:
        _root = get_run_root(getattr(settings, 'ORBITLAB_RUN_DIR', None))
        _n = cleanup_old_run_dirs(_root, getattr(settings, 'ORBITLAB_RUN_RETENTION_HOURS', 24.0))
        logger.info(f"run cleanup at startup: removed {_n} old dirs")
    except Exception as _e:
        logger.warning(f"run cleanup at startup skipped: {_e}")
    # CORS
    origins=settings.cors_origins_list()
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

    @app.get("/api/health")
    async def health():
        try:
            from orbitlab_backend.frontstep.demo import demo_enabled
            if demo_enabled():
                out = {"status": "ok", "mode": "demo"}
            else:
                out = {"status": "ok"}
        except Exception:
            out = {"status": "ok"}
        try:
            if _open_gmat_feature_enabled():
                out["openInGmat"] = True
        except Exception:
            pass
        return out

    @app.post("/api/experiments", dependencies=[Depends(diag.observe)])
    async def create_experiment(req: CreateExpRequest, background_tasks: BackgroundTasks, request: Request):
        if not req.text or not req.text.strip():
            raise HTTPException(422, "text must be a non-empty string")
        interpreter = None
        ticket = request.headers.get("X-OrbitLab-Hosted")
        if ticket is not None:
            from orbitlab_backend.desktop_account import session
            interpreter = session.consume(ticket, req.text) if _is_local_request(request) else None
            if interpreter is None:
                raise HTTPException(401, "Hosted session expired. Sign in again or use local mode.")
        job=store.create(req.text)
        job.status="running"
        # log stage timings without secrets
        logger.info(f"created job {job.id}")
        # run pipeline as background task
        background_tasks.add_task(run_job, job.id, req.text, interpreter)
        return {"id": job.id}

    @app.get("/api/experiments/{jid}")
    async def get_experiment(jid: str):
        job=store.get(jid)
        if not job:
            raise HTTPException(404, "job not found")
        resp={"id": job.id, "status": job.status, "events": job.events}
        if job.result:
            resp["result"]=job.result
        if job.error:
            resp["error"]=job.error
        return resp

    @app.get("/api/experiments/{jid}/script", include_in_schema=False)
    async def experiment_script(jid: str):
        # jid is validated against known runs; the filesystem path is built
        # only from the server-side job id plus a fixed file name, so client
        # text can never become a path.
        if not isinstance(jid, str) or not jid or "/" in jid or "\\" in jid or ".." in jid:
            raise HTTPException(404, "script not found")
        job=store.get(jid)
        if not job:
            raise HTTPException(404, "script not found")
        try:
            _path=get_run_root(getattr(settings, 'ORBITLAB_RUN_DIR', None)) / job.id / "experiment.script"
        except Exception:
            raise HTTPException(404, "script not found")
        if not _path.is_file():
            raise HTTPException(404, "script not found")
        return PlainTextResponse(_path.read_text(encoding="utf-8"), media_type="text/plain; charset=utf-8")

    @app.get("/api/experiments/{jid}/export/{kind}")
    async def experiment_export(jid: str, kind: str):
        # Serves files GMAT already produced for this run (ephemeris/report
        # contents collected by the pipeline). The id is validated against
        # known runs and the kind against a fixed whitelist, so the client
        # can never supply a path. Binary SPK travels latin-1 round-trip.
        if not isinstance(jid, str) or not jid or "/" in jid or "\\" in jid or ".." in jid:
            raise HTTPException(404, "export not found")
        job = store.get(jid)
        if not job or not isinstance(getattr(job, "result", None), dict):
            raise HTTPException(404, "export not found")
        exports = job.result.get("exports") or {}
        want = (kind or "").lower()
        if want in ("oem", "ccsds", "ccsds-oem"):
            keys = [k for k, v in exports.items()
                    if isinstance(v, dict) and v.get("format") == "CCSDS-OEM"]
            media, ext = "text/plain; charset=utf-8", "oem"
        elif want in ("stk", "stkeph"):
            keys = [k for k, v in exports.items()
                    if isinstance(v, dict) and v.get("format") == "STK"]
            media, ext = "text/plain; charset=utf-8", "e"
        elif want == "spk":
            keys = [k for k, v in exports.items()
                    if isinstance(v, dict) and v.get("format") == "SPK"]
            media, ext = "application/octet-stream", "bsp"
        elif want == "report":
            keys = [k for k, v in exports.items()
                    if isinstance(v, dict) and v.get("kind") == "report"]
            media, ext = "text/plain; charset=utf-8", "txt"
        else:
            raise HTTPException(404, "export not found")
        if not keys:
            raise HTTPException(404, "export not found")
        entry = exports[keys[0]]
        content = entry.get("content", "")
        if want == "spk":
            from fastapi.responses import Response
            return Response(content.encode("latin-1"),
                            media_type=media,
                            headers={"Content-Disposition":
                                     f"attachment; filename=orbitlab-{jid}.{ext}"})
        return PlainTextResponse(content, media_type=media,
                                 headers={"Content-Disposition":
                                          f"attachment; filename=orbitlab-{jid}.{ext}"})

    @app.post("/api/sweeps", dependencies=[Depends(diag.observe)])
    async def create_sweep(req: dict, background_tasks: BackgroundTasks):
        # {text? | experiment?, parameter, values[] | start/stop/step}.
        # Sequential background runs with progress; at most 10 values.
        from orbitlab_backend.orchestrator.sweeps import (
            SWEEP_PARAMETERS,
            apply_sweep_to_extracted,
            extracted_from_experiment,
            summarize_result,
            sweep_values_from,
        )
        import uuid as _uuid
        if not isinstance(req, dict):
            raise HTTPException(422, "sweep needs a JSON object")
        parameter = req.get("parameter")
        if parameter not in SWEEP_PARAMETERS:
            raise HTTPException(
                422, f"unknown sweep parameter {parameter!r}: use one of {', '.join(SWEEP_PARAMETERS)}")
        try:
            values = sweep_values_from(req)
        except ValueError as e:
            raise HTTPException(422, str(e))
        base_text = req.get("text")
        base_exp = req.get("experiment")
        base_raw = None
        base_body = "Earth"
        if isinstance(base_exp, dict):
            try:
                base_raw = extracted_from_experiment(base_exp)
                base_body = base_exp.get("centralBody", "Earth")
            except Exception as e:
                logger.warning("sweep base experiment unusable")
                raise HTTPException(422, "The base run could not be reused: it is missing orbit details. Run the base mission first, then sweep.")
        elif isinstance(base_text, str) and base_text.strip():
            pass
        else:
            raise HTTPException(422, "sweep needs a base text or a base experiment")
        sid = _uuid.uuid4().hex
        sweep_store[sid] = {"id": sid, "status": "running", "parameter": parameter,
                            "values": values, "done": 0, "total": len(values),
                            "rows": [], "error": None, "compare": None}
        background_tasks.add_task(run_sweep, sid, base_text, base_raw, base_body,
                                  parameter, values)
        return {"id": sid}

    @app.get("/api/sweeps/{sid}")
    async def get_sweep(sid: str):
        rec = sweep_store.get(sid)
        if not rec:
            raise HTTPException(404, "sweep not found")
        return rec

    @app.post("/api/followups", dependencies=[Depends(diag.observe)])
    async def create_followup(req: dict, background_tasks: BackgroundTasks):
        # {parentExperiment, text}: patch ONLY the stated fields of the
        # parent front step (deterministic regex first, else extractor patch
        # mode), then run the normal pipeline. Returns the run plus a
        # changed-fields side-by-side view against the parent experiment.
        from orbitlab_backend.frontstep.extractor import (
            FrontStepExtractor,
            parse_followup_patches,
        )
        from orbitlab_backend.orchestrator.sweeps import extracted_from_experiment
        import uuid as _uuid
        if not isinstance(req, dict):
            raise HTTPException(422, "follow-up needs a JSON object")
        parent = req.get("parentExperiment")
        text = req.get("text")
        if not isinstance(parent, dict):
            raise HTTPException(422, "follow-up needs a parentExperiment object")
        if not isinstance(text, str) or not text.strip():
            raise HTTPException(422, "follow-up needs a text message")
        try:
            from orbitlab_core.ast.validation import get_body_constants as _gbc2
            _radius, _mu = _gbc2(parent.get("centralBody", "Earth"))
        except Exception:
            _radius, _mu = 6378.1363, 398600.4415
        try:
            base_raw = extracted_from_experiment(parent)
        except Exception as e:
            logger.warning("followup parent experiment unusable")
            raise HTTPException(422, "The previous run cannot be patched: it is missing details. Send the full request again.")
        patched, changed, notes, matched = parse_followup_patches(text, base_raw, _radius)
        if not matched:
            ext = FrontStepExtractor()
            patched2 = ext.extract_patch(base_raw, text)
            if isinstance(patched2, dict) and patched2:
                patched = patched2
                notes = notes + ["followup: extractor patch mode applied."]
                matched = True
        if not matched:
            raise HTTPException(
                422, "follow-up not understood as a change (no field matched): "
                     "rephrase with an explicit field and value, or send a full request")
        fid = _uuid.uuid4().hex
        followup_store[fid] = {"id": fid, "status": "running",
                               "parentExperimentName": parent.get("experimentName"),
                               "text": text, "changed": changed, "notes": notes,
                               "result": None, "error": None}
        background_tasks.add_task(run_followup, fid, patched)
        return {"id": fid}

    @app.get("/api/followups/{fid}")
    async def get_followup(fid: str):
        rec = followup_store.get(fid)
        if not rec:
            raise HTTPException(404, "follow-up not found")
        return rec

    @app.post("/api/experiments/{jid}/open-in-gmat", include_in_schema=False)
    async def open_in_gmat(jid: str, request: Request):
        # Local-only convenience launcher. The id is validated against known
        # runs and the script path comes from the run folder; the client can
        # never supply a path or a command.
        if not bool(getattr(settings, 'ORBITLAB_ALLOW_OPEN_GMAT', False)):
            raise HTTPException(403, "opening in GMAT is disabled")
        if not _is_local_request(request):
            raise HTTPException(403, "opening in GMAT is allowed only from this PC")
        if not isinstance(jid, str) or not jid or "/" in jid or "\\" in jid or ".." in jid:
            raise HTTPException(404, "run not found")
        job=store.get(jid)
        if not job:
            raise HTTPException(404, "run not found")
        _path=get_run_root(getattr(settings, 'ORBITLAB_RUN_DIR', None)) / job.id / "experiment.script"
        if not _path.is_file():
            raise HTTPException(404, "script not found")
        gui=resolve_gmat_gui()
        if not gui or not Path(gui).is_file():
            raise HTTPException(500, "GMAT.exe not found: set ORBITLAB_GMAT_GUI_PATH or install GMAT next to GMAT_PATH")
        try:
            subprocess.Popen([gui, "--run", str(_path)])
        except Exception as e:
            raise HTTPException(500, "could not start GMAT: %s" % str(e)[:200])
        return {"status": "started"}

    @app.websocket("/ws/experiments/{jid}")
    async def ws_experiments(ws: WebSocket, jid: str):
        await ws.accept()
        job=store.get(jid)
        if not job:
            await ws.close(code=4404)
            return
        q=store.subscribe(jid)
        # send existing events first
        for ev in job.events:
            await ws.send_json(ev)
        # if already finished, send final and close
        if job.status in ("success","failed"):
            if job.result:
                await ws.send_json({"type":"final","result":job.result})
            elif job.error:
                await ws.send_json({"type":"final","error":job.error})
            await ws.close()
            store.unsubscribe(jid,q)
            return
        try:
            while True:
                try:
                    event=await asyncio.wait_for(q.get(), timeout=60)
                    await ws.send_json(event)
                    if event.get("type")=="final":
                        break
                except asyncio.TimeoutError:
                    # check if job done
                    job=store.get(jid)
                    if job and job.status in ("success","failed"):
                        break
                    # keep alive
                    await ws.send_json({"type":"ping"})
                # also handle client messages (ignore)
                # check ws closed
        except WebSocketDisconnect:
            pass
        except Exception as e:
            logger.warning(f"ws error {e}")
        finally:
            store.unsubscribe(jid,q)
            try:
                await ws.close()
            except Exception:
                pass

    # Serve the static UIUX folder at "/". Registered AFTER the /api and /ws
    # routes so they keep priority. Same-origin: the UI uses relative URLs.
    ui_dir = _find_uiux_dir()
    if ui_dir is not None:
        adapter_src = Path(__file__).resolve().parent / "ui_adapter.js"

        @app.get("/", include_in_schema=False)
        async def ui_index():
            # Redirect (not a direct file response) so the page's relative
            # css/js/asset paths keep working.
            from fastapi.responses import RedirectResponse
            return RedirectResponse("/OrbitlabUI%20New/")

        @app.get("/ui_adapter.js", include_in_schema=False)
        async def ui_adapter():
            return FileResponse(adapter_src, media_type="application/javascript")

        # Dev-only sample of a real successful run (fixed file, no listing:
        # exposes nothing else). Powers ?fixture=1 in the Main UI.
        @app.get("/sample-result", include_in_schema=False)
        async def sample_result():
            p = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "real_result_earth.json"
            if not p.is_file():
                raise HTTPException(404, "sample result not found")
            return FileResponse(p, media_type="application/json")

        # The finished Mission Assistant UI. Its folder name contains a space,
        # so redirect to the literal static path; relative css/js/assets then
        # resolve without extra routes.
        @app.get("/main", include_in_schema=False)
        async def ui_main():
            from fastapi.responses import RedirectResponse
            return RedirectResponse("/OrbitlabUI%20New/")

        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
        logger.info(f"serving UI from {ui_dir}")
    else:
        logger.warning("UIUX folder not found; serving API only")

    return app

async def run_job(jid: str, text: str, interpreter=None):
    pipeline=Pipeline(interpreter=interpreter) if interpreter is not None else Pipeline()
    last_stage={"name": None}
    # event callback pushes to store
    async def cb(event):
        try:
            st=getattr(event, "stage", None)
            if st: last_stage["name"]=st
        except Exception:
            pass
        ev={"type": event.type, "stage": event.stage, "duration": event.duration, "message": event.message, "details": event.details}
        if event.type == "progress" and isinstance(event.details, dict):
            for _k in ("elapsedSecs", "estimateSecs"):
                if _k in event.details:
                    ev[_k] = event.details[_k]
        store.add_event(jid, ev)
        # also log stage timings without secrets
        logger.info(f"job {jid} {event.stage} {event.type} {event.duration:.3f}s")

    try:
        from . import beta
        try:
            mission=None
            if __import__('os').getenv('ORBITLAB_V3')=='1' and text.strip().casefold()!=beta.lunar.PROMPT.casefold():
                from . import transfers_v3
                mission=transfers_v3.request(text)
                if isinstance(mission,transfers_v3.Clarify):
                    diag.capture(route="deterministic", normalized=mission.model_dump(),
                                 status="clarification" if mission.reason in ("choose_encounter","departure","destination") else "blocked",
                                 stage="setup", error=mission.reason)
                    raise beta.Setup(transfers_v3.explain(mission, text))
            coast=mission or beta.parse(text)
        except beta.Setup as exc:
            if mission is None:
                diag.capture(route="deterministic", status="blocked", stage="setup", error="unsupported_setup")
            err=dict(stage="setup",code="unsupported_setup",message=str(exc))
            store.update(jid,status="failed",error=err)
            store.add_event(jid,{"type":"final","error":err})
            return
        if coast is None:
            result=await pipeline.run(text, event_cb=cb)
        else:
            last_stage["name"]="simulate"
            try:
                diag.capture(route="deterministic", normalized=mission.model_dump() if mission else None)
                result=await transfers_v3.execute(mission) if mission else await beta.execute(coast)
                if mission or coast == beta.lunar.PROMPT:
                    result["interpretationRoute"] = "local_preset"
                diag.complete(result)
            except Exception:
                diag.capture(status="failed", simulation="failed", stage="simulate", error="gmat_unverified")
                logger.exception("Local GMAT coast failed")
                err=dict(stage="simulate",code="gmat_unverified",message="GMAT did not return a verified trajectory. No physical outcome is known.")
                if mission or coast == beta.lunar.PROMPT:
                    err["message"] = "Reviewed local preset. No AI request was used. " + err["message"]
                store.update(jid,status="failed",error=err)
                store.add_event(jid,{"type":"final","error":err})
                return
        try:
            if isinstance(result, dict):
                result["jobId"]=jid
        except Exception:
            pass
        try:
            _script=result.get("script") if isinstance(result, dict) else None
            if isinstance(_script, str) and _script:
                _s=get_settings()
                _root=get_run_root(getattr(_s, 'ORBITLAB_RUN_DIR', None))
                _jobdir=_root / jid
                _jobdir.mkdir(parents=True, exist_ok=True)
                (_jobdir / "experiment.script").write_text(_script, encoding="utf-8")
                result["hasScript"]=True
        except Exception:
            logger.warning(f"job {jid} script persist skipped")
        store.update(jid, status="success", result=result)
        store.add_event(jid, {"type":"final","result":result})
    except NeedsClarification as e:
        err={"stage": e.stage, "code": e.code, "message": e.message, "details": e.details}
        try:
            expl=(e.details or {}).get("explanation")
            if expl:
                err={"stage": e.stage, "code": e.code, "message": e.message, "details": e.details, "explanation": expl}
        except Exception:
            pass
        store.update(jid, status="failed", error=err)
        store.add_event(jid, {"type":"final","error":err})
    except PipelineError as e:
        err={"stage": e.stage, "code": e.code, "message": e.message, "details": e.details}
        try:
            logger.warning("job %s failed at %s (%s)", jid, e.stage, e.code)
        except Exception:
            pass
        try:
            expl=(e.details or {}).get("explanation")
            if expl:
                err={"stage": e.stage, "code": e.code, "message": e.message, "details": e.details, "explanation": expl}
        except Exception:
            pass
        store.update(jid, status="failed", error=err)
        store.add_event(jid, {"type":"final","error":err})
    except Exception:
        # Safety net: any unexpected exception in any stage becomes a typed
        # internal error. The full traceback goes to the server log only;
        # the user gets a short plain message with no Python internals.
        try:
            logger.exception("job %s failed with unexpected error at stage %s", jid, last_stage.get("name"))
        except Exception:
            pass
        stg=last_stage.get("name") or "unknown"
        if stg=="extract":
            msg="Something went wrong while reading your request (stage: extract). Please try rephrasing."
        else:
            msg="Something went wrong while running this step (stage: %s). Please try again or rephrase the request." % stg
        err={"stage":stg,"code":"internal_error","message":msg}
        store.update(jid, status="failed", error=err)
        store.add_event(jid, {"type":"final","error":err})
    finally:
        try:
            from orbitlab_backend.config import get_settings as _gs
            _s = _gs()
            cleanup_old_run_dirs(get_run_root(getattr(_s, 'ORBITLAB_RUN_DIR', None)), getattr(_s, 'ORBITLAB_RUN_RETENTION_HOURS', 24.0))
        except Exception:
            pass

sweep_store: Dict[str, Any] = {}
followup_store: Dict[str, Any] = {}


async def run_sweep(sid: str, base_text, base_raw, base_body: str,
                    parameter: str, values: list):
    from orbitlab_backend.orchestrator.sweeps import (
        apply_sweep_to_extracted,
        summarize_result,
    )
    rec = sweep_store.get(sid)
    if not rec:
        return
    try:
        from orbitlab_backend.frontstep.extractor import FrontStepExtractor
        from orbitlab_core.ast.validation import get_body_constants
        try:
            _radius, _mu = get_body_constants(base_body)
        except Exception:
            _radius, _mu = 6378.1363, 398600.4415
        raw = base_raw
        if raw is None:
            ext = FrontStepExtractor()
            ex_res = ext.process_sync(base_text or "")
            if ex_res.status != "ok":
                from orbitlab_backend.orchestrator.sweeps import sweep_base_error as _sbe
                raise NeedsClarification(
                    ex_res.missing,
                    details={"explanation": _sbe(ex_res.missing)})
            raw = ex_res.extracted
        results = []
        for value in values:
            diag.start_variant()
            try:
                patched = apply_sweep_to_extracted(raw, parameter, value, _radius)

                class _Stub:
                    def __init__(self, p):
                        self.p = p

                    def extract_sync(self, t):
                        return self.p

                    async def extract(self, t):
                        return self.p

                pipe = Pipeline(extractor=FrontStepExtractor(extractor_client=_Stub(patched)))
                out = await pipe.run("sweep run")
                out.pop("script", None)
                results.append(out)
                rec["rows"].append(summarize_result(value, out))
            except Exception as e:
                diag.failure(e)
                det = getattr(e, "details", None) or {}
                msg = (det.get("explanation") or getattr(e, "message", None) or str(e))[:300]
                rec["rows"].append({"value": value, "status": "failed", "error": msg,
                                    "points": 0, "minAltKm": None, "maxAltKm": None,
                                    "totalDeltaVKmS": None, "propellantKg": None})
            rec["done"] = len(rec["rows"])
        units = {"altitude": "km", "inclination": "deg", "burn_size": "m/s", "mass": "kg"}
        series = []
        for out, value in zip(results, [r["value"] for r in rec["rows"] if r["status"] == "success"]):
            pts = ((out.get("trajectory") or {}).get("points") or [])[:400:2] or []
            series.append({"value": value,
                           "times": [p.get("elapsed_secs") for p in pts if isinstance(p, dict)],
                           "alts": [p.get("altitude_km") for p in pts if isinstance(p, dict)]})
        rec["compare"] = {"parameter": parameter, "unit": units.get(parameter, ""),
                          "rows": rec["rows"], "series": series}
        rec["status"] = "success"
    except Exception as e:
        diag.failure(e)
        logger.warning("sweep %s failed (%s)", sid, type(e).__name__)
        rec["status"] = "failed"
        det = getattr(e, "details", None) or {}
        rec["error"] = (det.get("explanation") or getattr(e, "message", None) or str(e))[:300]


async def run_followup(fid: str, patched: dict):
    rec = followup_store.get(fid)
    if not rec:
        return
    try:
        from orbitlab_backend.frontstep.extractor import FrontStepExtractor
        from orbitlab_backend.frontstep.demo import DemoInterpreter
        from orbitlab_backend.clients.explainer_client import MockExplainer

        class _Stub:
            def __init__(self, p):
                self.p = p

            def extract_sync(self, t):
                return self.p

            async def extract(self, t):
                return self.p

        pipe = Pipeline(extractor=FrontStepExtractor(extractor_client=_Stub(patched)))
        out = await pipe.run("follow-up run")
        out.pop("script", None)
        out["parentExperimentName"] = rec.get("parentExperimentName")
        out["followup"] = {"changed": rec.get("changed", []), "notes": rec.get("notes", [])}
        rec["result"] = out
        rec["status"] = "success"
    except NeedsClarification as e:
        from orbitlab_backend.frontstep.verify import plain_missing_words as _pmw
        rec["status"] = "failed"
        rec["error"] = ("The follow-up needs more details before it can run: "
                        "missing %s. Add them to your message and try again."
                        % _pmw(getattr(e, "missing", None)))[:300]
    except PipelineError as e:
        det = getattr(e, "details", None) or {}
        rec["status"] = "failed"
        rec["error"] = (det.get("explanation") or getattr(e, "message", None) or "pipeline failed")[:300]
    except Exception as e:
        logger.warning("followup %s failed (%s)", fid, type(e).__name__)
        rec["status"] = "failed"
        rec["error"] = "The follow-up failed unexpectedly. Please try again."[:300]


# Default app instance
app=create_app()
