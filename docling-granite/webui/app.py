# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
The page: pick a sample (or upload a document), watch it run through the governed squad, see the extracted table
and JSON, download the JSON. Runs locally with ./run.sh at /, and in the container under BASE_PATH
(/docling-granite on examples.k9x.ai). Every link on the page is relative, so both work unchanged.

    uvicorn webui.app:app
"""

from __future__ import annotations

import html
import itertools
import json
import os
import secrets
import shutil
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from intake.jobs import JobQueue, QueueRefused          # noqa: E402
from intake.documents import index_packet, packet_truth, page_image, run_document, search_pages  # noqa: E402
from intake.runtime import load_env, orchestrator       # noqa: E402
from intake.page_index import CollectionMissing         # noqa: E402
from intake.explain import explain                     # noqa: E402
from intake.grading import grade                       # noqa: E402
from intake.review import review                       # noqa: E402
from intake.scoring import score                       # noqa: E402

load_env()
STATIC = Path(__file__).resolve().parent / "static"
SAMPLES = ROOT / "samples"
UPLOADS = ROOT / "runtime" / "uploads"
COOKIE = "k9x_docling_visitor"
BASE_PATH = "/" + os.environ.get("BASE_PATH", "").strip().strip("/") if os.environ.get("BASE_PATH", "").strip("/ ") else ""

CATEGORIES = {   # the dropdown's groups, in order; a sample's `set` in samples/index.json picks its group
    "invoices": "Invoices", "handwritten": "Handwritten completed forms", "scanned": "Scanned and photographed",
    "poisoned": "Poisoned invoices (attacks)",
    "claims": "Insurance claims", "medical": "Medical claim forms", "documents": "Tables, charts and images",
}


def _flag(name: str, default: str = "") -> str:
    return str(os.environ.get(name, default)).split("#")[0].strip()


UPLOADS_ENABLED = _flag("UPLOADS_ENABLED", "true").lower() == "true"
UPLOAD_MAX_MB = float(_flag("UPLOAD_MAX_MB", "5") or 5)
UPLOAD_MAX_PAGES = int(_flag("UPLOAD_MAX_PAGES", "3") or 3)
UPLOAD_TYPES = {t.strip().lower() for t in _flag("UPLOAD_TYPES", "pdf,png,jpg,jpeg").split(",") if t.strip()}


_JOB_SEQ = itertools.count(1)


def job_dir() -> Path:
    """A fresh folder for one job's files, named job-000001, job-000002, ...: plain names, because Granite Guardian
    reads every string of an agent's payload, file paths included, and a random token in a path (a hex id) can read
    as suspicious to it (measured: 1 in 12 random hex names was refused, 0 in 12 sequential names)."""
    d = UPLOADS / f"job-{next(_JOB_SEQ):06d}"
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    return d


def samples() -> Dict[str, Dict[str, Any]]:
    """The dropdown's samples, plus every page of the Find pages packet (PKT-p01..p40: not in the dropdown, run by
    "Extract this page"). A packet invoice has its invoice's ground truth; other pages have none."""
    out = {s["id"]: s for s in json.loads((SAMPLES / "index.json").read_text())}
    for p in packet_truth()["pages"]:
        kind = "invoice" if p["type"] == "invoice" else "form"
        out[f"PKT-p{p['page']:02d}"] = {
            "id": f"PKT-p{p['page']:02d}", "set": "handwritten" if p["type"] == "handwritten_note" else "packet",
            "title": f"Fax packet, page {p['page']}", "document_type": kind, "pdf": None, "image": p["image"],
            "truth": f"invoices/{p['invoice']}.truth.json" if p.get("invoice") else None}
    return out


