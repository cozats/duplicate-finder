"""Same-origin API for the Vite proxy and the bundled private web view."""

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from consolidator import consolidate, plan
from filesystem import scan_roots
from media import media_response
from scanner import ScanJob

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
lock = threading.Condition()
scans: dict[str, ScanJob] = {}


def prepare_shutdown():
    # Keep the application alive until a confirmed move has finished. Once
    # closing starts, no new scan or consolidation may pass the same lock.
    with lock:
        app.state.closing = True
        for job in scans.values():
            job.stop()
        lock.wait_for(lambda: all(s.status != "moving" for s in scans.values()))


def require_idle():
    if getattr(app.state, "closing", False):
        raise HTTPException(503, "Duplicate Finder is closing.")
    if any(s.status in {"scanning", "moving"} for s in scans.values()):
        raise HTTPException(409, "Another scan or move is in progress.")


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paths: list[str] = Field(min_length=1, max_length=256)


class ConsolidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    keepers: list[str] = Field(min_length=1)


@app.middleware("http")
async def local_only(request: Request, call_next):
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    site = request.headers.get("sec-fetch-site", "none")
    local = ("127.0.0.1", "localhost", "::1")
    desktop_host = getattr(app.state, "desktop_host", None)
    if (not request.client or request.client.host not in local
            or request.url.hostname not in local
            or (desktop_host and host != desktop_host)
            or (origin and origin != f"http://{host}")
            or site not in ("same-origin", "none")
            or (request.method == "POST" and request.headers.get("x-duplicate-finder") != "1")):
        return JSONResponse({"detail": "Local app requests only."}, status_code=403)
    response = await call_next(request)
    response.headers.update({
        "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; "
                                   "form-action 'none'; object-src 'none'; img-src 'self' data:",
        "Cross-Origin-Resource-Policy": "same-origin",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    })
    return response


def desktop_app(static: Path, token: str, host: str):
    # The token is only handed to our own web view. No credentials in cookies,
    # browser history, access logs, command-line arguments or shared state files.
    app.state.desktop_host = host
    app.mount("/", StaticFiles(directory=static, html=True))
    private = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    private.mount(f"/{token}", app)
    return private


def job_for(scan_id: str, *, complete: bool = False) -> ScanJob:
    job = scans.get(scan_id)
    if not job:
        raise HTTPException(404, "Scan expired. Start a new scan.")
    if complete and job.status != "complete":
        raise HTTPException(409, "That scan is no longer ready for review. Scan again.")
    return job


def member(job: ScanJob, file_id: str):
    item = job.files.get(file_id)
    if item is None:
        raise HTTPException(404, "File is not part of this scan.")
    return item


@app.post("/api/scans")
def start_scan(req: ScanRequest):
    try:
        roots = scan_roots(req.paths)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    with lock:
        require_idle()
        while len(scans) >= 4:
            scans.pop(next(iter(scans)))
        job = ScanJob(roots)
        scans[job.id] = job
        job.start()
    return {"scan_id": job.id}


@app.get("/api/scans/{scan_id}/status")
def scan_status(scan_id: str):
    job = job_for(scan_id)
    return {
        "status": job.status, "phase": job.phase, "error": job.error,
        "scanned": job.scanned, "total": job.total, "unreadable": job.unreadable,
    }


@app.post("/api/scans/{scan_id}/stop")
def stop_scan(scan_id: str):
    job = job_for(scan_id)
    if job.status == "scanning":
        job.stop()
    return {"ok": True}


@app.get("/api/scans/{scan_id}/results")
def scan_results(scan_id: str):
    job = job_for(scan_id, complete=True)
    return {"groups": [[f.public() for f in g] for g in job.results],
            "scanned": job.scanned, "unreadable": job.unreadable}


@app.post("/api/scans/{scan_id}/consolidate")
def do_consolidate(scan_id: str, req: ConsolidateRequest):
    with lock:
        job = job_for(scan_id, complete=True)
        require_idle()
        try:
            moves = plan(job, req.keepers)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        job.status = "moving"
    try:
        return consolidate(moves)
    finally:
        # Even a partial failure invalidates every action against the old scan.
        with lock:
            job.status = "finished"
            lock.notify_all()


@app.get("/api/scans/{scan_id}/media/{file_id}/{variant}")
def media(request: Request, scan_id: str, file_id: str, variant: Literal["thumb", "preview", "full"]):
    item = member(job_for(scan_id, complete=True), file_id)
    return media_response(item, variant, request.headers.get("range"))


@app.post("/api/scans/{scan_id}/reveal/{file_id}")
def reveal_file(scan_id: str, file_id: str):
    item = member(job_for(scan_id, complete=True), file_id)
    try:
        with item.open():
            if sys.platform == "darwin":
                command = ["/usr/bin/open", "-R", str(item.path)]
            elif os.name == "nt":
                command = ["explorer", "/select,", str(item.path)]
            else:
                command = ["xdg-open", str(item.path.parent)]
            subprocess.run(command, timeout=8, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(409, "Cannot reveal this file. Check its location or scan again.") from exc
    return {"ok": True}
