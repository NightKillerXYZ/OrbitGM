"""One explicitly authorized desktop request. No owner/tester credential fallback."""
import os

import httpx

from .. import diagnostics
from ..desktop_account import gateway_url
from ..orchestrator.errors import InterpreterUnavailable
from .private_patch import checked_revision


class AccountInterpreter:
    account_hosted = True

    def __init__(self, session, token):
        self.session = session
        self.token = token

    async def interpret_prompt(self, prompt, warming_callback=None):
        url = gateway_url()
        if not url or not self.session.active(self.token):
            raise InterpreterUnavailable("Session ended. Sign in again or switch to local mode.")
        from orbitlab_core.mission_v3 import check_hosted_orbit
        from ..orchestrator.errors import PipelineError
        try:
            check_hosted_orbit(prompt)
        except Exception:
            raise PipelineError("setup", "unsupported_setup",
                                "The local check could not build a supported orbit. No hosted AI request was sent.") from None
        commit = os.environ["ORBITLAB_PATCH_REVISION"]
        base = os.environ["ORBITLAB_PATCH_BASE_REVISION"]
        diagnostics.model_call(prompt, "Ministral-3B-v2.3.1-patch", commit, base)
        try:
            async with httpx.AsyncClient(timeout=245, trust_env=False) as client:
                response = await client.post(url + "/interpret", json={"prompt": prompt},
                                             headers={"Authorization": "Bearer " + self.token})
            if not response.is_success:
                limited = "Hosted AI limit reached. Check Account for your allowance."
                if response.status_code == 429:
                    try:
                        detail = response.json().get("detail")
                    except (ValueError, AttributeError):
                        detail = None
                    if detail == "Weekly allowance reached":
                        limited = "Weekly hosted AI allowance used. Open Account for the reset date or switch to local mode."
                    elif detail == "Daily limit reached":
                        limited = "Daily hosted AI limit reached. Switch to local mode."
                msg = {401: "Sign in again to use hosted AI.", 403: "Verify your email to use hosted AI.",
                       429: limited}.get(
                           response.status_code, "Hosted AI unavailable. Switch to local mode.")
                raise InterpreterUnavailable(msg, details={"explanation": msg})
            result = response.json()
            diagnostics.capture(raw=result.get("output"))
            return checked_revision(result, prompt, commit, base)
        except InterpreterUnavailable:
            raise
        except Exception:
            raise InterpreterUnavailable("No verified hosted answer. Try local mode.") from None
