"""Explicit opt-in owner-only Modal RPC. No keys, repository or endpoint in source."""
import asyncio
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

def settings():
    vals=tuple(os.environ.get(k,"").strip() for k in ("ORBITLAB_PATCH_APP","ORBITLAB_PATCH_REVISION","ORBITLAB_PATCH_BASE_REVISION"))
    if not all(vals):
        raise RuntimeError("Private hosted model is not configured; no mock fallback.")
    return vals

def rpc(system,prompt):
    settings()
    result=subprocess.run(["uv","run","--no-project","--with","modal==1.7.1",
        "python","-X","utf8",str(Path(__file__).resolve())],
        input=json.dumps([system,prompt]),capture_output=True,encoding="utf8",timeout=840,
        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if result.returncode:
        raise RuntimeError("Private Modal call failed. Check your Modal login and deployment.")
    return json.loads(result.stdout)

def checked(result,prompt):
    _,commit,base=settings()
    return checked_revision(result, prompt, commit, base)

def checked_revision(result, prompt, commit, base):
    from orbitlab_core.mission_v3 import interpret, Orbit
    if (result.get("commit")!=commit or result.get("base")!=base or
            result.get("prompt_sha256")!=hashlib.sha256(prompt.encode()).hexdigest()):
        raise ValueError("Hosted model revision or request mismatch")
    obj=interpret(result["output"],prompt)
    if not isinstance(obj,Orbit):
        raise ValueError("The model did not return an orbit; no substitute simulation was run.")
    return json.loads(result["output"])["experiment"]

class PrivatePatchInterpreter:
    async def interpret_prompt(self,prompt,warming_callback=None):
        from orbitlab_core.mission_v3 import SYSTEM
        from orbitlab_backend import diagnostics as diag
        _, commit, base = settings()
        diag.model_call(prompt, "Ministral-3B-v2.3.1-patch", commit, base)
        task=asyncio.create_task(asyncio.to_thread(rpc,SYSTEM,prompt))
        if warming_callback and not (await asyncio.wait({task},timeout=10))[0]:
            await warming_callback()
        result = await task
        if isinstance(result, dict):
            diag.capture(raw=result.get("output"))
        try:
            return checked(result, prompt)
        except Exception:
            diag.capture(replyRejected=True)
            raise

if __name__=="__main__":
    import modal
    app_name,_,_=settings()
    system,prompt=json.load(sys.stdin)
    klass=modal.Cls.from_name(app_name,"Interpreter",environment_name=os.environ.get("ORBITLAB_MODAL_ENVIRONMENT","main"))
    json.dump(klass().interpret.remote(system,prompt),sys.stdout)