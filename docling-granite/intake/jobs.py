# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Ravi Natarajan
# K9-AIF Framework
"""
The job queue that keeps a public page from overloading the shared models: one job runs at a time, at most
QUEUE_MAX_WAITING wait behind it, each visitor has at most QUEUE_PER_VISITOR jobs in the queue and RATE_PER_MIN
submissions a minute. A full queue refuses at once ("busy, try in a minute"); it never piles up. A job running
longer than JOB_TIMEOUT_S is reported as timed out. Jobs live in memory and are forgotten after an hour; a job's
result is shown only to the visitor who submitted it.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from collections import defaultdict, deque
from typing import Any, Callable, Deque, Dict, List, Optional


class QueueRefused(Exception):
    """The job was not accepted (queue full, too many jobs, too fast); the message says why, for the visitor."""


def _env_int(name: str, default: int) -> int:
    try:
        return int(str(os.environ.get(name, default)).split("#")[0].strip())
    except ValueError:
        return default


class JobQueue:
    def __init__(self, runner: Callable[[Dict[str, Any]], Dict[str, Any]],
                 cleanup: Optional[Callable[[Dict[str, Any]], None]] = None):
        self.runner, self.cleanup = runner, cleanup
        self.max_waiting = _env_int("QUEUE_MAX_WAITING", 5)
        self.per_visitor = _env_int("QUEUE_PER_VISITOR", 1)
        self.rate_per_min = _env_int("RATE_PER_MIN", 4)
        self.timeout_s = _env_int("JOB_TIMEOUT_S", 180)
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self.waiting: Deque[str] = deque()
        self.running: Optional[str] = None
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._wake = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self.done_count = 0

    # ── submit ────────────────────────────────────────────────────────────
    def submit(self, visitor: str, spec: Dict[str, Any]) -> Dict[str, Any]:
        self._forget_old()
        now = time.time()
        hits = self._hits[visitor]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= self.rate_per_min:
            raise QueueRefused(f"Limit is {self.rate_per_min} jobs a minute. Please wait a moment.")
        mine = [j for j in self.jobs.values() if j["visitor"] == visitor and j["state"] in ("queued", "running")]
        if len(mine) >= self.per_visitor:
            raise QueueRefused("You already have a job in the queue. It will finish first.")
        if len(self.waiting) >= self.max_waiting:
            raise QueueRefused(f"Busy: {self.max_waiting} jobs are already waiting. Please try again in a minute.")
        hits.append(now)
        job = {"id": secrets.token_urlsafe(9), "visitor": visitor, "state": "queued", "spec": spec,
               "title": spec.get("title", "document"), "submitted": now, "started": None, "finished": None,
               "result": None}
        self.jobs[job["id"]] = job
        self.waiting.append(job["id"])
        self._wake.set()
        return job

    # ── read ──────────────────────────────────────────────────────────────
    def position(self, job_id: str) -> int:
        """0 = running now; 1 = next; ..."""
        if self.running == job_id:
            return 0
        try:
            return list(self.waiting).index(job_id) + 1
        except ValueError:
            return -1

    def view(self, job: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": job["id"], "state": job["state"], "title": job["title"], "position": self.position(job["id"]),
                "waited_s": round((job["started"] or time.time()) - job["submitted"], 1),
                "ran_s": round((job["finished"] or time.time()) - job["started"], 1) if job["started"] else None,
                "result": job["result"]}

    def snapshot(self) -> Dict[str, Any]:
        cur = self.jobs.get(self.running) if self.running else None
        return {"running": {"title": cur["title"], "for_s": round(time.time() - cur["started"], 1)} if cur else None,
                "waiting": len(self.waiting), "max_waiting": self.max_waiting, "done": self.done_count}

    # ── the worker: one job at a time ─────────────────────────────────────
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._work())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _work(self) -> None:
        while True:
            if not self.waiting:
                self._wake.clear()
                await self._wake.wait()
                continue
            job = self.jobs[self.waiting.popleft()]
            self.running, job["state"], job["started"] = job["id"], "running", time.time()
            try:
                job["result"] = await asyncio.wait_for(asyncio.to_thread(self.runner, job["spec"]), self.timeout_s)
            except asyncio.TimeoutError:
                job["result"] = {"status": "error", "reason": f"stopped after {self.timeout_s} s"}
            except Exception as exc:                         # the page shows it; the worker keeps serving
                job["result"] = {"status": "error", "reason": f"{type(exc).__name__}: {exc}"}
            finally:
                job["state"], job["finished"] = "done", time.time()
                self.running = None
                self.done_count += 1
                if self.cleanup:
                    try:
                        self.cleanup(job["spec"])
                    except Exception as exc:                 # an upload left behind is logged, not hidden
                        import logging
                        logging.getLogger("jobs").warning("cleanup failed for %s: %s", job["id"], exc)

    def _forget_old(self) -> None:
        cutoff = time.time() - 3600
        for jid in [j for j, job in self.jobs.items() if job["state"] == "done" and job["finished"] < cutoff]:
            del self.jobs[jid]

    def mine(self, visitor: str) -> List[Dict[str, Any]]:
        return [self.view(j) for j in self.jobs.values() if j["visitor"] == visitor]