def run_job(spec: Dict[str, Any]) -> Dict[str, Any]:
    """One job, in the worker thread: the governed flow, then (for a sample) the answer-key check."""
    path, image = Path(spec["path"]), Path(spec["image"]) if spec.get("image") else None
    if image is None:
        image = page_image(path, Path(spec["work_dir"]), UPLOAD_MAX_PAGES)
    # the second reading (VerifyAgent) only where there is no answer key: handwritten pages and uploads
    second = bool(spec.get("handwritten")) or not spec.get("truth")
    out = run_document(path, spec.get("document_type", "invoice"), image=image, work_dir=Path(spec["work_dir"]),
                       second_reading=second)
    result: Dict[str, Any] = {"status": out["status"], "seconds": out.get("seconds"), "reason": out.get("reason")}
    parse, extract = out.get("parse") or {}, out.get("extract") or {}
    if parse:
        # Docling's Markdown escapes &, < and > as HTML entities; the page escapes text itself, so unescape once here
        result["docling"] = {"seconds": parse.get("seconds"), "markdown": html.unescape(parse.get("markdown") or "")}
    if extract:
        result["vision"] = {"ms": extract.get("latency_ms"), "json": extract.get("output")}
    truth = spec.get("truth")
    if truth:
        result["expected"] = {"outcome": truth.get("expected"), "why": truth.get("why")}
        if extract:
            result["check"] = score(extract.get("output"), truth)
    if out["status"] == "blocked":
        result["why"] = explain(out.get("reason"), html.unescape(out.get("document_text") or ""), out.get("steps_started") or [],
                                orchestrator().config)
    verify = out.get("verify") or {}
    if verify and parse:
        result["grade"] = grade(result["docling"]["markdown"], verify.get("output") or "", extract.get("output"))
        result["vision_text"] = (verify.get("output") or "")[:6000]
        result["verify_ms"] = verify.get("latency_ms")
    if extract:
        result["review"] = review(spec.get("document_type", "invoice"), extract.get("output"), result.get("check"),
                                  handwritten=bool(spec.get("handwritten")), grade=result.get("grade"))
    return result


def cleanup(spec: Dict[str, Any]) -> None:
    if spec.get("upload_dir"):
        shutil.rmtree(spec["upload_dir"], ignore_errors=False)


QUEUE = JobQueue(run_job, cleanup)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    orchestrator()                                   # fail at start-up, not on the first visitor's job
    import threading
    threading.Thread(target=_index_packet, daemon=True).start()   # Find pages: index the packet once, in the background
    QUEUE.start()
    yield
    await QUEUE.stop()


api = FastAPI(title="Docling + IBM Granite, governed by K9-AIF", lifespan=lifespan)


def _visitor(request: Request) -> str:
    return request.cookies.get(COOKIE) or ""


def _session_ref(visitor: str) -> str:
    """A short fingerprint of the visitor's session for the page; never the session id itself."""
    import hashlib
    return hashlib.sha256(visitor.encode()).hexdigest()[:8] if visitor else ""


def _with_visitor(request: Request, resp: Response) -> Response:
    if not request.cookies.get(COOKIE):
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        resp.set_cookie(COOKIE, secrets.token_urlsafe(16), httponly=True, samesite="lax", secure=secure,
                        path=BASE_PATH or "/", max_age=86400)
    return resp


