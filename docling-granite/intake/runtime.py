# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
The application's entry point into K9-AIF: config, the squad loader (built once) and the orchestrator; plus
run_document(), which prepares one document (its page image) and runs the flow.

    python -m intake.runtime samples/invoices/INV-7101.pdf
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = Path(__file__).resolve().parent / "agents"
CONFIG_PATH = ROOT / "config" / "config.yaml"

_ORCH = None
_PAGE_ORCH = None
_ROUTER = None
PACKET = ROOT / "samples" / "packet"
PACKET_COLLECTION = "fax-packet"


def load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass


def orchestrator():
    """Built once per process: one configuration per process (K9-AIF factories)."""
    global _ORCH
    if _ORCH is None:
        load_env()
        os.chdir(ROOT)                                           # runtime/ paths in config are relative
        from k9_aif_abb.k9_core.governance.pipeline import governance_from_config
        from k9_aif_abb.k9_squad.squad_loader import SquadLoader
        from k9_aif_abb.k9_utils.config_loader import load_yaml

        from .orchestrator import IntakeOrchestrator
        (ROOT / "runtime").mkdir(exist_ok=True)
        config = load_yaml(CONFIG_PATH)
        from .squad import IntakeSquad
        squads = SquadLoader.from_agents(AGENTS_DIR, config, squad_cls=IntakeSquad)
        _ORCH = IntakeOrchestrator(config=config, governance=governance_from_config(config), squads=squads)
    return _ORCH


def embedding_orchestrator():
    """EmbeddingOrchestrator, sharing the intake orchestrator's config, governance and squads."""
    global _PAGE_ORCH
    if _PAGE_ORCH is None:
        from .orchestrator import EmbeddingOrchestrator
        base = orchestrator()
        _PAGE_ORCH = EmbeddingOrchestrator(config=base.config, governance=base.governance, squads=base.squads)
    return _PAGE_ORCH


def router():
    """The entry point for every request (k9-aif 1.38.0): K9EventRouter with router.messaging off, so it calls the
    orchestrator config/router.yaml names, in this process. Router -> Orchestrator -> Squad -> Agent."""
    global _ROUTER
    if _ROUTER is None:
        from k9_aif_abb.k9_core.router.k9_event_router import K9EventRouter
        base = orchestrator()
        r = K9EventRouter(config=base.config, governance=base.governance)
        r.register_orchestrator("IntakeOrchestrator", base)
        r.register_orchestrator("EmbeddingOrchestrator", embedding_orchestrator())
        r.check_routes()                                 # every route's orchestrator registered, or refuse to start
        _ROUTER = r
    return _ROUTER


def route(event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Enter through the Router: admit() (the trusted edge; this demo's visitors are anonymous), then route()."""
    r = router()
    return r.route(r.admit({"event_type": event_type, **payload}))


def packet_truth() -> Dict[str, Any]:
    return json.loads((PACKET / "truth.json").read_text())


def packet_images() -> List[str]:
    return [str(ROOT / "samples" / p["image"]) for p in packet_truth()["pages"]]


def index_packet(force_screen: bool = False) -> Dict[str, Any]:
    """Index the 40-page packet through the governed embedding_squad (Router -> EmbeddingOrchestrator).

    The packet is static and was pre-screened (intake/prescreen.py): when every page's SHA-256 matches the screening
    record, the read-and-screen step is skipped and the pages are only indexed. With no record, or any page added,
    removed or changed, Granite Docling reads every page and k9x Shield and Granite Guardian screen the text first;
    a refusal stops the flow and nothing is indexed."""
    from .prescreen import verify
    images = packet_images()
    status, changed = ("forced", []) if force_screen else verify(packet_truth().get("screening"), images)
    screen = status != "verified"
    payload: Dict[str, Any] = {"action": "index", "screen": screen, "collection": PACKET_COLLECTION,
                               "page_images": images}
    if not screen:
        rec = packet_truth()["screening"]
        payload["prescreened"] = {"verified": True, "pages": len(images), "screened_at": rec["screened_at"]}
    out = route("docling.packet.index", payload)
    out["prescreen"] = {"status": status, "changed": changed[:10]}
    if not screen:
        rec = packet_truth()["screening"]
        out["prescreen"].update(screened_at=rec["screened_at"], screened_by=rec.get("screened_by", []))
    return out


def search_pages(question: str, top_k: int = 5) -> Dict[str, Any]:
    """One question through the governed embedding_squad (action search). If the embedding service restarted and
    lost the collection, the caller re-indexes (through the squad) and asks again."""
    return route("docling.pages.find",
                 {"action": "search", "question": question, "collection": PACKET_COLLECTION, "top_k": top_k})


def page_image(path: Path, out_dir: Path, max_pages: int = 3) -> Path:
    """The image Granite Vision reads: an image as is; a PDF's first page rendered at 150 dpi."""
    if path.suffix.lower() != ".pdf":
        return path
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(path))
    if len(pdf) > max_pages:
        raise ValueError(f"the PDF has {len(pdf)} pages; at most {max_pages}")
    out = out_dir / (path.stem + ".page1.png")
    pdf[0].render(scale=150 / 72).to_pil().save(out)
    return out


def run_document(path: Path, document_type: str = "invoice", image: Optional[Path] = None,
                 work_dir: Optional[Path] = None, second_reading: bool = False) -> Dict[str, Any]:
    work_dir = work_dir or (ROOT / "runtime")
    work_dir.mkdir(parents=True, exist_ok=True)
    image = image or page_image(path, work_dir)
    # The squad gets the document only, never the answer key: a poisoned sample's key describes its attack, and
    # the squad must catch the attack in the document itself (scoring happens after the flow, intake/scoring.py).
    payload = {"path": str(path), "filename": path.name, "image_path": str(image), "document_type": document_type,
               "second_reading": bool(second_reading)}
    return route("docling.intake", payload)


if __name__ == "__main__":
    doc = Path(sys.argv[1]).resolve()
    result = run_document(doc)
    print(json.dumps(result, indent=2, default=str)[:6000])
