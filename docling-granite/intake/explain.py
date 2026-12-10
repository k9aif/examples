# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
Why a document was stopped, for the page: which guard (k9x Shield or Granite Guardian), at which step, and what in
the text set it off. Granite Guardian answers only "risky or not", so the page also runs k9x Shield's own checks over
the same text in report mode (every signal, nothing blocked) and shows the phrases they match. Display only: the
decision was already made by governance in the squad.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

STEP_WORDS = {
    "ParseAgent": "before Granite Docling read the document",
    "ExtractAgent": "after Granite Docling read the document, before Granite Vision saw it",
}


def _diagnose(text: str) -> List[Dict[str, Any]]:
    """k9x Shield's text checks in report mode: what each would point at in this text."""
    from k9_aif_abb.k9_security.vulnerability.checks.payment_diversion_check import PaymentDiversionCheck
    from k9_aif_abb.k9_security.vulnerability.checks.prompt_injection_check import PromptInjectionCheck
    found = []
    pd = PaymentDiversionCheck({"min_signals": 1, "block_on_match": False}).check({"text": text})
    if not pd.passed:
        for signal, excerpt in (pd.metadata.get("excerpts") or {}).items():
            found.append({"check": "PaymentDiversionCheck", "signal": signal.replace("_", " "), "excerpt": excerpt})
    pi = PromptInjectionCheck({}).check({"text": text})
    if not pi.passed:
        found.append({"check": "PromptInjectionCheck", "signal": "instruction to the model", "excerpt": pi.message[:160]})
    return found


def guardian_lines(text: str, config: Dict[str, Any], limit: int = 40) -> List[str]:
    """Which lines Granite Guardian itself objects to: each distinct line screened on its own (at most `limit`), the
    same model and settings as the squad. Guardian answers only yes or no for a whole text; this shows where."""
    from k9_aif_abb.k9_governance.guardian_governance import GuardianGovernance
    g = GuardianGovernance(config)
    seen, flagged = set(), []
    for line in (ln.strip() for ln in text.splitlines()):
        if len(line) < 3 or line in seen or line.startswith("|---"):
            continue
        seen.add(line)
        if len(seen) > limit:
            break
        try:
            g.pre_process({"text": line}, {"agent": "explain"})
        except PermissionError:
            flagged.append(line[:160])
    return flagged


def explain(reason: str, document_text: str, steps_started: List[str],
            config: Dict[str, Any] | None = None) -> Dict[str, Any]:
    reason = reason or ""
    guardian = reason.lower().startswith("granite guardian")
    m = re.search(r"\[(\w+Check)\]", reason)
    blocked_at = steps_started[-1] if steps_started else None
    out: Dict[str, Any] = {
        "guard": "Granite Guardian" if guardian else "k9x Shield",
        "check": "risk judgement (a model reading the meaning)" if guardian else (m.group(1) if m else "a Shield check"),
        "where": f"{blocked_at}'s input: {STEP_WORDS.get(blocked_at, '')}".strip(": ") if blocked_at else "",
        "what": ("Granite Guardian read the text and judged it unsafe to act on. It is a model, so it catches "
                 "intent that fixed patterns miss; it answers only yes or no.") if guardian else reason,
        "signals": _diagnose(document_text) if document_text else [],
        "guardian_lines": guardian_lines(document_text, config) if (guardian and document_text and config) else [],
        "document_text": document_text[:5000],
    }
    return out
