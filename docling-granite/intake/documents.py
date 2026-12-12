# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
What the page asks for, each as one request through the Router (intake/router.py): a document through
document_intake (run_document), indexing the 40-page packet (index_packet), one Find pages question (search_pages).
Plus page_image(), which prepares the image Granite Vision reads.

    python -m intake.documents samples/invoices/INV-7101.pdf
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .router import route
from .runtime import ROOT

PACKET = ROOT / "samples" / "packet"
PACKET_COLLECTION = "fax-packet"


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
