# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
Can this extraction go straight through, or does a person need to look? Business rules over the extracted fields
(they belong to the application, not the framework): required fields present, the line items add up to the subtotal,
subtotal plus tax equals the total, dates are dates; for a sample, every field matches its answer key. Any failure
flags the document for HIL review, as document-processing systems do with a low-confidence page. Here the flag is
shown; in production it would become a K9X HIL task (RequiresHIL from a rules step, k9x.hil.task/v1).
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Dict, List, Optional

REQUIRED = {"invoice": ["invoice_number", "invoice_date", "seller_name", "total_amount"]}


def _num(v: Any) -> Optional[float]:
    if v is None:
        return None
    s = re.sub(r"[^\d.\-]", "", str(v).replace(",", ""))
    try:
        return float(s)
    except ValueError:
        return None


def _is_date(v: Any) -> bool:
    try:
        date.fromisoformat(str(v).strip()[:10])
        return True
    except ValueError:
        return False


def review(document_type: str, extracted: Any, check: Optional[Dict[str, Any]] = None,
           handwritten: bool = False, grade: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    reasons: List[str] = []
    data = extracted if isinstance(extracted, dict) else {}
    if not data:
        reasons.append("Nothing could be extracted as fields.")
    if handwritten:
        reasons.append("Handwritten: every handwritten document goes to a person (policy), whatever the grade.")
    if grade and grade.get("graded"):
        pct = round(100 * grade["agreement"])
        if grade["level"] != "high":
            reasons.append(f"The two readings agree on {pct}% of the words ({len(grade['uncertain'])} places differ).")
        if grade.get("unsupported_fields"):
            reasons.append("Not found in what was read: " + ", ".join(f.replace("_", " ") for f in grade["unsupported_fields"]) + ".")
    if document_type != "invoice" and data and not any(v not in (None, "", [], {}) for v in data.values()):
        reasons.append("The form's fields came back empty.")
    for f in REQUIRED.get(document_type, []):
        if data and data.get(f) in (None, ""):
            reasons.append(f"Required field missing: {f.replace('_', ' ')}.")
    if document_type == "invoice" and data:
        sub, tax, total = _num(data.get("subtotal")), _num(data.get("tax")), _num(data.get("total_amount"))
        items = data.get("line_items") or []
        amounts = [_num(i.get("amount")) for i in items if isinstance(i, dict)]
        if amounts and sub is not None and None not in amounts and abs(sum(amounts) - sub) > 0.01 * max(1, len(amounts)):
            reasons.append(f"Line items add up to {sum(amounts):,.2f}, but the subtotal says {sub:,.2f}.")
        if sub is not None and total is not None and abs(sub + (tax or 0) - total) > 0.02:
            reasons.append(f"Subtotal {sub:,.2f} + tax {tax or 0:,.2f} is not the total {total:,.2f}.")
        for f in ("invoice_date", "due_date"):
            if data.get(f) and not _is_date(data[f]):
                reasons.append(f"{f.replace('_', ' ').capitalize()} is not a clear date: {data[f]}.")
    if check and check.get("checked") and check.get("right", 0) < check.get("total", 0):
        wrong = [r["field"].replace("_", " ") for r in check.get("fields", []) if not r["match"]]
        reasons.append("Differs from the answer key: " + ", ".join(wrong) + ".")
    return {"needs_review": bool(reasons), "reasons": reasons}
