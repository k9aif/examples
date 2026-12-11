# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
IntakeOrchestrator: runs the document_intake squad. It knows only its squad (K9-DEC-002): the squad YAML names the
agents. A governance block (k9x Shield or Granite Guardian refusing a poisoned document) is a decision, reported as
`blocked` with the reason; any other failure is recorded as `error` with the step that failed.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict

from k9_aif_abb.k9_core.orchestration.base_orchestrator import BaseOrchestrator

SQUADS_YAML = Path(__file__).resolve().parent / "squads.yaml"
SQUAD_ID = "document_intake"


class IntakeOrchestrator(BaseOrchestrator):
    layer = "IntakeOrchestrator"

    def execute_flow(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        started = time.monotonic()
        squad = self.squads.load_one(SQUADS_YAML, SQUAD_ID)
        if hasattr(squad, "reset_trace"):
            squad.reset_trace()
        try:
            results = self.execute_squads([squad], payload)
        except PermissionError as exc:
            # a governance decision: say where it stopped and what had been read (IntakeSquad.before_step)
            return {"status": "blocked", "reason": str(exc), "seconds": round(time.monotonic() - started, 1),
                    "steps_started": list(getattr(squad, "steps_started", [])),
                    "document_text": getattr(squad, "document_text", ""),
                    **dict(getattr(squad, "partial", {}))}
        except Exception as exc:                                  # recorded, never passed on as a result
            self.logger.exception("[%s] document_intake failed", self.layer)
            return {"status": "error", "reason": f"{type(exc).__name__}: {exc}",
                    "seconds": round(time.monotonic() - started, 1)}
        out = results.get(SQUAD_ID) or {}
        return {"status": "completed", "seconds": round(time.monotonic() - started, 1), **out}


class EmbeddingOrchestrator(BaseOrchestrator):
    """Runs embedding_squad: index a packet (Granite Docling reads each page, k9x Shield and Granite Guardian screen
    the text, Granite Embedding indexes the screened pages) or answer a question against it (payload ``action``:
    index | search). Knows only its squad (K9-DEC-002)."""

    layer = "EmbeddingOrchestrator"
    SQUAD = "embedding_squad"

    def execute_flow(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        started = time.monotonic()
        squad = self.squads.load_one(SQUADS_YAML, self.SQUAD)
        if hasattr(squad, "reset_trace"):
            squad.reset_trace()
        try:
            results = self.execute_squads([squad], payload)
        except PermissionError as exc:                            # a governance decision: nothing indexed or answered
            return {"status": "blocked", "reason": str(exc), "seconds": round(time.monotonic() - started, 2),
                    "steps_started": list(getattr(squad, "steps_started", []))}
        out = results.get(self.SQUAD) or {}
        return {"status": "completed", "seconds": round(time.monotonic() - started, 2), **out}
