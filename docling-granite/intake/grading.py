# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
Grading without an answer key: two independent readings of the same page, Granite Docling's and Granite Vision's
(VerifyAgent), compared word by word. Words both read the same are trusted; where they differ, the word is uncertain
and a person should look. For forms and invoices, each extracted field also has to appear in what was read.

The grade tells the reviewer where to look (the uncertain words); it never makes a handwritten document go
straight through: handwriting always goes to a person (intake/review.py).
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Dict, List

HIGH, REVIEW = 0.95, 0.85          # agreement thresholds: straight through / review suggested / HIL review


def _words(text: str) -> List[str]:
    """The words of a reading: Markdown table rules and marks removed, "Sept. 8." and "Sept.8." the same."""
    text = re.sub(r"[|#*_`>]+", " ", text or "")
    text = re.sub(r"\.\s+(?=\d)", ".", text)                       # "Sept. 8" -> "Sept.8"
    return [w for w in re.findall(r"[\w'&$£€.,:/\-]+", text) if re.search(r"[\w&$£€]", w)]


def _norm(w: str) -> str:
    return re.sub(r"[^\w&$£€.]", "", w.lower()).strip(".")


def grade(docling_text: str, vision_text: str, fields: Any = None) -> Dict[str, Any]:
    """Order-free agreement: a table and a list of lines read the same page in different orders, so the words are
    compared as two bags, not two sequences. Each word left over on one side is paired with the closest leftover on
    the other side for display (Docling "1" / Vision "&")."""
    from collections import Counter
    a, b = _words(docling_text), _words(vision_text)
    na, nb = [_norm(w) for w in a], [_norm(w) for w in b]
    if not a or not b:
        return {"graded": False, "reason": "a second reading was not available"}
    ca, cb = Counter(na), Counter(nb)
    agree = sum((ca & cb).values())
    left_a = list((ca - cb).elements())
    left_b = list((cb - ca).elements())
    uncertain: List[Dict[str, str]] = []
    pool = list(left_b)
    for w in left_a:
        best = difflib.get_close_matches(w, pool, n=1, cutoff=0.5)
        if not best and len(w) <= 2:                                   # "&" read as "1": too short to be similar
            best = [x for x in pool if len(x) <= 2][:1]
        if best:
            pool.remove(best[0])
        uncertain.append({"docling": w, "vision": best[0] if best else ""})
    uncertain += [{"docling": "", "vision": w} for w in pool]
    score = agree / max(len(na), len(nb), 1)
    out: Dict[str, Any] = {
        "graded": True, "agreement": round(score, 3), "words": max(len(na), len(nb)), "agreed": agree,
        "uncertain": uncertain[:40],
        "level": "high" if score >= HIGH else "review" if score >= REVIEW else "hil",
    }
    if isinstance(fields, dict):
        seen = set(na) | set(nb)
        unsupported = []
        for k, v in fields.items():
            if k in ("line_items", "tables") or v in (None, "", [], {}) or isinstance(v, (dict, list)):
                continue
            parts = [_norm(t) for t in _words(str(v))]
            if parts and not all(p in seen or any(p in w or w in p for w in seen if len(w) > 2) for p in parts):
                unsupported.append(k)
        out["unsupported_fields"] = unsupported
    return out
