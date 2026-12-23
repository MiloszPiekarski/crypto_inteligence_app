"""Agent `OnChainRisk`: dowód z wyniku skanu (karta E18, pkt 7).

Dowód ma własny schemat `config/onchain_risk.v1.schema.json` (Evidence v1 dotyczy kierunku
ceny par z uniwersum, nie ryzyka tokenu) i jest walidowany przed publikacją. Fakty są
deterministyczne (bez modelu językowego), po polsku, bez słów „kup” i „sprzedaj”.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import jsonschema

from goatcash.onchain._impl.scan import ScanResult
from goatcash.onchain._impl.score import FLAG_TEXT

AGENT_VERSION = "1.0.0"
SCHEMA_PATH = Path(__file__).resolve().parent.parent / "config" / "onchain_risk.v1.schema.json"


@cache
def _validator() -> jsonschema.Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.Draft202012Validator.FORMAT_CHECKER
    )


class EvidenceError(ValueError):
    """Dowód nie przechodzi schematu: nie publikujemy go."""


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%".replace(".", ",")


def facts(result: ScanResult) -> list[str]:
    out: list[str] = []
    s = result.score
    if result.operators:
        op = result.operators[0]
        line = (
            f"Największa grupa powiązanych portfeli ({len(op.wallets)}) "
            f"trzyma {_pct(op.share)} podaży"
        )
        if op.sell_drop is not None:
            line += f"; ich sprzedaż naraz obniżyłaby cenę o ok. {_pct(op.sell_drop)}"
        out.append(line + ".")
    if s is not None and s.components.get("top20_concentration") is not None:
        out.append(
            "20 największych posiadaczy (bez krzywej, puli i spalenia) trzyma "
            f"{_pct(s.components['top20_concentration'] or 0.0)} podaży."
        )
    if result.buyers:
        held = sum(b.holds_now or 0 for b in result.buyers) / (result.supply or 1)
        out.append(f"Pierwsi kupujący ({len(result.buyers)}) nadal trzymają {_pct(held)} podaży.")
    if result.creator_history is not None:
        h = result.creator_history
        share = h.graduated_share
        tail = f", ukończone krzywe: {_pct(share)}" if share is not None else ""
        out.append(f"Twórca: wcześniejsze premiery w naszym zapisie: {h.launches}{tail}.")
    for flag in s.flags if s is not None else ():
        out.append(FLAG_TEXT[flag][0].upper() + FLAG_TEXT[flag][1:] + ".")
    if s is not None and not s.calibrated:
        out.append("Wagi oceny są jawne i jeszcze nieskalibrowane na historii.")
    return [f[:300] for f in out][:12]


def incomplete_reasons(raw: tuple[str, ...]) -> list[str]:
    """Stałe komunikaty zamiast surowych błędów dostawcy i stanu budżetu (recenzja PR 2, D2):
    na zewnątrz tylko krok skanu, szczegóły zostają w logu procesu."""
    out: list[str] = []
    for reason in raw:
        step = reason.split(":", 1)[0].strip()
        text = (
            f"nie zmierzono składowej {reason.split(':', 1)[1].strip()}"
            if step == "brak składowej" and ":" in reason
            else f"{step[:60]}: odczyt niepełny"
        )
        if text not in out:
            out.append(text)
    return out


def onchain_risk_evidence(result: ScanResult) -> dict[str, Any]:
    s = result.score
    if s is None:
        raise EvidenceError("skan bez oceny")
    op = result.operators[0] if result.operators else None
    evidence: dict[str, Any] = {
        "evidence_id": str(uuid.uuid4()),
        "schema_version": 1,
        "agent": {"name": "onchain_risk", "version": AGENT_VERSION},
        "chain": "solana",
        "mint": result.mint,
        "as_of": datetime.fromtimestamp(result.scanned_at_ms / 1000, UTC).isoformat(),
        "risk_score": s.score,
        "band": s.band,
        "complete": s.complete,
        "calibrated": s.calibrated,
        "weights_version": s.weights_version,
        "components": dict(s.components),
        "flags": list(s.flags),
        "largest_operator": (
            {"wallets": len(op.wallets), "share": min(1.0, op.share), "sell_drop": op.sell_drop}
            if op is not None
            else None
        ),
        "facts": facts(result),
        "incomplete_reasons": incomplete_reasons(s.incomplete_reasons),
        "disclaimer": result.disclaimer,
    }
    errors = sorted(str(e.message) for e in _validator().iter_errors(evidence))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType, reportUnknownVariableType]
    if errors:
        raise EvidenceError("; ".join(errors[:3]))
    return evidence
