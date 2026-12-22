"""Command-line entry point for the experiment interpreter.

Usage:
    python -m interpreter <experiment.json>
    python -m interpreter <payload-json-string>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .json_interpreter import JsonExperimentInterpreter


def _read_payload(arg: str) -> str:
    candidate = Path(arg)
    if candidate.exists() and candidate.is_file():
        return candidate.read_text(encoding="utf-8")
    return arg


def main(argv: list[str] | None = None) -> int:
    args = list(argv) if argv is not None else sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    interpreter = JsonExperimentInterpreter()
    for arg in args:
        raw = _read_payload(arg)
        print(interpreter.interpret_pretty(raw))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
