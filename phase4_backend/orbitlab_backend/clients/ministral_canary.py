"""Opt-in private Modal transport. The app retains its existing Python environment."""
import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path

COMMIT = "5854c5a7d836c011a1313979ce97b595050943b0"
BASE_REV = "d07744a1b69c36ce86636d90ac03c7ca710d40d4"


def rpc(system, prompt):
    result = subprocess.run(
        ["uv", "run", "--no-project", "--with", "modal==1.7.1", "python", "-X", "utf8",
         str(Path(__file__).resolve())],
        input=json.dumps([system, prompt]), capture_output=True, encoding="utf8", timeout=840,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError("Private Ministral call failed. Check the Modal profile and canary logs.")
    return json.loads(result.stdout)


def checked(result, prompt):
    if (result["commit"] != COMMIT or result["base"] != BASE_REV or
            result["prompt_sha256"] != hashlib.sha256(prompt.encode()).hexdigest()):
        raise ValueError("Canary revision or input mismatch")
    experiment = json.loads(result["output"])
    if not isinstance(experiment, dict):
        raise ValueError("Expected an OrbitLab Experiment object")
    return experiment


class PrivateInterpreter:
    async def interpret_prompt(self, prompt, warming_callback=None):
        from .interpreter_client import INTERPRETER_SYSTEM_PROMPT
        from orbitlab_backend import diagnostics as diag
        diag.model_call(prompt, "Ministral-3B-epoch-2", COMMIT, BASE_REV)
        task = asyncio.create_task(asyncio.to_thread(rpc, INTERPRETER_SYSTEM_PROMPT, prompt))
        if warming_callback and not (await asyncio.wait({task}, timeout=10))[0]:
            await warming_callback()
        result = await task
        if isinstance(result, dict):
            diag.capture(raw=result.get("output"))
        try:
            return checked(result, prompt)
        except Exception:
            diag.capture(replyRejected=True)
            raise


if __name__ == "__main__":
    import modal
    system, prompt = json.load(sys.stdin)
    klass = modal.Cls.from_name("orbitlab-ministral-e2-canary", "Interpreter", environment_name="main")
    json.dump(klass().interpret.remote(system, prompt), sys.stdout)
