# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
The application's K9-AIF set-up, built once per process: config, governance, the squads (SquadLoader) and the two
orchestrators. Requests do not start here: they enter through the Router (intake/router.py), which calls these
orchestrators; the document and packet calls are in intake/documents.py.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS_DIR = Path(__file__).resolve().parent / "agents"
CONFIG_PATH = ROOT / "config" / "config.yaml"

_ORCH = None
_PAGE_ORCH = None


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
