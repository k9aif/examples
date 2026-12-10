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
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = Path(__file__).resolve().parent / "agents"
CONFIG_PATH = ROOT / "config" / "config.yaml"

_ORCH = None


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
    return orchestrator().execute_flow(payload)


if __name__ == "__main__":
    doc = Path(sys.argv[1]).resolve()
    result = run_document(doc)
    print(json.dumps(result, indent=2, default=str)[:6000])
