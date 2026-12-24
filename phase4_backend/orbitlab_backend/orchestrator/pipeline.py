"""Pipeline coordinator emitting typed events."""
from __future__ import annotations
import asyncio, time, hashlib, logging, pathlib, math
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional
from orbitlab_backend.config import get_settings, resolve_gmat_console_path
from orbitlab_backend.frontstep.extractor import FrontStepExtractor
from orbitlab_backend.frontstep.verify import verify_experiment, normalize_maneuver_ids, apply_frontstep_names
from orbitlab_backend.orchestrator.errors import *
from orbitlab_backend.orchestrator.estimate import estimate_run_seconds
from orbitlab_backend.clients.explainer_client import MockExplainer, fallback_explanation, failure_explanation
MAX_CACHE_ENTRIES = 500
from orbitlab_core.ast.models import OrbitLabExperiment
from orbitlab_core.ast.validation import AstrodynamicValidator
from orbitlab_core.compiler.generator import GmatScriptCompiler
logger=logging.getLogger("orbitlab.pipeline")
SCHEMA_FRIENDLY = ("The AI's answer didn't fit the mission format, so the run was stopped. "
                   "Please rephrase and try again.")
BURN_SIZE_ASK = ("To run this I still need: the burn size (delta-V in m/s and direction). "
                 "Burns defined by a target altitude aren't supported yet.")
def _clarification_explanation(missing):
    """Plain-language ask with singular/plural grammar. Never leaks raw lists."""
    try:
        items = list(missing or [])
    except TypeError:
        items = []
    if items == ["deltaV"]:
        return BURN_SIZE_ASK + " Add it to your message and send it again."
    if len(items)==1 and str(items[0]).startswith("Use Student lab"):
        return items[0]
    verb = "Add it" if len(items) == 1 else "Add them"
    return ("This request needs more details before it can run: missing %s. %s and send again."
            % (", ".join(map(str,items)), verb))
@dataclass
class PipelineEvent:
    type: str
    stage: str
    duration: float
    message: str
    details: Optional[Dict[str,Any]]=None
from orbitlab_backend import diagnostics as diag

