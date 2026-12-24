# OrbitLab desktop accounts

The source preview uses the **OrbitLab Desktop** public OAuth client in the existing OrbitLab Clerk **development** instance. Clerk's generic initializer does not recognise this Python/FastAPI + JavaScript WebView project. The integration uses [Clerk device authorization](https://clerk.com/docs/guides/configure/auth-strategies/oauth/device-authorization-grant) through the system browser. No Clerk backend key belongs in the desktop project or package.

## Try it locally

1. Start the Windows source preview with `Start-OrbitLab.cmd` as described in the README. The default is local GMAT.
2. Open the bottom-left profile menu, choose **Sign in or sign up**, then use the button in the dialog. Keep it open. Check the code in your browser before approving. Never send that code to another person. Closing the dialog cancels pending sign-in.
3. After approval, the account dialog checks the primary email verification status. Your local profile name and avatar remain independent. **Sign out on this device** clears the in-memory session and requests token revocation. It does not sign your browser out of Clerk. Quitting clears process memory. Reopening requires another login.
4. **Settings → History** defaults off for a new Windows profile. When enabled, it saves up to 100 answers for 30 days on this PC. Turning it off stops new saves. Open History to delete saved answers. People sharing one Windows profile share that local history regardless of Clerk login. It is never synced to Clerk. Regular GMAT run files have their own cleanup policy.

Only `openid email` are requested. Clerk adds `offline_access` to the registration's allowed scopes. OrbitLab never requests offline access or persists refresh tokens. The genuine access token stays in Python memory. The trusted WebView receives a one-use ticket bound to the submitted text for up to 30 seconds. A local request with a bad ticket fails. A normal request without one uses the existing local preview. The separate scoped tester gateway, tester expiry and owner-only private launcher are unchanged.

## Private server configuration for a future authorized test

Nothing here deploys a server. Leave the hosted switch disabled until the owner approves a budget and a private host. The gateway is a separate FastAPI factory in `scripts/account_gateway.py`, never mounted in the desktop app. On a controlled server use the project root and `phase4_backend` on PYTHONPATH, the project dependencies and the existing Modal SDK with private server authentication. Restrict access to the private TLS host. Do not log authorization headers, request bodies, or token responses.

| Setting | Location | Purpose |
|---|---|---|
| `ORBITLAB_ACCOUNT_GATEWAY` | Both | Exact private HTTPS base URL and required token audience, without /interpret |
| `ORBITLAB_PATCH_REVISION`, `ORBITLAB_PATCH_BASE_REVISION` | Both | Expected immutable adapter and base revisions |
| `CLERK_SECRET_KEY` | Server only | Use the matching Clerk development instance through the host's secret manager |
| `ORBITLAB_PATCH_APP`, `ORBITLAB_MODAL_ENVIRONMENT` | Server only | Existing private interpreter and its environment |
| `ORBITLAB_QUOTA_DB` | Server only | Absolute path on persistent, private local storage |
| `ORBITLAB_USER_WEEKLY` | Server only | Default weekly allowance of 50 hosted interpretations per verified account |
| `ORBITLAB_WEEKLY_OVERRIDES` | Server only | Optional JSON map of Clerk user IDs to nonnegative integer weekly limits. Zero blocks access |
| `ORBITLAB_OWNER_CLERK_ID` | Server only | One confirmed, verified Clerk subject. An explicit empty string disables the owner exemption |
| `ORBITLAB_TOTAL_DAILY` | Server only | Existing daily workspace request cap. Defaults to zero, keeping inference disabled |
| `ORBITLAB_USER_DAILY` | Server only | Optional extra daily user limit for existing hosts. An explicit zero disables access |

Enable Include Audience on the selected development instance before testing hosted access. Confirm the approved device token actually carries the expected resource. [Server verification](https://clerk.com/docs/guides/configure/auth-strategies/oauth/verify-oauth-tokens) requires that exact audience, matching client ID, current expiry, scopes, subject and verified email from the pinned instance. Missing or mismatched values block inference. Production requires its own reviewed configuration.

The user must turn on hosted AI after signing in. Only the prepared orbit prompt is sent for a new chat experiment. The model receives a server-owned system instruction. The client checks the returned revision pair and prompt digest before the normal verifier, compiler and local GMAT. Guided transfers, sweeps, follow-ups and saved-answer replay remain local in this preview. Chat labels the interpretation source. Both the desktop and the private gateway check the prepared orbit against the existing schema and compiler before model inference. Hosted AI cannot select a custom interplanetary trajectory. A flyby that requests a different parking altitude stops locally and reports the mismatch without replacing the requested value.

Use one gateway host with one persistent SQLite database shared across its workers. Independent files or ephemeral replicas cannot enforce a common cap. Each accepted attempt reserves weekly and daily counts atomically before inference. Failed model calls count. The gateway does not automatically retry. At **00:00 UTC each Monday** the full weekly allowance starts again without rollover. Daily caps reset at 00:00 UTC. The next check or reservation removes expired counts. Stored values are a hashed account ID, period and count. The existing workspace spending cap remains independent.

The Account dialog reads the verified subject’s own allowance via `GET /allowance` and displays the next reset in local time. This check is free. The bar shows requests remaining against the configured limit. Reopening the dialog or finishing a hosted experiment refreshes the server count. With no gateway, the dialog shows **Not connected**. A failed balance check shows **Unavailable**. Neither state estimates a balance. The owner sees **Unlimited** for personal requests. Authentication, revocation, explicit zero overrides, the workspace daily limit and spending controls still apply.

Only the gateway reads the owner setting. If the server variable is absent, the local development server checks `~/.orbitlab-gateway/development-owner-id` under its own service account. Restrict this file to that account and exclude it from source control and client distribution. It contains only the exact verified Clerk user ID. A missing file means no exemption. Set the server variable to an empty string or remove the assignment and restart the gateway to revoke. Verify any replacement in the selected Clerk instance and confirm the account with the owner first.

## Verification

Run `python -B -m unittest discover -s tests -v` in the project's Windows virtual environment with the repo root, phase4_backend and simulation_engine on PYTHONPATH, a dedicated run directory and demo mode enabled. Set `ORBITLAB_ACCOUNT_GMAT_TEST=1` and `GMAT_PATH` to run both account integration checks with real GMAT. The account tests use synthetic credentials and model responses. Run `python tests/check_account_switch.py` with Playwright and Edge for the isolated dialog checks. For live acceptance the owner must approve sign-in in their own browser, confirm the verified account indicator, then sign out. Separately verify resource binding and quota enforcement against the approved private host before enabling paid calls.
