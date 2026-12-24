# Local experiment history

Open the account menu and choose **History**, or open **Settings → History**.
Enable **Save experiment history on this device** if you want answers saved
automatically. This opt-in setting persists across app restarts. It is off
on new installations. Disabling it stops new saves; existing answers can
still be reviewed and deleted.

Each completed Chat answer is saved locally with the prompt, validated
experiment and viewable result (including trajectory samples, when present),
or a visible error. The account menu opens your history directly. Clicking
**Open** restores the saved answer and workspace without a new interpreter
call or simulation. It is marked **SAVED HISTORY**. Editing and sending a
different prompt follows the normal interpreter route; similarities never
cause an old answer to be substituted. Export files and GMAT job identifiers
are not retained in the snapshot; CSV can still be generated from retained
telemetry where available. A failed request does not save a previous
successful trajectory as its answer.

History stores up to 100 records for 30 days under the current Windows account
in %LOCALAPPDATA%/OrbitLab-History/history.sqlite3. Record contents are encrypted
with Windows DPAPI. Larger results exceeding 24 MiB uncompressed or 4 MiB
compressed are not saved; a storage message appears in Settings. Anyone with
access to your Windows account may be able to read your history.
Delete individual items or all history using the history dialog.
Nothing is automatically uploaded or used for model training. No history
HTTP endpoints or cloud credentials are included. Local history is separate
from saved mission templates and from the previously experimental diagnostics
store, whose collection UI is now removed.

Run python -B -m unittest discover -s tests -v with release dependencies
installed to test storage and capture boundaries. For a desktop check, enable
History, finish a local demo run, restart, open History, and reopen the result.
