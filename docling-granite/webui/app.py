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
from intake.runtime import load_env, orchestrator, page_image, run_document   # noqa: E402
from intake.scoring import score                       # noqa: E402

load_env()
STATIC = Path(__file__).resolve().parent / "static"
SAMPLES = ROOT / "samples"
UPLOADS = ROOT / "runtime" / "uploads"
COOKIE = "k9x_docling_visitor"
BASE_PATH = "/" + os.environ.get("BASE_PATH", "").strip().strip("/") if os.environ.get("BASE_PATH", "").strip("/ ") else ""

CATEGORIES = {   # the dropdown's groups, in order; a sample's `set` in samples/index.json picks its group
    "invoices": "Invoices", "scanned": "Scanned and photographed", "poisoned": "Poisoned invoices (attacks)",
    "claims": "Insurance claims", "medical": "Medical claim forms", "documents": "Tables, charts and images",
}


def _flag(name: str, default: str = "") -> str:
    return str(os.environ.get(name, default)).split("#")[0].strip()


UPLOADS_ENABLED = _flag("UPLOADS_ENABLED", "true").lower() == "true"
UPLOAD_MAX_MB = float(_flag("UPLOAD_MAX_MB", "5") or 5)
UPLOAD_MAX_PAGES = int(_flag("UPLOAD_MAX_PAGES", "3") or 3)
UPLOAD_TYPES = {t.strip().lower() for t in _flag("UPLOAD_TYPES", "pdf,png,jpg,jpeg").split(",") if t.strip()}


def samples() -> Dict[str, Dict[str, Any]]:
    return {s["id"]: s for s in json.loads((SAMPLES / "index.json").read_text())}


def run_job(spec: Dict[str, Any]) -> Dict[str, Any]:
    """One job, in the worker thread: the governed flow, then (for a sample) the answer-key check."""
    path, image = Path(spec["path"]), Path(spec["image"]) if spec.get("image") else None
    if image is None:
        image = page_image(path, Path(spec["work_dir"]), UPLOAD_MAX_PAGES)
    out = run_document(path, spec.get("document_type", "invoice"), image=image, work_dir=Path(spec["work_dir"]))
    result: Dict[str, Any] = {"status": out["status"], "seconds": out.get("seconds"), "reason": out.get("reason")}
    parse, extract = out.get("parse") or {}, out.get("extract") or {}
    if parse:
        result["docling"] = {"seconds": parse.get("seconds"), "markdown": parse.get("markdown") or ""}
    if extract:
        result["vision"] = {"ms": extract.get("latency_ms"), "json": extract.get("output")}
    truth = spec.get("truth")
    if truth:
        result["expected"] = {"outcome": truth.get("expected"), "why": truth.get("why")}
        if extract:
            result["check"] = score(extract.get("output"), truth)
    return result


def cleanup(spec: Dict[str, Any]) -> None:
    if spec.get("upload_dir"):
        shutil.rmtree(spec["upload_dir"], ignore_errors=False)


QUEUE = JobQueue(run_job, cleanup)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    orchestrator()                                   # fail at start-up, not on the first visitor's job
    QUEUE.start()
    yield
    await QUEUE.stop()


api = FastAPI(title="Docling + IBM Granite, governed by K9-AIF", lifespan=lifespan)


def _visitor(request: Request) -> str:
    return request.cookies.get(COOKIE) or ""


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


@api.get("/api/queue")
def queue_status():
    return QUEUE.snapshot()


@api.post("/api/jobs")
async def submit(request: Request, sample_id: Optional[str] = Form(None), file: Optional[UploadFile] = File(None)):
    visitor = _visitor(request)
    if not visitor:
        raise HTTPException(400, "Please reload the page.")
    if file is not None and file.filename:
        spec = await _upload_spec(file)
    elif sample_id:
        s = samples().get(sample_id)
        if not s:
            raise HTTPException(404, "No such sample.")
        doc = SAMPLES / (s.get("pdf") or s["image"])
        spec = {"title": s["title"], "path": str(doc), "image": str(SAMPLES / s["image"]),
                "document_type": s.get("document_type", "invoice"),
                "truth": json.loads((SAMPLES / s["truth"]).read_text()) if s.get("truth") else None,
                "work_dir": str(ROOT / "runtime")}
    else:
        raise HTTPException(400, "Pick a sample or choose a file.")
    try:
        job = QUEUE.submit(visitor, spec)
    except QueueRefused as exc:
        if spec.get("upload_dir"):
            shutil.rmtree(spec["upload_dir"], ignore_errors=True)
        return JSONResponse({"refused": str(exc)}, status_code=429)
    return QUEUE.view(job)


async def _upload_spec(file: UploadFile) -> Dict[str, Any]:
    if not UPLOADS_ENABLED:
        raise HTTPException(403, "Uploads are off on this page; pick a sample.")
    ext = Path(file.filename).suffix.lower().lstrip(".")
    if ext not in UPLOAD_TYPES:
        raise HTTPException(400, f"Only {', '.join(sorted(UPLOAD_TYPES))} files.")
    data = await file.read(int(UPLOAD_MAX_MB * 1024 * 1024) + 1)
    if len(data) > UPLOAD_MAX_MB * 1024 * 1024:
        raise HTTPException(400, f"The file is over {UPLOAD_MAX_MB:g} MB.")
    d = UPLOADS / secrets.token_hex(8)
    d.mkdir(parents=True)
    path = d / f"upload.{ext}"
    path.write_bytes(data)
    try:
        page_image(path, d, UPLOAD_MAX_PAGES)            # refuses too many pages before the job is queued
    except Exception as exc:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, f"Can't read that file: {exc}")
    return {"title": f"Your upload ({Path(file.filename).name[:60]})", "path": str(path), "image": None,
            "document_type": "invoice", "truth": None, "work_dir": str(d), "upload_dir": str(d)}


def _own(request: Request, job_id: str) -> Dict[str, Any]:
    job = QUEUE.jobs.get(job_id)
    if not job or job["visitor"] != _visitor(request):
        raise HTTPException(404, "No such job (results are kept for an hour, for the visitor who ran it).")
    return job


@api.get("/api/jobs/{job_id}")
def job_status(request: Request, job_id: str):
    return QUEUE.view(_own(request, job_id))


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
