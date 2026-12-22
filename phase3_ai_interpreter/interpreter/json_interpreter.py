"""A concrete interpreter that turns the model's compact JSON into a validated
experiment.

The JSON payload is the exact format produced as the assistant answer in the v9b
training rows: a single compact JSON object matching the OrbitLab experiment
schema.  The interpreter runs the same chain the validators use:

  1. strict JSON parse (no code / GMAT leakage tolerated by the dataset rules),
  2. Pydantic AST load,
  3. astrodynamic physical validation,
  4. deterministic GMAT compilation.

The result is an :class:`InterpretationResult` carrying the validated model and
the compiled script when every stage succeeds.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from orbitlab_core.ast.models import OrbitLabExperiment
from orbitlab_core.ast.validation import AstrodynamicValidator
from orbitlab_core.compiler.generator import GmatScriptCompiler

from .model import IExperimentInterpreter, InterpretationResult

from orbitlab_core.ast import models as ast

# Use the same field definitions as guided decoding. The state discriminator
# selects a single element class, so mixed state representations still fail.
_CHILDREN = {
    "spacecraft": ast.SpacecraftConfig, "epoch": ast.EpochConfig,
    "initialOrbit": ast.InitialOrbitConfig, "forceModel": ast.ForceModelConfig,
    "atmosphericDrag": ast.AtmosphericDragConfig, "maneuvers": ast.ManeuverConfig,
    "trigger": ast.ManeuverTrigger, "burnVector": ast.BurnVector,
    "targetObjectives": ast.TargetObjectives, "propagation": ast.PropagationConfig,
    "stopCondition": ast.StopCondition, "events": ast.EventConfig,
    "stations": ast.GroundStationConfig, "outputs": ast.OutputsConfig,
    "analysis": ast.AnalysisConfig,
}
_STATES = {cls.__name__.removesuffix("Elements"): cls for cls in (
    ast.KeplerianElements, ast.CartesianElements, ast.ModifiedKeplerianElements,
    ast.EquinoctialElements,
)}


def _unsupported_fields(payload: dict[str, Any]) -> list[str]:
    """Reject unknown fields at each level before Pydantic can discard them."""
    out = []

    def visit(obj, model, path):
        if not isinstance(obj, dict):
            return  # Pydantic reports invalid value types.
        for key, value in obj.items():
            field = f"{path}.{key}"
            if key not in model.model_fields:
                out.append(field)
                continue
            child = _CHILDREN.get(key)
            if key == "elements":
                child = _STATES.get(str(obj.get("type")))
            if child is None:
                continue
            if isinstance(value, list):
                for index, item in enumerate(value):
                    visit(item, child, f"{field}[{index}]")
            else:
                visit(value, child, field)

    visit(payload, OrbitLabExperiment, "$")
    return out


class JsonExperimentInterpreter(IExperimentInterpreter):
    """Interprets compact-JSON experiment payloads into validated experiments."""

    def __init__(self) -> None:
        self._compiler = GmatScriptCompiler()

    def interpret(self, raw_text: str) -> InterpretationResult:
        errors: list[str] = []
        warnings: list[str] = []

        try:
            payload = json.loads(raw_text)
        except (json.JSONDecodeError, TypeError) as exc:
            return InterpretationResult(success=False, errors=[f"json: {exc}"])

        if not isinstance(payload, dict):
            return InterpretationResult(success=False, errors=["json: payload is not an object"])

        unsupported = _unsupported_fields(payload)
        if unsupported:
            return InterpretationResult(success=False, errors=["unsupported:" + p for p in unsupported])

        try:
            experiment = OrbitLabExperiment.model_validate(payload)
        except Exception as exc:  # noqa: BLE001 - convert any Pydantic error to a message
            return InterpretationResult(success=False, errors=[f"pydantic: {exc}"])

        physical = AstrodynamicValidator.validate(experiment)
        if not physical.is_valid:
            errors = errors + ["physical:" + message for message in physical.errors]
        warnings = warnings + list(physical.warnings)

        compiled: Optional[str] = None
        if not errors:
            try:
                compiled = self._compiler.compile_to_string(experiment)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"compiler: {exc}")

        success = not errors and compiled is not None
        return InterpretationResult(
            success=success,
            experiment=experiment if success else None,
            errors=errors,
            warnings=warnings,
            compiled=compiled,
        )

    def interpret_pretty(self, raw_text: str) -> str:
        """Human-readable summary of an interpretation (used by the CLI)."""
        result = self.interpret(raw_text)
        if result.success:
            assert result.experiment is not None
            experiment = result.experiment
            body = experiment.centralBody
            orbit = experiment.initialOrbit
            elements = orbit.elements
            line = [
                f"SUCCESS experiment={experiment.experimentName}",
                f"  centralBody={body}",
                f"  orbit={orbit.type} sma={getattr(elements, 'semiMajorAxisKm', None)} km",
                f"  inspector=JsonExperimentInterpreter",
            ]
            return "\n".join(line)
        return "FAILED\n  " + "\n  ".join(result.errors)
