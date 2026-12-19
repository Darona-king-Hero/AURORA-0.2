import os
import secrets
from typing import Optional

import requests
from fastapi import FastAPI, Header, HTTPException, UploadFile, File
from fastapi.responses import Response

AURORA_URL = os.environ.get("AURORA_BASE_URL", "").rstrip("/")
AURORA_TOKEN = os.environ.get("AURORA_TOKEN", "")
CONNECTOR_TOKEN = os.environ.get("CONNECTOR_TOKEN", "")
TIMEOUT = (10, 240)

app = FastAPI(title="AURORA Connector", version="0.1.0")

@app.get("/health")
def health():
    configured = bool(AURORA_URL and AURORA_TOKEN and CONNECTOR_TOKEN)
    return {"ok": configured, "service": "aurora-connector", "version": "0.1.0",
            "backend_configured": bool(AURORA_URL and AURORA_TOKEN),
            "connector_auth_configured": bool(CONNECTOR_TOKEN)}

def authorize(authorization: Optional[str]):
    if not CONNECTOR_TOKEN:
        raise HTTPException(503, "Connector authentication is not configured")
    expected = "Bearer " + CONNECTOR_TOKEN
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(401, "Unauthorized")

def backend(method: str, path: str, *, params=None, json=None, files=None):
    if not AURORA_URL or not AURORA_TOKEN:
        raise HTTPException(503, "AURORA backend is not configured")
    try:
        r = requests.request(method, AURORA_URL + path, params=params, json=json,
            files=files, headers={"Authorization": "Bearer " + AURORA_TOKEN},
            timeout=TIMEOUT)
    except requests.RequestException:
        raise HTTPException(502, "AURORA backend is unavailable")
    content_type = r.headers.get("content-type", "")
    if r.status_code >= 400:
        try:
            detail = r.json()
        except ValueError:
            detail = "AURORA backend request failed"
        raise HTTPException(r.status_code, detail)
    return r, content_type

@app.get("/v1/projects")
def list_projects(authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    r, _ = backend("GET", "/api/projects")
    return r.json()

@app.post("/v1/projects")
async def upload_project(jar: UploadFile = File(...),
                         authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    name = jar.filename or "upload.jar"
    if not name.lower().endswith(".jar"):
        raise HTTPException(400, "Upload must be a .jar file")
    payload = await jar.read(64 * 1024 * 1024 + 1)
    if len(payload) > 64 * 1024 * 1024:
        raise HTTPException(413, "JAR exceeds 64 MiB limit")
    r, _ = backend("POST", "/api/projects",
        files={"jar": (name, payload, "application/java-archive")})
    return r.json()

@app.get("/v1/projects/{project_id}")
def get_project(project_id: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    r, _ = backend("GET", f"/api/projects/{project_id}")
    return r.json()

@app.get("/v1/projects/{project_id}/artifacts")
def list_artifacts(project_id: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    r, _ = backend("GET", f"/api/projects/{project_id}/artifacts")
    return r.json()

@app.post("/v1/projects/{project_id}/jobs")
def submit_job(project_id: str, payload: dict,
               authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    if payload.get("action") not in {"inspect", "decompile", "build", "test", "recover", "research"}:
        raise HTTPException(400, "Unsupported action")
    r, _ = backend("POST", f"/api/projects/{project_id}/jobs", json=payload)
    return r.json()

@app.get("/v1/jobs/{job_id}")
def get_job(job_id: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    r, _ = backend("GET", f"/api/jobs/{job_id}")
    return r.json()

@app.get("/v1/jobs/{job_id}/report")
def get_report(job_id: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    r, _ = backend("GET", f"/api/jobs/{job_id}/report")
    return r.json()

@app.get("/v1/artifacts/{artifact_id}")
def download_artifact(artifact_id: str, authorization: Optional[str] = Header(default=None)):
    authorize(authorization)
    r, content_type = backend("GET", f"/api/artifacts/{artifact_id}")
    return Response(content=r.content, media_type=content_type or "application/octet-stream",
        headers={"Content-Disposition": r.headers.get("Content-Disposition", "attachment")})
