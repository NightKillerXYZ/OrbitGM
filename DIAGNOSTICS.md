# Reviewing OrbitLab Chat examples locally

Run `Start-OrbitLab.cmd` on Windows. Open the account menu at the bottom left,
choose **Settings** and turn on **Save diagnostic examples locally**. The
switch applies immediately to that desktop session. It starts off on every
launch. Turning it off drops unfinished examples and stops new collection.
Previously saved examples remain available.

Use **Review and manage examples** to expand individual records. Tick only
the examples you have reviewed and choose **Export selected**. Pick a new
local .jsonl filename. This writes plain text, one example per line, without
the database IDs or storage times. Avoid shared or synced folders. **Delete
all history** removes local diagnostic records, including pending saves.
Existing exports, saved missions and ordinary simulation files are separate.

## What is saved

- One record for a submitted Chat experiment, follow-up or sweep. Sweep
  variants share a record. A rejected follow-up retried as a full request
  is counted once. Chat stops for missing sweep duration, too many values
  or a required full coast have an explicit reason.
- Original submitted text before unit conversion or reconstruction. For
  structured forms the fields are combined into a description. The app
  and mission schema version accompany each record.
- For private Ministral requests, the canonical Python user message, model
  and pinned adapter and base revisions, and the returned output before
  parsing. The system instruction is fixed in the model contract. The demo
  and built-in routes have no model response. A cached result has no new
  model call. Unsupported inputs can stop before interpretation.
- The normalized deterministic request where available, validated mission
  or safe failure stage and code, simulation status and a small numerical
  summary. A completed simulation can still describe a physical failure.
  The diagnostic feature never reads profiles, uploaded files, full
  trajectories, console output or credentials. It adds no HTTP history
  endpoint. Browser-only sessions, unrelated Student Lab activity and
  requests that never reach the local app are outside this capture path.

Sensitive patterns in any text field cause the original, canonical, raw
and mission fields of the entire example to be withheld before storage.
This includes common credentials, addresses, names and file paths.
Detection can miss personal details or withhold innocuous examples.
**Free text is not anonymous.** Inspect the content before sharing it.
Oversize inputs are flagged. Limits are 4,096 characters for the original,
24,000 for each additional text or JSON field and 96 KiB per record before
encryption. Large sweeps can retain only the prompt and status information.

## Local storage and boundaries

The desktop bridge checks the local app page and grants a short-lived,
single-use ticket per request. Only the desktop bridge can manage history.
SQLite transactions store the newest 100 examples under
`%LOCALAPPDATA%\OrbitLab-Diagnostics\examples.sqlite3`. Entries expire
after 30 days and are purged at launch or next database access. Windows
protects record contents with current-user DPAPI. IDs and retention times
remain visible. Other programs or people with access to the same Windows
account may be able to read the examples. Use separate Windows accounts
on shared machines. The non-Windows test fallback uses a private folder
without DPAPI.

There is no automatic sharing, upload, training or dataset import. Treat
outputs as unverified candidates for manual review. A future sharing
service would need separate informed consent, authenticated submission,
access controls, retention and deletion rules, and review before reuse.

## Reproduce the checks

With the release dependencies installed, run
`.venv\Scripts\python.exe -B -m unittest discover -s tests -v`.
Tests use synthetic requests, temporary storage, a mocked model transport
and simulated GMAT failures. For a Windows smoke test enable collection,
send the 500 kg Earth satellite example in Chat and review its deterministic
result. Disable collection and send another request. The count should stay
unchanged. No private model or network service is needed for these checks.