@api.get("/", response_class=HTMLResponse)
def page(request: Request):
    resp = HTMLResponse((STATIC / "index.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})
    return _with_visitor(request, resp)


@api.get("/health")
def health():
    return {"status": "ok"}


_ABOUT: Dict[str, Any] = {"at": 0.0, "data": None}


@api.get("/api/about")
def about():
    """What is running, read from the running system (cached a minute): the versions, and the governance that
    applies to every agent (from the loaded config, not a description of it), with Guardian's reachability."""
    import importlib.metadata as md
    import time
    import requests
    if _ABOUT["data"] and time.time() - _ABOUT["at"] < 60:
        return _ABOUT["data"]
    cfg = orchestrator().config
    shield = ((cfg.get("security") or {}).get("shield") or {})
    guardian = ((cfg.get("governance") or {}).get("guardian") or {})
    g_url = ((cfg.get("ollama") or {}).get("base_url") or "").rstrip("/")
    g_model = guardian.get("model")
    reachable = False
    try:
        tags = requests.get(g_url + "/api/tags", timeout=3).json()
        reachable = any(m.get("name") == g_model for m in tags.get("models", []))
    except Exception:
        reachable = False
    docling = None
    try:
        base = os.environ.get("DOCLING_URL", "").split("#")[0].strip().rstrip("/")
        docling = requests.get(base + "/version", timeout=3).json().get("docling-serve")
    except Exception:
        docling = None
    data = {
        "app": os.environ.get("APP_VERSION", "local"),
        "k9_aif": md.version("k9-aif"),
        "docling_serve": docling,
        "docling_model": os.environ.get("DOCLING_VLM_PRESET", "").split("#")[0].strip(),
        "vision_model": ((cfg.get("inference") or {}).get("llm_factory") or {}).get("models", {}).get("vision"),
        "shield": {"on": bool(shield.get("enabled")), "ingress": (shield.get("ingress") or {}).get("checks", []),
                   "egress": (shield.get("egress") or {}).get("checks", [])},
        "guardian": {"on": bool(guardian.get("enabled")), "model": g_model,
                     "on_unavailable": guardian.get("on_unavailable"), "reachable": reachable},
    }
    _ABOUT.update(at=time.time(), data=data)
    return data


@api.get("/api/samples")
def list_samples():
    groups: Dict[str, Any] = {}
    for s in samples().values():
        groups.setdefault(s["set"], []).append({"id": s["id"], "title": s["title"],
                                                "image": f"samples/{s['image']}", "pdf": s.get("pdf") and f"samples/{s['pdf']}"})
    return {"categories": [{"key": k, "label": v, "samples": groups[k]} for k, v in CATEGORIES.items() if k in groups],
            "uploads": {"enabled": UPLOADS_ENABLED, "max_mb": UPLOAD_MAX_MB, "max_pages": UPLOAD_MAX_PAGES,
                        "types": sorted(UPLOAD_TYPES)}}


@api.get("/samples/{name:path}")
def sample_file(name: str):
    f = (SAMPLES / name).resolve()
    if SAMPLES.resolve() not in f.parents or not f.is_file() or f.suffix.lower() not in (".pdf", ".png", ".jpg"):
        raise HTTPException(404)
    return FileResponse(f, headers={"Cache-Control": "public, max-age=3600"})


DIAGRAMS = Path(__file__).resolve().parent / "diagrams"
DIAGRAM_TYPES = {".svg": "image/svg+xml", ".mmd": "text/plain; charset=utf-8"}


@api.get("/diagrams/{name}")
def diagram_file(name: str):
    """The Production tab's AWS diagram: the SVG it shows, and its Mermaid source to download and customize."""
    f = (DIAGRAMS / name).resolve()
    if f.parent != DIAGRAMS or not f.is_file() or f.suffix.lower() not in DIAGRAM_TYPES:
        raise HTTPException(404)
    headers = {"Cache-Control": "public, max-age=3600"}
    if f.suffix.lower() == ".mmd":
        headers["Content-Disposition"] = f'attachment; filename="{f.name}"'
    return FileResponse(f, media_type=DIAGRAM_TYPES[f.suffix.lower()], headers=headers)


# Find pages: Granite Embedding over one built-in 40-page packet (no uploads). At start the packet goes through the
# governed embedding_squad: Granite Docling reads each page, k9x Shield and Granite Guardian screen the text, and only
# then Granite Embedding indexes it. Each question runs the same squad (action search); the answer is checked against
# the packet's page types (ground truth).
_PACKET: Dict[str, Any] = {"ready": False, "state": "starting", "pages": 0, "ms": None, "seconds": None,
                           "error": None, "blocked": None}


def _index_packet() -> None:
    import threading
    import time
    if getattr(_index_packet, "_running", False):
        return
    _index_packet._running = True
    _PACKET.update(ready=False, state="indexing", error=None, blocked=None)
    try:
        for attempt in range(30):                    # Docling Serve or the embedding service may still be starting
            try:
                r = index_packet()
            except Exception as exc:
                _PACKET.update(state="waiting", error=f"{type(exc).__name__}: {exc}"[:200])
                time.sleep(min(60, 5 * (attempt + 1)))
                continue
            if r["status"] == "blocked":             # a governance decision: fail closed, nothing indexed, no retry
                _PACKET.update(state="blocked", blocked={"reason": r.get("reason"), "step": (r.get("steps_started") or [None])[-1]},
                               seconds=r.get("seconds"))
                return
            idx = r.get("index") or {}
            _PACKET.update(ready=True, state="ready", pages=idx.get("pages", 0), ms=idx.get("ms"), seconds=r.get("seconds"),
                           read_s=(r.get("read") or {}).get("seconds"), prescreen=r.get("prescreen"), error=None)
            return
    finally:
        _index_packet._running = False


def _reindex_in_background() -> None:
    import threading
    _PACKET.update(ready=False, state="screening")
    threading.Thread(target=_index_packet, daemon=True).start()


@api.get("/api/packet")
def packet():
    t = packet_truth()
    return {"title": t["title"], "index": _PACKET,
            "pages": [{"page": p["page"], "thumb": f"samples/{p['thumb']}", "image": f"samples/{p['image']}"} for p in t["pages"]],
            "questions": [{"id": q["id"], "text": q["text"]} for q in t["questions"]]}


@api.post("/api/packet/search")
def packet_search(question_id: str = Form(...)):
    t = packet_truth()
    q = next((x for x in t["questions"] if x["id"] == question_id), None)
    if not q:
        raise HTTPException(400, "Pick one of the questions.")
    if not _PACKET["ready"]:
        raise HTTPException(503, "The packet is still being screened and indexed; try again in a moment.")
    want = [p["page"] for p in t["pages"] if p["type"] in q["types"]]
    try:
        out = search_pages(q["text"], top_k=max(5, len(want)))
    except CollectionMissing:                        # the embedding service restarted: screen and index again
        _reindex_in_background()
        raise HTTPException(503, "The packet is being screened and indexed again; try again in a few minutes.")
    if out["status"] != "completed":
        return {"question": q["text"], "status": out["status"], "reason": out.get("reason"), "seconds": out.get("seconds")}
    found = out["find"]
    pages = {p["page"]: p for p in t["pages"]}
    results = [{"page": r["page"], "score": r["score"], "title": pages[r["page"]]["title"],
                "type": pages[r["page"]]["type"], "answer": r["page"] in want,
                "extract": f"PKT-p{r['page']:02d}"} for r in found["results"]]
    top = {r["page"] for r in results[:len(want)]}
    return {"question": q["text"], "status": "completed", "seconds": out["seconds"], "search_ms": found["ms"],
            "results": results, "answer_pages": want,
            "eval": {"found": len(top & set(want)), "of": len(want)},
            "index": {"pages": _PACKET["pages"], "ms": _PACKET["ms"], "seconds": _PACKET["seconds"]}}


@api.get("/api/queue")
def queue_status(request: Request):
    snap = QUEUE.snapshot()
    visitor = _visitor(request)
    snap["you"] = {"session": _session_ref(visitor), "jobs": len(QUEUE.mine(visitor)) if visitor else 0}
    return snap


@api.post("/api/jobs")
async def submit(request: Request, sample_id: Optional[str] = Form(None), file: Optional[UploadFile] = File(None),
                 document_type: Optional[str] = Form(None)):
    visitor = _visitor(request)
    if not visitor:
        raise HTTPException(400, "Please reload the page.")
    if file is not None and file.filename:
        spec = await _upload_spec(file, "invoice" if document_type == "invoice" else "form")
        spec["handwritten"] = document_type == "handwritten"
    elif sample_id:
        s = samples().get(sample_id)
        if not s:
            raise HTTPException(404, "No such sample.")
        # The squad sees the document only: copied to a neutral name in a job folder, so neither the sample's
        # folder ("poisoned/") nor its name can tell governance anything the document itself doesn't.
        src_doc, src_img = SAMPLES / (s.get("pdf") or s["image"]), SAMPLES / s["image"]
        d = job_dir()
        doc = d / ("document" + src_doc.suffix.lower())
        img = d / ("page" + src_img.suffix.lower())
        shutil.copyfile(src_doc, doc)
        shutil.copyfile(src_img, img)
        spec = {"title": s["title"], "path": str(doc), "image": str(img),
                "document_type": s.get("document_type", "invoice"),
                "truth": json.loads((SAMPLES / s["truth"]).read_text()) if s.get("truth") else None,
                "handwritten": s["set"] == "handwritten", "work_dir": str(d), "upload_dir": str(d)}
    else:
        raise HTTPException(400, "Pick a sample or choose a file.")
    try:
        job = QUEUE.submit(visitor, spec)
        job_view = QUEUE.view(job)
        job_view["session"] = _session_ref(visitor)
    except QueueRefused as exc:
        if spec.get("upload_dir"):
            shutil.rmtree(spec["upload_dir"], ignore_errors=True)
        return JSONResponse({"refused": str(exc)}, status_code=429)
    return job_view


async def _upload_spec(file: UploadFile, document_type: str = "form") -> Dict[str, Any]:
    if not UPLOADS_ENABLED:
        raise HTTPException(403, "Uploads are off on this page; pick a sample.")
    ext = Path(file.filename).suffix.lower().lstrip(".")
    if ext not in UPLOAD_TYPES:
        raise HTTPException(400, f"Only {', '.join(sorted(UPLOAD_TYPES))} files.")
    data = await file.read(int(UPLOAD_MAX_MB * 1024 * 1024) + 1)
    if len(data) > UPLOAD_MAX_MB * 1024 * 1024:
        raise HTTPException(400, f"The file is over {UPLOAD_MAX_MB:g} MB.")
    d = job_dir()
    path = d / f"document.{ext}"
    path.write_bytes(data)
    try:
        page_image(path, d, UPLOAD_MAX_PAGES)            # refuses too many pages before the job is queued
    except Exception as exc:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, f"Can't read that file: {exc}")
    return {"title": f"Your upload ({Path(file.filename).name[:60]})", "path": str(path), "image": None,
            "document_type": document_type, "truth": None, "work_dir": str(d), "upload_dir": str(d)}


def _own(request: Request, job_id: str) -> Dict[str, Any]:
    job = QUEUE.jobs.get(job_id)
    if not job or job["visitor"] != _visitor(request):
        raise HTTPException(404, "No such job (results are kept for an hour, for the visitor who ran it).")
    return job


@api.get("/api/jobs/{job_id}")
def job_status(request: Request, job_id: str):
    view = QUEUE.view(_own(request, job_id))
    view["session"] = _session_ref(_visitor(request))
    return view


@api.get("/api/jobs/{job_id}/json")
def job_json(request: Request, job_id: str):
    job = _own(request, job_id)
    data = ((job.get("result") or {}).get("vision") or {}).get("json")
    if data is None:
        raise HTTPException(404, "This job has no extracted JSON.")
    name = "".join(c if c.isalnum() or c in "-_" else "-" for c in job["title"])[:60].strip("-") or "document"
    return Response(json.dumps(data, indent=2), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}.json"'})


class _StripBasePath:
    """examples.k9x.ai/docling-granite/api/jobs reaches the app as /api/jobs (the tunnel keeps the prefix).
    The bare prefix redirects to prefix + "/" so the page's relative links resolve under it."""

    def __init__(self, inner, base: str):
        self.inner, self.base = inner, base

    async def __call__(self, scope, receive, send):
        if self.base and scope["type"] == "http" and scope["path"] == self.base:
            await send({"type": "http.response.start", "status": 308,
                        "headers": [(b"location", (self.base + "/").encode())]})
            await send({"type": "http.response.body", "body": b""})
            return
        if self.base and scope["type"] in ("http", "websocket") and scope["path"].startswith(self.base + "/"):
            scope = dict(scope, path=scope["path"][len(self.base):] or "/")
            scope["raw_path"] = scope["path"].encode()
        await self.inner(scope, receive, send)


app = _StripBasePath(api, BASE_PATH)
