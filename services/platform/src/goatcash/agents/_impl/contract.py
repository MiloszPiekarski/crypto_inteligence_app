"""Walidacja dowodu schematem Evidence v1 przed zapisem i publikacją (tabela testów E7).

Schemat w pakiecie (`agents/config/evidence.v1.schema.json`) jest kopią
`packages/contracts/evidence/evidence.v1.schema.json` (obraz nie zawiera katalogu
`packages`); test pilnuje, że pliki są identyczne bajt w bajt.
"""

from __future__ import annotations

import json
from functools import cache
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker  # pyright: ignore[reportMissingTypeStubs]


class EvidenceContractError(ValueError):
    """Dowód niezgodny ze schematem Evidence v1: nie jest zapisywany ani publikowany."""


def schema_text() -> str:
    return files("goatcash.agents").joinpath("config/evidence.v1.schema.json").read_text("utf-8")


@cache
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(schema_text()), format_checker=FormatChecker())


def validate_evidence(document: dict[str, Any]) -> None:
    """Błąd, gdy dokument (po serializacji JSON) łamie schemat Evidence v1."""
    doc = json.loads(json.dumps(document))
    errors = sorted(str(e.message) for e in _validator().iter_errors(doc))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportUnknownVariableType]
    if errors:
        raise EvidenceContractError(f"dowód niezgodny z Evidence v1: {errors}")
