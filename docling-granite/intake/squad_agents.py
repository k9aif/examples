# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
The squad's two agents. Each is a K9-AIF agent, so each call is governed by construction: k9x Shield, then
Granite Guardian, on the way in and on the way out (config.yaml: security.shield, governance.guardian). The squad
YAML names them; the orchestrator never does.

  ParseAgent    DoclingParser (the framework's OOB agent), here under its own class name for the squad.
  ExtractAgent  Granite Vision through llm_invoke with the page image; JSON out (K9JsonOutputFilter).
  VerifyAgent   Granite Vision transcribes the page on its own: a second reading to grade the first by agreement.
"""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any, Dict

from k9_aif_abb.k9_agents.retrieval.docling_parser import DoclingParser
from k9_aif_abb.k9_core.agent.base_agent import BaseAgent
from k9_aif_abb.k9_inference.models.inference_request import InferenceRequest
from k9_aif_abb.k9_utils.llm_invoke import llm_invoke

from .schemas import prompt_for


class ParseAgent(DoclingParser):
    """Granite Docling reads the whole document (Docling Serve, VLM pipeline). Payload: {"path", "filename"}."""

    def __init__(self, config: Any = None, monitor: Any = None, governance: Any = None, **_: Any):
        super().__init__(config=config, monitor=monitor)
        if governance is not None:
            self.governance = governance


class ExtractAgent(BaseAgent):
    """Granite Vision reads the page image and returns the fields as JSON. The payload names the image file
    (`image_path`); the image goes to the model, not through governance, which screens text (k9-aif 1.37.0)."""

    layer = "ExtractAgent"

    def execute(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        image = Path(payload["image_path"])
        mime = mimetypes.guess_type(image.name)[0] or "image/png"
        data_url = f"data:{mime};base64," + base64.b64encode(image.read_bytes()).decode()
        markdown = (payload.get("parse") or {}).get("markdown") or ""
        resp = llm_invoke(self.config, InferenceRequest(
            prompt=prompt_for(payload.get("document_type", "invoice"), markdown),
            images=[data_url], task_type="extraction", temperature=0, max_tokens=2000,
            metadata={"agent": "ExtractAgent"}))
        return {"output": resp.output, "model": resp.model_alias, "latency_ms": resp.latency_ms}


TRANSCRIBE = ("Transcribe all the text on this page exactly as written, line by line, top to bottom. Keep the original "
              "spelling, numbers and punctuation; do not correct, summarise or explain anything. Return only the text.")


class VerifyAgent(BaseAgent):
    """A second, independent reading of the page by Granite Vision, without Granite Docling's text (context_keys: []
    in the squad), so the two readings can disagree; the page grades by where they agree (intake/grading.py)."""

    layer = "VerifyAgent"

    def execute(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        image = Path(payload["image_path"])
        mime = mimetypes.guess_type(image.name)[0] or "image/png"
        data_url = f"data:{mime};base64," + base64.b64encode(image.read_bytes()).decode()
        resp = llm_invoke(self.config, InferenceRequest(
            prompt=TRANSCRIBE, images=[data_url], task_type="extraction", temperature=0, max_tokens=2500,
            metadata={"agent": "VerifyAgent"}))
        return {"output": resp.output, "latency_ms": resp.latency_ms}


class FindPagesAgent(BaseAgent):
    """Ranks the pages of an indexed packet for a question (Granite Embedding 748M Vision R2, through the app's
    GraniteEmbeddingService on K9-AIF's BaseEmbeddingService contract). Only the question is embedded here; the
    pages were indexed once (intake/runtime.py: ensure_packet_index)."""

    layer = "FindPagesAgent"

    def execute(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        from .page_index import GraniteEmbeddingService
        found = GraniteEmbeddingService(self.config).search(payload["collection"], payload["question"],
                                                            int(payload.get("top_k") or 5))
        return {"results": found["results"], "pages": found["pages"], "ms": found["ms"]}
