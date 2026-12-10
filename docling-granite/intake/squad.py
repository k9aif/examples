# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
IntakeSquad: the application's one BaseSquad subclass (K9-AIF's squad-layer pattern). It records which step is
about to run and the document text Granite Docling read, so that when governance stops a step the page can say
where, and show what was read. It changes nothing in the flow; SquadLoader builds it, the orchestrator never names it.
"""

from __future__ import annotations

from typing import Any, Dict, List

from k9_aif_abb.k9_squad.base_squad import BaseSquad


class IntakeSquad(BaseSquad):
    steps_started: List[str]
    document_text: str

    def reset_trace(self) -> None:
        self.steps_started, self.document_text, self.partial = [], "", {}

    def before_step(self, agent_name: str, context: Dict[str, Any]) -> None:
        if not hasattr(self, "steps_started"):
            self.reset_trace()
        self.steps_started.append(agent_name)
        markdown = (context.get("parse") or {}).get("markdown")
        if markdown:
            self.document_text = markdown
        # the steps already done, so a block at a later step can still show what they produced
        self.partial = {k: context[k] for k in ("parse", "extract") if k in context}
