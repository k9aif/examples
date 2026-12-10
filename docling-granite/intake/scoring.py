# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
The page's scorecard: the extracted fields against a sample's answer key. Display code, not part of the intake
squad: it runs after the flow on values the squad already screened, and its result goes to no model.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List


def _norm(v: Any) -> str:
    """Compare as a person would: case, spaces, currency signs and thousands separators don't matter."""
    if v is None:
        return ""
    s = str(v).strip().lower().replace(",", "")
    s = re.sub(r"^[$£€]|\s+", "", s)
    try:
        return f"{float(s):.2f}"
    except ValueError:
        return s


def score(extracted: Any, truth: Dict[str, Any]) -> Dict[str, Any]:
    expected = (truth or {}).get("fields") or {}
    if not expected:
        return {"checked": False, "reason": "no answer key (an uploaded document)"}
    got = extracted if isinstance(extracted, dict) else {}
    rows: List[Dict[str, Any]] = [{"field": k, "expected": v, "extracted": got.get(k), "match": _norm(v) == _norm(got.get(k))}
                                  for k, v in expected.items()]
    return {"checked": True, "fields": rows, "right": sum(r["match"] for r in rows), "total": len(rows),
            "line_items": {"expected": len(truth.get("line_items") or []), "extracted": len(got.get("line_items") or [])}}