STAGES=["extract","interpret","verify","validate","compile","simulate","parse","explain"]
class Pipeline:
    def __init__(self, extractor=None, interpreter=None, explainer=None, gmat_runner=None, cache=None):
        if extractor is None:
            try:
                from orbitlab_backend.clients.extractor_client import get_extractor, MockExtractor
                _cli = None if __import__('os').getenv('ORBITLAB_V3')=='1' else get_extractor()
                # Only a real configured endpoint (or demo mode) changes
                # behavior; without env vars get_extractor() yields an empty
                # MockExtractor, so keep the deterministic regex fallback as
                # the default.
                extractor = FrontStepExtractor(extractor_client=None if isinstance(_cli, MockExtractor) else _cli)
            except Exception:
                extractor = FrontStepExtractor()
        self.extractor=extractor
        self.interpreter=interpreter
        self.explainer=explainer
        self.gmat_runner=gmat_runner
        self.cache=cache if cache is not None else {}
        self.compiler=GmatScriptCompiler()
        from orbitlab_backend.clients.interpreter_client import get_interpreter_client
        from orbitlab_backend.clients.explainer_client import get_explainer
        if self.interpreter is None:
            self.interpreter=get_interpreter_client()
        if self.explainer is None:
            self.explainer=get_explainer()
    def _hash_prompt(self, prompt: str) -> str:
        return hashlib.sha256(prompt.encode()).hexdigest()
    async def run(self, user_text: str, event_cb=None) -> Dict[str,Any]:
        try:
            result = await self._run(user_text, event_cb)
        except Exception as exc:
            diag.failure(exc)
            raise
        diag.complete(result)
        return result

    async def _run(self, user_text: str, event_cb: Optional[Callable[[PipelineEvent],Any]]=None) -> Dict[str,Any]:
        start_all=time.perf_counter()
        warnings_all=[]; experiment_json=None; prompt=None; sent_data=None; trajectory=None; explanation=None
        cache_key=None
        async def emit(event: PipelineEvent):
            if event_cb:
                try:
                    r=event_cb(event)
                    if asyncio.iscoroutine(r):
                        await r
                except Exception:
                    pass
            logger.info(f"event {event.type} stage={event.stage} dur={event.duration:.3f}s")
        # extract
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","extract",0,"Starting extraction"))
        try:
            ex_res=await self.extractor.process(user_text) if hasattr(self.extractor,'process') else self.extractor.process_sync(user_text)
            dur=time.perf_counter()-t0
            if ex_res.status=="needs_clarification":
                await emit(PipelineEvent("stage_failed","extract",dur,f"Missing {ex_res.missing}",{"missing":ex_res.missing}))
                raise NeedsClarification(ex_res.missing, details={"explanation": _clarification_explanation(ex_res.missing)})
            await emit(PipelineEvent("stage_completed","extract",dur,"Extraction completed"))
            if ex_res.status == "invalid":
                _msg = "; ".join(getattr(ex_res, "errors", None) or ["invalid request"])
                await emit(PipelineEvent("stage_failed","extract",dur,f"Pre-check failed: {_msg}"))
                raise ExtractionError(_msg, details={"errors": getattr(ex_res, "errors", None) or [],
                                                     "explanation": _msg})
            sent_data=ex_res.data; prompt=ex_res.prompt
            for _w in (getattr(ex_res, "warnings", None) or []):
                warnings_all.append(str(_w))
        except ExtractorUnavailable as e:
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_failed","extract",dur,f"Extractor unavailable: {e}"))
            raise
        except PipelineError:
            raise
        except Exception as e:
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_failed","extract",dur,f"Extraction failed: {e}"))
            raise ExtractionError(str(e), details={"explanation": "The request could not be understood (%s). Try rephrasing it or sending it again." % (str(e)[:200],)})
        if prompt:
            import json as _cache_json
            cache_key=self._hash_prompt(prompt+"\n"+_cache_json.dumps(sent_data,sort_keys=True))
            if cache_key in self.cache:
                cached=self.cache[cache_key]
                if cached.get("status")!="failed_infra":
                    logger.info(f"cache hit for {cache_key}")
                    hit=dict(cached)
                    hit["fromCache"]=True
                    return hit
        # interpret
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","interpret",0,"Calling interpreter"))
        try:
            async def warming():
                await emit(PipelineEvent("model_warming_up","interpret",time.perf_counter()-t0,"Model warming up (10s no response)"))
            if (__import__('os').getenv('ORBITLAB_V3')=='1' and __import__('os').getenv('ORBITLAB_DEMO_MODE')=='true'
                    and not getattr(self.interpreter, 'account_hosted', False)):
                from orbitlab_core.mission_v3 import orbit_request, interpret
                import json as v3json
                request=orbit_request(prompt)
                diag.capture(route="deterministic", normalized=request)
                interpret(v3json.dumps(request),prompt)
                returned_json=request['experiment']
            elif hasattr(self.interpreter, 'interpret_prompt'):
                diag.capture(route="interpreter", canonical=prompt)
                returned_json=await self.interpreter.interpret_prompt(prompt, warming_callback=warming)
            else:
                diag.capture(route="interpreter", canonical=prompt)
                returned_json=self.interpreter.interpret(prompt)
                diag.fallback_raw(returned_json)
                if isinstance(returned_json, str):
                    import json as _j
                    returned_json=_j.loads(returned_json)
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_completed","interpret",dur,"Interpretation succeeded"))
            diag.fallback_raw(returned_json)
            experiment_json=returned_json
        except PipelineError:
            raise
        except Exception as e:
            dur=time.perf_counter()-t0
            msg=str(e)
            if "timeout" in msg.lower() or "503" in msg or "502" in msg or "504" in msg:
                await emit(PipelineEvent("stage_failed","interpret",dur,f"Interpreter unavailable: {msg}"))
                raise InterpreterUnavailable(msg, details={"explanation": "The interpreter model did not answer in time (timeout or 5xx, retried once). It may be warming up; wait a minute and try again."})
            await emit(PipelineEvent("stage_failed","interpret",dur,f"Interpreter failed: {msg}"))
            raise InterpreterUnavailable(msg, details={"explanation": "The interpreter did not return a usable experiment (%s). Try rephrasing the request." % (msg[:200],)})
        # verify
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","verify",0,"Verifying interpreter output"))
        try:
            experiment_json, name_overrides = apply_frontstep_names(sent_data, experiment_json)
            for ov in name_overrides:
                await emit(PipelineEvent("interpreter_name_overridden","verify",0,f"Name overridden by front step: {ov}",{"override":ov}))
                warnings_all.append(f"interpreter_name_overridden: {ov.get('field')} model={ov.get('got')!r} front_step={ov.get('expected')!r}")
            try:
                from orbitlab_backend.frontstep.verify import apply_authoritative_sunsync as _sunsync_fix
                experiment_json, _sunsync_warn = _sunsync_fix(sent_data, experiment_json)
                if _sunsync_warn:
                    warnings_all.append(_sunsync_warn)
                    await emit(PipelineEvent("sunsync_authoritative","verify",0,_sunsync_warn,None))
            except PipelineError:
                raise
            except Exception as _sse:
                logger.warning(f"sunsync authoritative skipped: {_sse}")
            try:
                from orbitlab_backend.frontstep.verify import apply_authoritative_epoch as _epoch_fix
                experiment_json, _epoch_warn = _epoch_fix(sent_data, experiment_json, user_text)
                if _epoch_warn:
                    warnings_all.append(_epoch_warn)
                    await emit(PipelineEvent("epoch_authoritative","verify",0,_epoch_warn,None))
            except PipelineError:
                raise
            except Exception as _epe:
                logger.warning(f"epoch authoritative skipped: {_epe}")
            # An explicitly requested alternative representation is computed
            # from the authoritative normalized Keplerian state, rather than
            # depending on model conversion of orbital elements.
            from orbitlab_backend.frontstep.conversions import requested_state_from_keplerian
            _requested_state=requested_state_from_keplerian(sent_data)
            if _requested_state is not None:
                experiment_json["initialOrbit"]=_requested_state
            # Output requests are code-owned, like event requests. Preserve
            # explicit fields before verification even when the interpreter
            # omits or invents those fields; do not rely on model compliance.
            _requested_outputs=sent_data.get("outputs") if isinstance(sent_data,dict) else None
            if isinstance(_requested_outputs,dict) and _requested_outputs:
                _existing_outputs=experiment_json.get("outputs")
                if not isinstance(_existing_outputs,dict): _existing_outputs={}
                experiment_json["outputs"]={**_existing_outputs,**_requested_outputs}
            _analysis={}
            if "computeFuelBudget" in sent_data: _analysis["computeFuelBudget"]=sent_data["computeFuelBudget"]
            if sent_data.get("ispSecsHint") is not None: _analysis["assumeIspSecs"]=sent_data["ispSecsHint"]
            if _analysis:
                _existing_analysis=experiment_json.get("analysis")
                if not isinstance(_existing_analysis,dict): _existing_analysis={}
                experiment_json["analysis"]={**_existing_analysis,**_analysis}
            mismatches=verify_experiment(sent_data, experiment_json)
            if mismatches:
                dur=time.perf_counter()-t0
                # Raw diff goes to server logs / stage events only; the user
                # gets one deterministic plain-words sentence (Bug D).
                await emit(PipelineEvent("stage_failed","verify",dur,f"Interpreter mismatch: {mismatches}"))
                try:
                    from orbitlab_backend.frontstep.verify import describe_verify_failure as _describe
                    plain=_describe(mismatches, sent_data, user_text)
                    explanation="The run stopped at the verify step: " + plain
                except Exception as ee:
                    logger.warning(f"verify message build failed: {ee}")
                    explanation=failure_explanation("verify", "the interpreter answer did not match")
                raise InterpreterMismatch(mismatches, details={"mismatches": mismatches, "explanation": explanation}, plain=explanation)
            experiment_json=normalize_maneuver_ids(experiment_json)
            # Fixed-frame Keplerian states: the interpreter may return
            # Keplerian elements in EarthFixed (which the validator rightly
            # rejects). Convert to Cartesian in code instead, so the run
            # proceeds; anything not convertible is left for the validator.
            try:
                from orbitlab_backend.frontstep.conversions import keplerian_earthfixed_to_cartesian as _fixframe
                from orbitlab_core.ast.validation import get_body_constants as _gbc3
                try:
                    _mu3 = _gbc3(experiment_json.get("centralBody", "Earth"))[1]
                except Exception:
                    _mu3 = 398600.4415
                _fixed_orbit, _fixed_warn = _fixframe(experiment_json, _mu3)
                if _fixed_orbit is not None:
                    experiment_json["initialOrbit"] = _fixed_orbit
                    warnings_all.append(_fixed_warn)
                    await emit(PipelineEvent("fixed_frame_converted","verify",0,_fixed_warn,None))
            except PipelineError:
                raise
            except Exception as _ffe:
                logger.warning(f"fixed-frame conversion skipped: {_ffe}")
            # Code-owned events: the interpreter is never asked for them, so
            # carry the front-step hints forward when it returns none (or only
            # some) of them. This keeps the compiler/GMAT-extras path (which
            # reads experiment_json["events"]) working with or without event
            # words in the user text, and keeps demo mode events working.
            try:
                _sent_evs = sent_data.get("events") if isinstance(sent_data, dict) else None
                _got_evs = experiment_json.get("events") if isinstance(experiment_json, dict) else None
                if _sent_evs and isinstance(experiment_json, dict):
                    experiment_json["events"] = [dict(e) for e in _sent_evs if isinstance(e, dict)]
                    warnings_all.append("events: applied authoritative front-step event details.")
            except PipelineError:
                raise
            except Exception as _eve:
                logger.warning(f"event carry-forward skipped: {_eve}")
            # Normalize time: per-body point-mass defaults + central-body strip.
            # The user specifies perturbers only via front-step `forces`; when
            # absent the interpreter's body-agnostic Luna/Sun list is replaced
            # for Earth/Moon/Mars. Explicit lists are kept minus central body.
            try:
                from orbitlab_core.ast.validation import normalize_point_masses as _npm
                _sent_forces = sent_data.get("forces") if isinstance(sent_data, dict) else None
                _user_pm = (
                    isinstance(_sent_forces, dict) and isinstance(_sent_forces.get("pointMasses"), list)
                )
                _fm = experiment_json.get("forceModel") if isinstance(experiment_json, dict) else None
                if isinstance(_fm, dict):
                    _cleaned, _notes = _npm(
                        experiment_json.get("centralBody"), _fm.get("pointMasses"), _user_pm
                    )
                    _fm["pointMasses"] = _cleaned
                    for _n in _notes:
                        warnings_all.append(f"force_model_normalized: {_n}")
                        await emit(PipelineEvent("force_model_normalized","verify",0,_n,None))
            except PipelineError:
                raise
            except Exception as _npe:
                logger.warning(f"force-model normalize skipped: {_npe}")
            # Backfill: an explicit v1.1 dragModel overrides the legacy
            # atmosphericDrag.model (compiler uses the same rule). Disagreement
            # is surfaced, never silent; v1.0 rows carry no dragModel and are
            # untouched.
            try:
                if isinstance(_fm, dict):
                    _dm = _fm.get("dragModel")
                    _atm = _fm.get("atmosphericDrag")
                    if isinstance(_dm, str) and _dm and isinstance(_atm, dict):
                        if _atm.get("model") != _dm:
                            _n = (
                                "explicit dragModel "
                                f"'{_dm}' overrides atmosphericDrag.model "
                                f"'{_atm.get('model')}'."
                            )
                            warnings_all.append(f"force_model_normalized: {_n}")
                            await emit(PipelineEvent("force_model_normalized","verify",0,_n,None))
            except PipelineError:
                raise
            except Exception as _npe2:
                logger.warning(f"drag-model backfill skipped: {_npe2}")
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_completed","verify",dur,"Verification passed", {"warnings":warnings_all} if warnings_all else None))
        except PipelineError:
            raise
        except Exception as e:
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_failed","verify",dur,f"Verify failed: {e}"))
            # Never leak raw exception text into user-facing fields; the
            # detail stays in the server log / stage event above.
            _plain="The run stopped at the verify step: the interpreter output could not be checked; please try again."
            raise InterpreterMismatch([{"field":"unknown","expected":"","got":""}], details={"explanation": _plain}, plain=_plain)
        # validate
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","validate",0,"Validating experiment"))
        experiment_obj=None
        try:
            try:
                experiment_obj=OrbitLabExperiment.model_validate(experiment_json)
            except Exception as e:
                dur=time.perf_counter()-t0
                # Full pydantic text goes to the server log only; the user
                # sees the friendly typed message (no field paths/URLs).
                logger.warning("validate schema failed: %s", type(e).__name__)
                await emit(PipelineEvent("stage_failed","validate",dur,"Schema error: mission format mismatch"))
                raise SchemaError(str(e), details={"raw": str(e), "explanation": SCHEMA_FRIENDLY})
            res=AstrodynamicValidator.validate(experiment_obj)
            warnings_all=list(warnings_all)+list(res.warnings)
            try:
                _secs_per_day=float(get_settings().ORBITLAB_GMAT_SECS_PER_SIM_DAY)
                _max_timeout=float(get_settings().ORBITLAB_GMAT_MAX_TIMEOUT_S)
            except Exception:
                _secs_per_day=0.5
                _max_timeout=900.0
            try:
                _estimate=estimate_run_seconds(experiment_json, _secs_per_day)
            except Exception:
                _estimate=0.0
            if _estimate > _max_timeout:
                dur=time.perf_counter()-t0
                _msg=(f"Run too long: estimated wall time {_estimate:.0f}s exceeds the maximum timeout {_max_timeout:.0f}s. Shorten the duration (fewer days/hours or fewer orbit periods) and try again.")
                await emit(PipelineEvent("stage_failed","validate",dur,f"Validation failed: {_msg}"))
                _expl=_msg+" The estimator uses measured GMAT cost per simulated day and never changes the physics, the stop condition, or the validator."
                raise ValidationFailed(_msg, details={"errors":[_msg],"warnings":warnings_all,"explanation":_expl})
            if not res.is_valid:
                dur=time.perf_counter()-t0
                await emit(PipelineEvent("stage_failed","validate",dur,f"Validation failed: {res.errors}"))
                try:
                    expl=await self.explainer.explain(experiment_json, "validate", "; ".join(res.errors), warnings_all)
                    explanation=expl
                except Exception as ee:
                    logger.warning(f"explainer failed after validation: {ee}")
                    explanation=failure_explanation("validate", "; ".join(res.errors))
                raise ValidationFailed("; ".join(res.errors), details={"errors":res.errors,"warnings":warnings_all,"explanation":explanation})
            dur=time.perf_counter()-t0
            diag.capture(validated=experiment_json)
            await emit(PipelineEvent("stage_completed","validate",dur,"Validation passed", {"warnings":warnings_all}))
        except PipelineError:
            raise
        except Exception as e:
            if isinstance(e, (SchemaError, ValidationFailed)):
                raise
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_failed","validate",dur,f"Validation error: {e}"))
            raise ValidationFailed(str(e))
        # compile
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","compile",0,"Compiling GMAT script"))
        try:
            script=self.compiler.compile_to_string(experiment_obj)
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_completed","compile",dur,"Compilation succeeded"))
        except Exception as e:
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_failed","compile",dur,f"Compile failed: {e}"))
            try:
                expl=await self.explainer.explain(experiment_json, "compile", str(e), warnings_all)
                explanation=expl
            except Exception:
                explanation=failure_explanation("compile", str(e))
            raise CompileError(str(e), details={"explanation": explanation})
        # simulate
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","simulate",0,"Running GMAT"))
        trajectory_data=None
        try:
            settings=get_settings()
            _explicit_gmat = getattr(settings, "GMAT_PATH", None)
            gmat_path=resolve_gmat_console_path(_explicit_gmat)
            if gmat_path and not (isinstance(_explicit_gmat, str) and _explicit_gmat.strip()):
                logger.info("using bundled GMAT console at %s", gmat_path)
            try:
                _secs2=float(settings.ORBITLAB_GMAT_SECS_PER_SIM_DAY)
                _max2=float(settings.ORBITLAB_GMAT_MAX_TIMEOUT_S)
                _floor=float(settings.GMAT_TIMEOUT_S)
            except Exception:
                _secs2=0.5
                _max2=900.0
                _floor=30.0
            try:
                _est2=estimate_run_seconds(experiment_json, _secs2)
            except Exception:
                _est2=0.0
            gmat_timeout=min(max(_est2*2.0, _floor), _max2)
            if gmat_timeout <= 0:
                gmat_timeout=_floor
            async def _do_simulate():
                # Extra locator reports requested from the run (P5 events);
                # filenames match event_report_filename() in the compiler.
                _extras: list = []
                if "Create ReportFile OrbitLabManeuverEpochs;" in script:
                    _extras.append("OrbitLab_ManeuverEpochs.txt")
                if "'OrbitLab_TransferStates.txt'" in script:
                    _extras.append("OrbitLab_TransferStates.txt")
                _export_kinds: dict = {}
                try:
                    from orbitlab_core.compiler.generator import event_report_filename as _erf
                    from orbitlab_core.compiler.generator import (
                        CUSTOM_REPORT_FILENAME as _crf,
                        ephemeris_filename as _eph,
                    )
                    for _ev in (experiment_json.get("events") or []):
                        if isinstance(_ev, dict) and _ev.get("type") in ("eclipse", "contact") and _ev.get("id"):
                            _extras.append(_erf(_ev.get("type"), _ev.get("id")))
                    _outs = experiment_json.get("outputs") or {}
                    if isinstance(_outs, dict):
                        if _outs.get("ephemerisFormat"):
                            _fn = _eph(_outs.get("ephemerisFormat"))
                            _extras.append(_fn)
                            _export_kinds[_fn] = {"kind": "ephemeris",
                                                 "format": _outs.get("ephemerisFormat")}
                        if _outs.get("reportFields"):
                            _extras.append(_crf)
                            _export_kinds[_crf] = {"kind": "report"}
                except Exception:
                    _extras = []
                if self.gmat_runner:
                    from orbitlab_simulation_engine import GmatExecutionRequest
                    req=GmatExecutionRequest(compiled_script=script, timeout_seconds=gmat_timeout, extra_report_filenames=tuple(_extras))
                    if hasattr(self.gmat_runner, 'execute'):
                        result=await self.gmat_runner.execute(req)
                        return result.trajectory, dict(getattr(result, "extra_reports", None) or {})
                    result=await self.gmat_runner(req)
                    return (result.trajectory if hasattr(result, "trajectory") else result), dict(getattr(result, "extra_reports", None) or {})
                if gmat_path and pathlib.Path(gmat_path).exists():
                    from orbitlab_simulation_engine import GmatRunner, GmatRunnerConfig, GmatExecutionRequest
                    cfg=GmatRunnerConfig(executable_path=pathlib.Path(gmat_path), default_timeout_seconds=gmat_timeout, max_visualization_points=2000)
                    runner=GmatRunner(cfg)
                    result=await runner.execute(GmatExecutionRequest(compiled_script=script, timeout_seconds=gmat_timeout, extra_report_filenames=tuple(_extras)))
                    return result.trajectory, dict(getattr(result, "extra_reports", None) or {})
                raise RuntimeError("GMAT is unavailable: configure a valid GMAT executable before running this mission.")
            try:
                _interval=float(getattr(settings, "ORBITLAB_PROGRESS_INTERVAL_S", 10.0))
            except Exception:
                _interval=10.0
            if not _interval or _interval <= 0:
                _interval=10.0
            _sim_task=asyncio.create_task(_do_simulate())
            _sim_start=time.perf_counter()
            try:
                while not _sim_task.done():
                    try:
                        await asyncio.wait_for(asyncio.shield(_sim_task), timeout=_interval)
                    except asyncio.TimeoutError:
                        _el=time.perf_counter()-_sim_start
                        await emit(PipelineEvent("progress","simulate",_el,f"Simulating... {_el:.0f}s of ~{_est2:.0f}s estimated",{"elapsedSecs":round(_el,1),"estimateSecs":round(_est2,1)}))
            except asyncio.CancelledError:
                _sim_task.cancel()
                raise
            trajectory_data, extra_reports=_sim_task.result()
            _required_outputs=experiment_json.get("outputs") or {}
            if isinstance(_required_outputs,dict):
                from orbitlab_core.compiler.generator import ephemeris_filename as _required_ephemeris, CUSTOM_REPORT_FILENAME as _required_report
                _required=[]
                if _required_outputs.get("ephemerisFormat"): _required.append(_required_ephemeris(_required_outputs["ephemerisFormat"]))
                if _required_outputs.get("reportFields"): _required.append(_required_report)
                _missing_outputs=[name for name in _required if not (extra_reports or {}).get(name)]
                if _missing_outputs:
                    raise ValueError("GMAT did not produce the requested output file(s): " + ", ".join(_missing_outputs))
            if "Create ReportFile OrbitLabManeuverEpochs;" in script:
                import re as _clock_re
                _expected_burns=len(_clock_re.findall(r"(?m)^Maneuver\s",script))
                _record=(extra_reports or {}).get("OrbitLab_ManeuverEpochs.txt","")
                try:
                    _epochs=[float(x) for x in _record.split()]
                    if len(_epochs)!=_expected_burns or any(not math.isfinite(x) or x<0 for x in _epochs):
                        raise ValueError()
                except (ValueError,TypeError):
                    raise ValueError("Mission ended before all requested event-triggered maneuvers were confirmed; extend the mission duration or review the trajectory.")
            from orbitlab_backend.orchestrator.transfer_assessment import assess_transfers
            from orbitlab_core.ast.validation import get_body_constants as _transfer_body_constants
            _body_radius,_ = _transfer_body_constants(experiment_json.get("centralBody", "Earth"))
            transfer_assessments=assess_transfers(experiment_json,(extra_reports or {}).get("OrbitLab_TransferStates.txt", ""),_epochs if "Create ReportFile OrbitLabManeuverEpochs;" in script else [],_body_radius)
            _target_issue=any(a["status"]!="within_reference_tolerance" for a in transfer_assessments)
            for _assessment in reversed(transfer_assessments):
                if _assessment["status"]!="within_reference_tolerance": warnings_all.insert(0,_assessment["message"])
            if "% Initial circular orbit: the starting point is an apsis." in script:
                warnings_all.append("The initial Keplerian elements describe a circular orbit with no unique apsis; the first apsis-triggered burn was applied at the starting epoch.")
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_completed","simulate",dur,"Simulation completed; transfer target requires review" if _target_issue else "Simulation succeeded"))
            # P5 events: parse locator reports into eclipse intervals and
            # contact passes. Missing/empty reports mean no located events,
            # never a failure (the trajectory run already succeeded).
            parsed_events: dict = {"eclipses": [], "contacts": []}
            # P6 exports: ephemeris + custom report contents for the export
            # endpoint (small text; SPK binary travels latin-1 round-trip).
            parsed_exports: dict = {}
            try:
                from orbitlab_simulation_engine import (
                    epoch_to_utc as _epoch_to_utc,
                    parse_contact_report as _parse_contacts,
                    parse_eclipse_report as _parse_eclipses,
                )
                from orbitlab_core.compiler.generator import event_report_filename as _erf2
                from orbitlab_core.compiler.generator import (
                    CUSTOM_REPORT_FILENAME as _crf2,
                    ephemeris_filename as _eph2,
                    ephemeris_file_format as _ephfmt2,
                )
                _ep = experiment_json.get("epoch") or {}
                _epoch_dt = _epoch_to_utc(_ep.get("format", "UTCGregorian"),
                                          _ep.get("value", "01 Jan 2026 12:00:00.000"))
                for _ev in (experiment_json.get("events") or []):
                    if not isinstance(_ev, dict) or not _ev.get("id"):
                        continue
                    _kind = _ev.get("type")
                    _text = (extra_reports or {}).get(_erf2(_kind, _ev.get("id")), "")
                    if not _text:
                        warnings_all.append(
                            f"events: no {_kind} report from GMAT for event '{_ev.get('id')}' "
                            f"(no intervals located in this run).")
                        continue
                    if _kind == "eclipse":
                        for _iv in _parse_eclipses(_text, _ev.get("id"), _epoch_dt):
                            parsed_events["eclipses"].append(_iv.__dict__)
                    elif _kind == "contact":
                        for _ps in _parse_contacts(_text, _ev.get("id"), _epoch_dt):
                            parsed_events["contacts"].append(_ps.__dict__)
                if parsed_events["eclipses"] or parsed_events["contacts"]:
                    warnings_all.append(
                        "events: located %d eclipse interval(s) and %d contact pass(es)." % (
                            len(parsed_events["eclipses"]), len(parsed_events["contacts"])))
                # P7a: delta-V and propellant budget (rocket equation). Isp
                # comes from the user text or 300 s labeled as an assumption.
                fuel_budget: dict = {}
                try:
                    from orbitlab_core.analysis.budget import compute_fuel_budget as _budget
                    from orbitlab_core.ast.validation import get_body_constants as _gbc
                    _mans = experiment_json.get("maneuvers") or []
                    _ana = experiment_json.get("analysis") or {}
                    if _mans and (not isinstance(_ana,dict) or _ana.get("computeFuelBudget",True)):
                        _isp = (_ana.get("assumeIspSecs")
                                if isinstance(_ana, dict) else None)
                        _assumed = False
                        if not isinstance(_isp, (int, float)) or _isp <= 0:
                            _isp = 300.0
                            _assumed = True
                            warnings_all.append(
                                "analysis: assuming Isp 300 s (no value stated); "
                                "propellant is an estimate, not a measurement.")
                        _radius, _mu = _gbc(experiment_json.get("centralBody", "Earth"))
                        fuel_budget = _budget(experiment_json, float(_isp), _mu)
                        fuel_budget["ispAssumed"] = _assumed
                except Exception as _be:
                    logger.warning(f"fuel budget skipped: {_be}")
                    fuel_budget = {}
                # P6: collect export file contents for the export endpoint.
                _outs2 = experiment_json.get("outputs") or {}
                if isinstance(_outs2, dict):
                    if _outs2.get("ephemerisFormat"):
                        _efn = _eph2(_outs2.get("ephemerisFormat"))
                        _etxt = (extra_reports or {}).get(_efn, "")
                        if _etxt:
                            parsed_exports[_efn] = {
                                "kind": "ephemeris",
                                "format": _outs2.get("ephemerisFormat"),
                                "gmatFormat": _ephfmt2(_outs2.get("ephemerisFormat")),
                                "filename": _efn, "content": _etxt}
                        else:
                            warnings_all.append(
                                "exports: GMAT did not produce the requested ephemeris file.")
                    if _outs2.get("reportFields"):
                        _rtxt = (extra_reports or {}).get(_crf2, "")
                        if _rtxt:
                            parsed_exports[_crf2] = {
                                "kind": "report", "filename": _crf2, "content": _rtxt}
                        else:
                            warnings_all.append(
                                "exports: GMAT did not produce the requested custom report.")
            except Exception as _epe:
                logger.warning(f"event parsing skipped: {_epe}")
            # Post-run sanity: flag escape/high-eccentricity trajectories in
            # the results so the outcome cards cannot look nominal.
            try:
                from orbitlab_core.ast.validation import trajectory_sanity_warnings as _tsw
                from orbitlab_core.constants import CENTRAL_BODY_PROPERTIES as _CBP
                _body = (experiment_json or {}).get("centralBody")
                _br = (sent_data or {}).get("bodyRadiusKm")
                if not _br:
                    try:
                        _br = _CBP[_body][0]
                    except (KeyError, TypeError):
                        _br = 0.0
                _full = getattr(trajectory_data, "full", None)
                for _n in _tsw(_full, _br, _body or ""):
                    warnings_all.append(_n)
                    await emit(PipelineEvent("post_run_sanity","simulate",0.0,_n,None))
            except Exception as _se:
                logger.warning(f"post-run sanity skipped: {_se}")
        except Exception as e:
            dur=time.perf_counter()-t0
            msg=str(e)
            is_timeout="timeout" in msg.lower() or "Timeout" in str(type(e))
            if is_timeout:
                await emit(PipelineEvent("stage_failed","simulate",dur,f"GMAT timeout: {msg}"))
                try:
                    expl=await self.explainer.explain(experiment_json, "simulate", msg, warnings_all)
                    explanation=expl
                except Exception:
                    explanation=failure_explanation("simulate", msg)
                raise GmatTimeout(msg, details={"explanation": explanation})
            else:
                await emit(PipelineEvent("stage_failed","simulate",dur,f"GMAT run error: {msg}"))
                try:
                    expl=await self.explainer.explain(experiment_json, "simulate", msg, warnings_all)
                    explanation=expl
                except Exception:
                    explanation=failure_explanation("simulate", msg)
                raise GmatRunError(msg, details={"explanation": explanation})
        # parse
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","parse",0,"Parsing telemetry"))
        try:
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_completed","parse",dur,"Telemetry parsed"))
        except Exception as e:
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_failed","parse",dur,f"Parse error: {e}"))
            try:
                expl=await self.explainer.explain(experiment_json, "parse", str(e), warnings_all)
                explanation=expl
            except Exception:
                explanation=failure_explanation("parse", str(e))
            raise ParseError(str(e), details={"explanation": explanation})
        # Sanity: single-burn analytic cross-check (warnings only, never
        # fails the run). Runs on the FULL trajectory (anomaly-independent
        # vis-viva elements, not decimated min/max altitudes).
        try:
            from orbitlab_core.analysis.sanity import single_burn_sanity_check as _sanity
            from orbitlab_core.ast.validation import get_body_constants as _gbc_sanity
            try:
                _mu_sanity = _gbc_sanity(experiment_json.get("centralBody", "Earth"))[1]
            except Exception:
                _mu_sanity = 398600.4415
            _pts_sanity = list(trajectory_data.full) if trajectory_data else []
            _sanity_warn = _sanity(experiment_json, _pts_sanity, _mu_sanity)
            if _sanity_warn:
                warnings_all.append(_sanity_warn)
                await emit(PipelineEvent("sanity_warning","parse",0,_sanity_warn,None))
        except Exception as _se:
            logger.warning(f"sanity check skipped: {_se}")
        # explain: this stage must never fail a successful simulation. If the
        # explainer is not configured (MockExplainer), fails after its retry,
        # or returns empty text, the run still succeeds with a deterministic
        # automatic summary and explanationSource "fallback".
        t0=time.perf_counter()
        await emit(PipelineEvent("stage_started","explain",0,"Generating explanation"))
        explanation_source="fallback"
        try:
            summary={"num_points": len(trajectory_data.full) if trajectory_data else 0, "warnings": warnings_all}
            try:
                _pts=list(trajectory_data.full) if trajectory_data else []
                _alts=[]
                for _p in _pts:
                    try:
                        _a=float(getattr(_p, "altitude_km", float("nan")))
                    except (TypeError, ValueError):
                        continue
                    if _a==_a:
                        _alts.append(_a)
                if _alts:
                    summary["min_altitude_km"]=min(_alts)
                    summary["max_altitude_km"]=max(_alts)
                    try:
                        summary["final_altitude_km"]=float(getattr(_pts[-1], "altitude_km"))
                    except (TypeError, ValueError):
                        pass
                try:
                    _lp=_pts[-1]
                    _vx=float(getattr(_lp, "vx_km_s", 0.0)); _vy=float(getattr(_lp, "vy_km_s", 0.0)); _vz=float(getattr(_lp, "vz_km_s", 0.0))
                    summary["final_speed_km_s"]=(_vx*_vx+_vy*_vy+_vz*_vz)**0.5
                except (TypeError, ValueError, IndexError):
                    pass
            except Exception:
                pass
            if isinstance(self.explainer, MockExplainer):
                explanation=fallback_explanation(experiment_json, "success", None, warnings_all, summary)
            else:
                try:
                    explanation=await self.explainer.explain(experiment_json, "success", None, warnings_all, summary)
                except Exception:
                    explanation=None
                if not isinstance(explanation, str) or not explanation.strip():
                    explanation=fallback_explanation(experiment_json, "success", None, warnings_all, summary)
                else:
                    explanation_source="model"
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_completed","explain",dur,"Explanation ready (automatic summary)" if explanation_source=="fallback" else "Explanation ready"))
        except Exception:
            # fallback_explanation never raises; last-resort guard so a
            # successful simulation always returns its results.
            explanation="The simulation completed successfully."
            explanation_source="fallback"
            dur=time.perf_counter()-t0
            await emit(PipelineEvent("stage_completed","explain",dur,"Explanation ready (automatic summary)"))
        result={"status":"success","experiment": experiment_json,"warnings": warnings_all,"events": parsed_events,"exports": parsed_exports,"analysis": fuel_budget,"trajectory": {"full_count": len(trajectory_data.full) if trajectory_data else 0, "visualization_count": len(trajectory_data.visualization) if trajectory_data else 0, "points": [p.__dict__ if hasattr(p,'__dict__') else p for p in (trajectory_data.visualization if trajectory_data else [])]},"telemetry": {"points": len(trajectory_data.visualization) if trajectory_data else 0},"explanation": explanation,"explanationSource": explanation_source,"prompt": prompt,"script": script}
        if transfer_assessments:
            result["transferAssessments"]=transfer_assessments
            if _target_issue:
                result["status"]="partial"
                result["explanation"]="Simulation completed, but the transfer target needs review. " + " ".join(a["message"] for a in transfer_assessments if a["status"]!="within_reference_tolerance")
                result["explanationSource"]="deterministic"
        result["fromCache"]=False
        try:
            result["elapsedSeconds"]=float(time.perf_counter()-start_all)
        except Exception:
            result["elapsedSeconds"]=0.0
        try:
            from orbitlab_backend.frontstep.demo import demo_enabled
            if getattr(self.interpreter, 'account_hosted', False):
                result["mode"]="hosted"
            elif demo_enabled():
                result["mode"]="demo"
        except Exception:
            pass
        if cache_key:
            # Failed infrastructure runs raise, so only successes reach here.
            self.cache[cache_key]=result
            while len(self.cache) > MAX_CACHE_ENTRIES:
                self.cache.pop(next(iter(self.cache)))
        return result
