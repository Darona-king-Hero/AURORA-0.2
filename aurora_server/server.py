
import json
import mimetypes
import os
import re
import secrets
import threading

from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, unquote
from email.parser import BytesParser
from email.policy import default

from .core import Store, MAX_UPLOAD


class Handler(BaseHTTPRequestHandler):
    store = None
    token = None
    web_root = Path(__file__).resolve().parent.parent / "web"

    def log_message(self, fmt, *args):
        print("[AURORA]", fmt % args)

    def send_bytes(self, status, data, mime="application/json", headers=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")

        for k, v in (headers or {}).items():
            self.send_header(k, v)

        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_bytes(
            status,
            data,
            "application/json; charset=utf-8"
        )

    def authorized(self):
        if self.path.startswith("/api/health"):
            return True

        got = self.headers.get("Authorization", "")
        return (
            bool(self.token)
            and secrets.compare_digest(
                got,
                "Bearer " + self.token
            )
        )

    def body(self):
        n = int(self.headers.get("Content-Length", "0"))

        if n < 0 or n > MAX_UPLOAD + 1024 * 1024:
            raise ValueError("Request body too large.")

        return self.rfile.read(n)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)

        if path == "/":
            data = (self.web_root / "index.html").read_bytes()
            return self.send_bytes(
                200,
                data,
                "text/html; charset=utf-8"
            )

        if path == "/api/health":
            return self.send_json(
                200,
                {
                    "ok": True,
                    "name": "AURORA",
                    "version": "0.2"
                }
            )

        if not self.authorized():
            return self.send_json(
                401,
                {"error": "Unauthorized"}
            )

        try:
            if path == "/api/projects":
                return self.send_json(
                    200,
                    {"projects": self.store.list_projects()}
                )

            m = re.fullmatch(
                r"/api/projects/([a-f0-9]{16})",
                path
            )

            if m:
                folder, meta = self.store.project(m.group(1))
                return self.send_json(
                    200,
                    {
                        "project": meta,
                        "artifacts": self.store.list_artifacts(
                            meta["id"]
                        )
                    }
                )

            m = re.fullmatch(
                r"/api/projects/([a-f0-9]{16})/artifacts",
                path
            )

            if m:
                return self.send_json(
                    200,
                    {
                        "artifacts": self.store.list_artifacts(
                            m.group(1)
                        )
                    }
                )

            m = re.fullmatch(
                r"/api/jobs/([a-f0-9]{16})",
                path
            )

            if m:
                return self.send_json(
                    200,
                    self.store.get_job(m.group(1))
                )

            m = re.fullmatch(
                r"/api/jobs/([a-f0-9]{16})/report",
                path
            )

            if m:
                job = self.store.get_job(m.group(1))
                return self.send_json(
                    200,
                    job.get("result") or {
                        "status": job["status"]
                    }
                )

            m = re.fullmatch(
                r"/api/artifacts/([a-f0-9]{16})",
                path
            )

            if m:
                info, f = self.store.get_artifact(m.group(1))

                return self.send_bytes(
                    200,
                    f.read_bytes(),
                    info["mime"],
                    {
                        "Content-Disposition":
                        f'attachment; filename="{Path(info["filename"]).name}"'
                    }
                )

            return self.send_json(
                404,
                {"error": "Not found"}
            )

        except FileNotFoundError as e:
            return self.send_json(
                404,
                {"error": str(e)}
            )

        except Exception as e:
            return self.send_json(
                400,
                {"error": str(e)}
            )

    def do_POST(self):
        path = unquote(urlparse(self.path).path)

        if not self.authorized():
            return self.send_json(
                401,
                {"error": "Unauthorized"}
            )

        try:
            raw = self.body()

            if path == "/api/projects":
                ctype = self.headers.get("Content-Type", "")

                if "multipart/form-data" not in ctype:
                    raise ValueError(
                        "Expected multipart/form-data with field 'jar'."
                    )

                msg = BytesParser(
                    policy=default
                ).parsebytes(
                    b"Content-Type: "
                    + ctype.encode()
                    + b"\r\nMIME-Version: 1.0\r\n\r\n"
                    + raw
                )

                payload = None
                filename = "upload.jar"

                for part in msg.iter_parts():
                    if part.get_param(
                        "name",
                        header="content-disposition"
                    ) == "jar":
                        payload = part.get_payload(decode=True)
                        filename = part.get_filename() or filename
                        break

                if payload is None:
                    raise ValueError(
                        "Missing multipart field 'jar'."
                    )

                if not filename.lower().endswith(".jar"):
                    raise ValueError(
                        "Upload must be a .jar file."
                    )

                return self.send_json(
                    201,
                    {
                        "project": self.store.create_project(
                            filename,
                            payload
                        )
                    }
                )

            m = re.fullmatch(
                r"/api/projects/([a-f0-9]{16})/jobs",
                path
            )

            if m:
                data = json.loads(raw or b"{}")

                job = self.store.submit(
                    m.group(1),
                    data.get("action", ""),
                    data
                )

                return self.send_json(
                    202,
                    {"job": job}
                )

            return self.send_json(
                404,
                {"error": "Not found"}
            )

        except Exception as e:
            return self.send_json(
                400,
                {"error": str(e)}
            )


def serve(host="127.0.0.1", port=8765, data="./aurora-data"):
    Handler.store = Store(data)
    Handler.token = os.environ.get("AURORA_TOKEN", "")

    if not Handler.token and host not in (
        "127.0.0.1",
        "localhost",
        "::1"
    ):
        raise RuntimeError(
            "AURORA_TOKEN is required when binding to a public/network interface."
        )

    if not Handler.token:
        print(
            "Local-only mode: API authentication is disabled."
        )

    port = int(os.environ.get("PORT", port))

    server = ThreadingHTTPServer(
        (host, port),
        Handler
    )

    print(
        f"AURORA 0.2 listening on http://{host}:{port}"
    )

    server.serve_forever()


if __name__ == "__main__":
    serve(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8765")),
        data="./aurora-data"
    )
