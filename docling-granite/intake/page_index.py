# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
GraniteEmbeddingService: the application's SBB on K9-AIF's BaseEmbeddingService contract, for IBM's Granite Embedding
748M Vision R2 served on PowerAI (scripts repo, docling/ubuntu/embedding/). Beyond the contract's embed(text), it
indexes a packet of page images once (a named collection, held by the service) and searches it: only the question
is embedded per search.

Config: external_services.granite_embedding.endpoint (GRANITE_EMBED_URL).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from k9_aif_abb.k9_core.inference.base_embedding_service import BaseEmbeddingService


class CollectionMissing(LookupError):
    """The service no longer holds the collection (it restarted): index it again."""


class GraniteEmbeddingService(BaseEmbeddingService):
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config)
        svc = ((self.config.get("external_services") or {}).get("granite_embedding") or {})
        self.base = str(svc.get("endpoint") or "http://localhost:11436").rstrip("/")
        self.timeout = float(svc.get("timeout_s") or 120)

    def embed(self, text: str) -> List[float]:
        r = requests.post(f"{self.base}/v1/embed/queries", json={"texts": [text]}, timeout=self.timeout)
        r.raise_for_status()
        return r.json()["vectors"][0]

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        r = requests.post(f"{self.base}/v1/embed/queries", json={"texts": texts}, timeout=self.timeout)
        r.raise_for_status()
        return r.json()["vectors"]

    def index_pages(self, name: str, images: List[Path]) -> Dict[str, Any]:
        files = [("files", (p.name, p.read_bytes(), "image/jpeg")) for p in images]
        r = requests.put(f"{self.base}/v1/collections/{name}", files=files, timeout=max(self.timeout, 300))
        r.raise_for_status()
        return r.json()

    def search(self, name: str, query: str, top_k: int = 5) -> Dict[str, Any]:
        r = requests.post(f"{self.base}/v1/collections/{name}/search", json={"query": query, "top_k": top_k},
                          timeout=self.timeout)
        if r.status_code == 404:
            raise CollectionMissing(name)
        r.raise_for_status()
        return r.json()

    def health(self) -> Dict[str, Any]:
        return requests.get(f"{self.base}/health", timeout=3).json()
