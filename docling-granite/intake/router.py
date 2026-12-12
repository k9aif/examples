# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
The Router: every request enters here. Router -> Orchestrator -> Squad -> Agent.

The Router is the framework's K9EventRouter (no subclass: this app adds no routing behaviour); this module only
wires it. The routes themselves are in config/router.yaml (event_type -> orchestrator):

    docling.intake        -> IntakeOrchestrator      a document through document_intake
    docling.packet.index  -> EmbeddingOrchestrator   read, screen and index the packet
    docling.pages.find    -> EmbeddingOrchestrator   one Find pages question

router.messaging: off (k9-aif 1.38.0). The Router, the orchestrators, the squads and the agents run in this one
process, so route() calls the orchestrator the route names and returns its result. No Kafka.

router.messaging: on (production, separate services; production-design.md). The Router publishes each event to
its route's topic and returns an acknowledgement, not the result; each orchestrator runs in its own process and
consumes its topic. That needs, besides the YAML change (a topic per route; from k9-aif 1.39.0 K9EventRouter
refuses to start when a route has none, and `k9aif inspect` K9-RTR-001 reports it): a message bus given to the
Router, the orchestrators started as consumers instead of registered here, and a results store the page reads
(Redis in the production design). This module refuses to start with messaging on until those are in place, rather than failing
on the first request.
"""

from __future__ import annotations

from typing import Any, Dict

from .runtime import embedding_orchestrator, orchestrator

_ROUTER = None


def router():
    """Built once per process: K9EventRouter, with the orchestrators router.yaml names registered."""
    global _ROUTER
    if _ROUTER is None:
        from k9_aif_abb.k9_core.router.k9_event_router import K9EventRouter
        base = orchestrator()
        r = K9EventRouter(config=base.config, governance=base.governance)
        if r.messaging_enabled():
            raise RuntimeError(
                "config/router.yaml sets router.messaging: on. This app runs everything in one process and the "
                "page waits for each result; with messaging on the Router only publishes and acknowledges. Set "
                "messaging: off, or build the production path first (message bus, orchestrator consumers, a "
                "results store): see production-design.md.")
        r.register_orchestrator("IntakeOrchestrator", base)
        r.register_orchestrator("EmbeddingOrchestrator", embedding_orchestrator())
        r.check_routes()                                 # every route's orchestrator registered, or refuse to start
        _ROUTER = r
    return _ROUTER


def route(event_type: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Enter through the Router: admit() (the trusted edge; this demo's visitors are anonymous), then route()."""
    r = router()
    return r.route(r.admit({"event_type": event_type, **payload}))
