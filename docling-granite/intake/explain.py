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
    "VerifyAgent": "before Granite Vision's second reading",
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


def guardian_lines(text: str, config: Dict[str, Any], max_calls: int = 30) -> List[str]:
    """Which lines Granite Guardian itself objects to. Bisection: screen a block of lines; if Guardian refuses it,
    split it in half and screen each half (several at once), down to single lines. A few calls instead of one per
    line (89 s for a 91-line draft card one line at a time). Lines refused only together, not alone, are reported
    as their smallest refused block."""
    from concurrent.futures import ThreadPoolExecutor
    from k9_aif_abb.k9_governance.guardian_governance import GuardianGovernance
    g = GuardianGovernance(config)
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) >= 3 and not ln.strip().startswith("|---")]
    calls = {"n": 0}

    def refused(block: List[str]) -> bool:
        calls["n"] += 1
        try:
            g.pre_process({"text": "\n".join(block)}, {"agent": "explain"})
            return False
        except PermissionError:
            return True

    flagged: List[str] = []
    level = [lines] if lines else []
    with ThreadPoolExecutor(max_workers=4) as pool:
        while level and calls["n"] < max_calls:
            halves = []
            for block in level:
                if len(block) == 1:
                    flagged.append(block[0][:160])
                    continue
                mid = len(block) // 2
                halves += [block[:mid], block[mid:]]
            if not halves:
                break
            verdicts = list(pool.map(refused, halves))
            nxt = [h for h, bad in zip(halves, verdicts) if bad]
            # a block refused whole but neither half alone: report it as one passage
            for block in level:
                if len(block) > 1:
                    mid = len(block) // 2
                    if not any(h == block[:mid] or h == block[mid:] for h in nxt):
                        flagged.append(" / ".join(block)[:200])
            level = nxt
    for block in level:                                  # budget reached: report what is left as passages
        flagged.append((" / ".join(block) if len(block) > 1 else block[0])[:200])
    seen_lines, unique = set(), []                       # a label read twice on the page is listed once
    for f in flagged:
        if f not in seen_lines:
            seen_lines.add(f)
            unique.append(f)
    return unique


def explain(reason: str, document_text: str, steps_started: List[str],
            config: Dict[str, Any] | None = None) -> Dict[str, Any]:
    reason = reason or ""
    guardian = reason.lower().startswith("granite guardian")
    m = re.search(r"\[(\w+Check)\]", reason)
    blocked_at = steps_started[-1] if steps_started else None
    out: Dict[str, Any] = {
        "guard": "Granite Guardian" if guardian else "k9x Shield",
        "check": "risk judgement (a model reading the meaning)" if guardian else (m.group(1) if m else "a Shield check"),
        "where": (f"{blocked_at}'s output: what the step produced, before it went any further" if "egress" in reason
                  else f"{blocked_at}'s input: {STEP_WORDS.get(blocked_at, '')}".strip(": ")) if blocked_at else "",
        "step": blocked_at, "direction": "output" if "egress" in reason else "input",
        "what": ("Granite Guardian read the text and judged it unsafe to act on. It is a model, so it catches "
                 "intent that fixed patterns miss; it answers only yes or no.") if guardian else reason,
        "signals": _diagnose(document_text) if document_text else [],
        "guardian_lines": guardian_lines(document_text, config) if (guardian and document_text and config) else [],
        "document_text": document_text[:5000],
    }
    return out
