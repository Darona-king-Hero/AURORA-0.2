import os
import secrets
import time
from typing import Optional

import requests
from fastapi import FastAPI, Header, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, Response

AURORA_URL = os.environ.get("AURORA_BASE_URL", "").rstrip("/")
AURORA_TOKEN = os.environ.get("AURORA_TOKEN", "")
CONNECTOR_TOKEN = os.environ.get("CONNECTOR_TOKEN", "")
TIMEOUT = (10, 240)

app = FastAPI(title="AURORA Connector", version="0.1.0")

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home():
    return """<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AURORA Connector</title><style>
:root{color-scheme:dark}body{margin:0;background:#101722;color:#e8eef7;font:16px system-ui,sans-serif}main{max-width:760px;margin:8vh auto;padding:28px}header{padding:28px;border:1px solid #334155;border-radius:18px;background:#172334}h1{margin:0 0 8px;font-size:clamp(30px,6vw,44px)}p{line-height:1.6;color:#bdc9d9}.tag{display:inline-block;padding:5px 10px;border-radius:99px;background:#174b3b;color:#9df0c8;font-size:13px}section{margin-top:22px;padding:20px;border:1px solid #334155;border-radius:14px;background:#151f2d}a{color:#8fc5ff;text-decoration:none}a:hover{text-decoration:underline}code{color:#d7e6ff;background:#26364a;padding:3px 6px;border-radius:5px}.links{display:grid;gap:12px}@media(max-width:600px){main{padding:16px;margin:2vh auto}}
</style></head><body><main><header><span class="tag">REST API · Connector</span><h1>AURORA Connector</h1><p>Cổng kết nối bảo vệ giữa ứng dụng khách và máy chủ AURORA. Đây không phải giao diện phục hồi JAR; các thao tác API cần Bearer Token.</p></header>
<section><h2>Trạng thái dịch vụ</h2><p>Xem tình trạng cấu hình của Connector tại <a href="/health">/health</a>. Endpoint này không tiết lộ token.</p></section>
<section><h2>Tài liệu API</h2><div class="links"><a href="/docs">Mở API Explorer (Swagger UI) →</a><a href="/redoc">Mở tài liệu ReDoc →</a><a href="/openapi.json">OpenAPI schema →</a></div></section>
<section><h2>Các thao tác chính</h2><p><code>GET /v1/projects</code> — liệt kê dự án</p><p><code>POST /v1/projects</code> — tải JAR lên (multipart field <code>jar</code>)</p><p><code>POST /v1/projects/{project_id}/jobs</code> — chạy tác vụ inspect, decompile, build, test, recover hoặc research</p><p><code>GET /v1/jobs/{job_id}</code> — xem trạng thái tác vụ</p><p>Mọi đường dẫn <code>/v1/*</code> yêu cầu header <code>Authorization: Bearer YOUR_CONNECTOR_TOKEN</code>. Không nhập token vào trang web công khai hoặc chia sẻ token trong ảnh chụp.</p></section>
<footer><p>AURORA Connector · 0.1.0</p></footer></main></body></html>"""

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

@app.get("/v1/diagnostics")
def diagnostics(authorization: Optional[str] = Header(default=None)):
    """Verify connector auth and authenticated access to the AURORA projects API.

    Never returns credentials or project contents; only sanitized status metadata.
    """
    authorize(authorization)
    if not AURORA_URL or not AURORA_TOKEN:
        return {"ok": False, "connector_auth": "accepted",
                "backend_configured": False, "backend_reachable": False,
                "backend_auth": "not_tested", "reason": "backend_not_configured"}
    started = time.monotonic()
    try:
        r = requests.get(AURORA_URL + "/api/projects",
            headers={"Authorization": "Bearer " + AURORA_TOKEN}, timeout=TIMEOUT)
        elapsed_ms = round((time.monotonic() - started) * 1000)
    except requests.RequestException as exc:
        return {"ok": False, "connector_auth": "accepted",
                "backend_configured": True, "backend_reachable": False,
                "backend_auth": "unknown", "reason": type(exc).__name__}
    status = r.status_code
    if status == 401 or status == 403:
        auth_state = "rejected"
    elif 200 <= status < 300:
        auth_state = "accepted"
    else:
        auth_state = "not_confirmed"
    return {"ok": 200 <= status < 300, "connector_auth": "accepted",
            "backend_configured": True, "backend_reachable": True,
            "backend_http_status": status, "backend_auth": auth_state,
            "latency_ms": elapsed_ms}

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
