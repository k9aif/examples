# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
Pre-screening for a static document set (the Find pages packet).

A static packet does not change between runs, so it is screened once, through the same governed flow as always
(Router -> EmbeddingOrchestrator -> embedding_squad: Granite Docling reads every page, k9x Shield and Granite
Guardian screen the text), and the result is recorded in the packet's manifest (samples/packet/truth.json,
"screening") with a SHA-256 fingerprint of every page image.

At start-up the app recomputes the fingerprints. All match: the pages are exactly the ones screened, so the read and
screen step is skipped and the pages are only indexed. Any page added, removed or changed: the record does not apply,
and the whole packet is screened again before indexing. A record is written only after a screening run passed.

    python -m intake.prescreen        # screen the packet now and write the record (a few minutes)
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple


def fingerprints(images: List[str]) -> Dict[str, str]:
    """page file name -> sha256 of its bytes."""
    out = {}
    for p in images:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        out[Path(p).name] = h.hexdigest()
    return out


def verify(record: Dict[str, Any] | None, images: List[str]) -> Tuple[str, List[str]]:
    """("verified", []) when every page matches the record; ("missing", []) with no record; ("changed", pages) when
    pages were added, removed or changed since the screening."""
    if not record or not record.get("screened") or not record.get("pages"):
        return "missing", []
    recorded: Dict[str, str] = record["pages"]
    now = fingerprints(images)
    changed = sorted(n for n in set(recorded) | set(now) if recorded.get(n) != now.get(n))
    return ("verified", []) if not changed else ("changed", changed)


def write_record(truth_path: Path, images: List[str], guards: List[str], framework: str) -> Dict[str, Any]:
    """Record a passed screening in the manifest. Called only after the governed flow completed."""
    truth = json.loads(truth_path.read_text())
    truth["screening"] = {
        "screened": True,
        "screened_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "screened_by": guards,
        "k9_aif": framework,
        "how": "Granite Docling read every page; the text passed k9x Shield and Granite Guardian (embedding_squad)",
        "pages": fingerprints(images),
    }
    truth_path.write_text(json.dumps(truth, indent=2) + "\n")
    return truth["screening"]


def main() -> int:
    import importlib.metadata as md
    from . import documents, runtime
    images = documents.packet_images()
    print(f"Screening {len(images)} pages through the governed flow (a few minutes)...")
    out = documents.index_packet(force_screen=True)
    if out.get("status") != "completed":
        print(f"NOT recorded: {out.get('status')}: {out.get('reason')}")
        return 1
    cfg = runtime.orchestrator().config
    shield = ((cfg.get("security") or {}).get("shield") or {})
    guardian = ((cfg.get("governance") or {}).get("guardian") or {})
    guards = [f"k9x Shield ({', '.join((shield.get('ingress') or {}).get('checks', []))})",
              f"Granite Guardian ({guardian.get('model')})"]
    rec = write_record(documents.PACKET / "truth.json", images, guards, md.version("k9-aif"))
    print(f"Recorded: {len(rec['pages'])} pages screened at {rec['screened_at']} by {'; '.join(guards)} "
          f"in {out.get('seconds')} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
