from __future__ import annotations
import base64, hashlib, json, os, re, shutil, subprocess, threading, time, uuid, zipfile
from pathlib import Path, PurePosixPath
from typing import Any

MAX_UPLOAD = 64 * 1024 * 1024
MAX_ENTRIES = 20000
MAX_UNCOMPRESSED = 256 * 1024 * 1024
SIGNATURE_SUFFIXES = (".SF", ".RSA", ".DSA", ".EC")

def uid():
    return uuid.uuid4().hex[:16]

def safe_member(name: str) -> str:
    p = PurePosixPath(name.replace("\\", "/"))
    if p.is_absolute() or any(part in ("..", "") for part in p.parts):
        raise ValueError(f"Unsafe archive path: {name}")
    return str(p)

def parse_manifest(data: bytes) -> dict[str, str]:
    # JAR manifest continuation lines begin with one space.
    raw = data.decode("utf-8", errors="replace").replace("\r\n", "\n").split("\n")
    unfolded = []
    for line in raw:
        if line.startswith(" ") and unfolded:
            unfolded[-1] += line[1:]
        else:
            unfolded.append(line)
    result = {}
    for line in unfolded:
        if not line.strip():
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            result[k.strip()] = v.strip()
    return result

def class_version(data: bytes):
    if len(data) < 8 or data[:4] != b"\xca\xfe\xba\xbe":
        return None
    return {"minor": int.from_bytes(data[4:6], "big"),
            "major": int.from_bytes(data[6:8], "big")}

def inspect_jar(path: Path) -> dict[str, Any]:
    report = {"file": path.name, "size": path.stat().st_size,
              "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "valid_zip": False, "entries": [], "errors": [], "warnings": []}
    if report["size"] > MAX_UPLOAD:
        report["errors"].append("JAR exceeds configured upload size limit.")
        return report
    try:
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            if len(infos) > MAX_ENTRIES:
                raise ValueError("Too many archive entries.")
            total = sum(x.file_size for x in infos)
            if total > MAX_UNCOMPRESSED:
                raise ValueError("Uncompressed archive size limit exceeded.")
            bad = z.testzip()
            if bad:
                report["errors"].append(f"CRC failure: {bad}")
            report["valid_zip"] = bad is None
            names = [x.filename for x in infos]
            report["entries"] = [{"path": x.filename, "size": x.file_size,
                                  "compressed": x.compress_size} for x in infos]
            report["entry_count"] = len(infos)
            report["uncompressed_size"] = total
            mf = next((n for n in names if n.upper() == "META-INF/MANIFEST.MF"), None)
            manifest = parse_manifest(z.read(mf)) if mf else {}
            report["manifest"] = manifest
            report["midlet_class"] = manifest.get("MIDlet-1", "")
            report["midlet_version"] = manifest.get("MIDlet-Version", "")
            report["midlet_vendor"] = manifest.get("MIDlet-Vendor", "")
            report["is_likely_midlet"] = any(k.startswith("MIDlet-") for k in manifest)
            report["class_files"] = []
            versions = {}
            for info in infos:
                if info.filename.endswith(".class"):
                    cv = class_version(z.read(info))
                    if cv:
                        versions[str(cv["major"])] = versions.get(str(cv["major"]), 0) + 1
                        report["class_files"].append({"path": info.filename, **cv})
            report["class_version_counts"] = versions
            report["resources"] = [n for n in names if not n.endswith(".class")]
            if not mf:
                report["warnings"].append("META-INF/MANIFEST.MF missing.")
            if not report["is_likely_midlet"]:
                report["warnings"].append("No MIDlet-* attributes found; this may not be a J2ME MIDlet.")
            if any(n.upper().endswith(SIGNATURE_SUFFIXES) for n in names):
                report["signed_archive"] = True
                report["warnings"].append("Archive contains signature files; rebuilding changes content and invalidates signatures.")
    except (zipfile.BadZipFile, OSError, ValueError) as e:
        report["errors"].append(str(e))
    return report

class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.projects = self.root / "projects"
        self.jobs = self.root / "jobs"
        self.artifacts = self.root / "artifacts"
        for p in (self.projects, self.jobs, self.artifacts):
            p.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        # Re-queue jobs left in queued state after a process restart.
        self.queue = []
        for job_file in self.jobs.glob("*.json"):
            try:
                job = json.loads(job_file.read_text())
                if job.get("status") == "queued":
                    self.queue.append(job["id"])
            except Exception:
                continue
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()

    def _json_write(self, path, data):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)

    def create_project(self, filename, payload):
        if len(payload) > MAX_UPLOAD: raise ValueError("Upload too large.")
        pid = uid()
        folder = self.projects / pid
        folder.mkdir()
        source = folder / "original.jar"
        source.write_bytes(payload)
        meta = {"id": pid, "name": Path(filename).name[:120], "created": time.time(),
                "source": "original.jar"}
        self._json_write(folder / "project.json", meta)
        return meta

    def list_projects(self):
        out = []
        for p in self.projects.iterdir():
            f = p / "project.json"
            if f.exists():
                out.append(json.loads(f.read_text()))
        return sorted(out, key=lambda x: x["created"], reverse=True)

    def project(self, pid):
        if not re.fullmatch(r"[a-f0-9]{16}", pid): raise ValueError("Invalid project id.")
        folder = self.projects / pid
        meta_file = folder / "project.json"
        if not meta_file.exists(): raise FileNotFoundError("Project not found.")
        return folder, json.loads(meta_file.read_text())

    def submit(self, pid, action, options=None):
        if action not in {"inspect", "decompile", "edit", "build", "test", "recover", "research"}:
            raise ValueError("Unsupported action.")
        folder, meta = self.project(pid)
        jid = uid()
        job = {"id": jid, "project_id": pid, "action": action, "status": "queued",
               "created": time.time(), "updated": time.time(), "logs": [],
               "options": options or {}, "result": None}
        self._json_write(self.jobs / f"{jid}.json", job)
        with self.lock: self.queue.append(jid)
        return job

    def get_job(self, jid):
        if not re.fullmatch(r"[a-f0-9]{16}", jid): raise ValueError("Invalid job id.")
        p = self.jobs / f"{jid}.json"
        if not p.exists(): raise FileNotFoundError("Job not found.")
        return json.loads(p.read_text())

    def update_job(self, job, line=None, **kw):
        if line: job["logs"].append({"time": time.time(), "message": str(line)[:2000]})
        job.update(kw); job["updated"] = time.time()
        self._json_write(self.jobs / f'{job["id"]}.json', job)

    def artifact(self, project_id, path, label, mime="application/octet-stream"):
        aid = uid()
        dest = self.artifacts / f"{aid}_{Path(path).name}"
        shutil.copy2(path, dest)
        info = {"id": aid, "project_id": project_id, "name": label,
                "filename": dest.name, "size": dest.stat().st_size, "mime": mime}
        self._json_write(self.artifacts / f"{aid}.json", info)
        return info

    def list_artifacts(self, pid):
        out = []
        for f in self.artifacts.glob("*.json"):
            x = json.loads(f.read_text())
            if x["project_id"] == pid: out.append(x)
        return out

    def get_artifact(self, aid):
        if not re.fullmatch(r"[a-f0-9]{16}", aid): raise ValueError("Invalid artifact id.")
        p = self.artifacts / f"{aid}.json"
        if not p.exists(): raise FileNotFoundError("Artifact not found.")
        info = json.loads(p.read_text())
        path = self.artifacts / info["filename"]
        if not path.exists(): raise FileNotFoundError("Artifact bytes missing.")
        return info, path

    def _work(self):
        while True:
            with self.lock:
                jid = self.queue.pop(0) if self.queue else None
            if not jid:
                time.sleep(.25); continue
            try:
                job = self.get_job(jid)
                self.update_job(job, status="running")
                result = self.run_job(job)
                job = self.get_job(jid)
                self.update_job(job, status="completed" if result.get("ok") else "failed",
                                result=result)
            except Exception as e:
                try:
                    job = self.get_job(jid)
                    self.update_job(job, f"Unhandled worker error: {e}", status="failed",
                                    result={"ok": False, "error": str(e)})
                except Exception: pass

    def run_job(self, job):
        folder, meta = self.project(job["project_id"])
        source = folder / "original.jar"
        work = folder / "work" / job["id"]
        work.mkdir(parents=True, exist_ok=True)
        action, opts = job["action"], job["options"]
        def log(s):
            j = self.get_job(job["id"]); self.update_job(j, s)
        if action in ("inspect", "decompile", "test"):
            report = inspect_jar(source)
            rp = work / f"{action}_report.json"
            rp.write_text(json.dumps(report, indent=2, ensure_ascii=False))
            art = self.artifact(meta["id"], rp, f"{action}_report.json", "application/json")
            log(f"Inspection report created: {art['id']}")
            if action == "decompile":
                cfr = os.environ.get("CFR_JAR")
                if cfr and Path(cfr).is_file() and shutil.which("java"):
                    out = work / "decompiled"; out.mkdir()
                    cmd = ["java", "-jar", cfr, str(source), "--outputdir", str(out)]
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                                          cwd=work)
                    (work / "cfr.log").write_text(proc.stdout + "\n" + proc.stderr)
                    log(f"CFR exit code: {proc.returncode}")
                    source_files = list(out.rglob("*.java"))
                    if proc.returncode == 0 and source_files:
                        zipout = work / "decompiled_source.zip"
                        with zipfile.ZipFile(zipout, "w", zipfile.ZIP_DEFLATED) as z:
                            for f in out.rglob("*"):
                                if f.is_file(): z.write(f, f.relative_to(out))
                        art2 = self.artifact(meta["id"], zipout, "decompiled_source.zip")
                        log(f"CFR generated {len(source_files)} Java source files.")
                        return {"ok": True, "inspection": report, "artifacts": [art, art2],
                                "decompiler": "CFR", "exit_code": proc.returncode,
                                "source_recovered": True, "source_file_count": len(source_files)}
                    reason = ("CFR completed without producing Java source files."
                              if proc.returncode == 0 else
                              f"CFR failed with exit code {proc.returncode}.")
                    log(reason)
                    return {"ok": False, "inspection": report, "artifacts": [art],
                            "decompiler": "CFR", "exit_code": proc.returncode,
                            "source_recovered": False, "source_file_count": len(source_files),
                            "reason": reason}
                reason = "CFR_JAR/Java chưa được cấu hình; chỉ hoàn tất kiểm tra JAR, chưa tạo mã nguồn."
                log(reason)
                return {
                    "ok": False,
                    "decompile_status": "not_configured",
                    "source_recovered": False,
                    "reason": reason,
                    "inspection": report,
                    "artifacts": [art],
                    "decompiler": "not_configured"
                }
            if action == "test":
                checks = {"zip_integrity": report["valid_zip"],
                          "manifest_present": bool(report.get("manifest")),
                          "midlet_attributes": report.get("is_likely_midlet", False)}
                log(f"Static checks: {checks}")
                emulator = os.environ.get("AURORA_EMULATOR_CMD")
                emulator_result = "not_configured"
                if emulator:
                    # Server administrator controls this fixed command; client cannot supply it.
                    argv = emulator.split() + [str(source)]
                    proc = subprocess.run(argv, capture_output=True, text=True,
                                          timeout=120, cwd=work)
                    emulator_result = {"returncode": proc.returncode,
                                       "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:]}
                    log(f"Configured emulator returned {proc.returncode}")
                return {"ok": bool(report["valid_zip"] and not report["errors"]),
                        "checks": checks, "emulator": emulator_result, "artifacts": [art]}
            return {"ok": bool(report["valid_zip"] and not report["errors"]),
                    "inspection": report, "artifacts": [art]}
        if action == "recover":
            recovery = work / "recovery"; recovery.mkdir()
            shutil.copy2(source, recovery / "original_recovered.jar")
            manifest = {"project": meta, "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                        "recovery_note": "Original preserved. No original source can be reconstructed from bytecode with guaranteed fidelity."}
            (recovery / "RECOVERY.json").write_text(json.dumps(manifest, indent=2))
            zp = work / "recovery_package.zip"
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                for f in recovery.iterdir(): z.write(f, f.name)
            art = self.artifact(meta["id"], zp, "recovery_package.zip")
            log("Recovery package created; original JAR preserved.")
            return {"ok": True, "artifacts": [art], "note": manifest["recovery_note"]}
        if action in ("build", "edit"):
            replacements = opts.get("replacements", {})
            if not isinstance(replacements, dict): raise ValueError("replacements must be an object.")
            out = work / "modified.jar"
            replaced, removed_signatures = [], []
            with zipfile.ZipFile(source) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
                existing = set()
                for info in zin.infolist():
                    name = safe_member(info.filename)
                    if name.upper().startswith("META-INF/") and name.upper().endswith(SIGNATURE_SUFFIXES):
                        removed_signatures.append(name); continue
                    if name in replacements:
                        raw = base64.b64decode(replacements[name], validate=True)
                        zout.writestr(info, raw); replaced.append(name); existing.add(name)
                    else:
                        zout.writestr(info, zin.read(info.filename))
                for name, b64 in replacements.items():
                    safe = safe_member(name)
                    if safe != name: raise ValueError("Replacement path must use normalized relative form.")
                    if name not in existing:
                        raw = base64.b64decode(b64, validate=True)
                        zout.writestr(name, raw); replaced.append(name)
            check = inspect_jar(out)
            if not check["valid_zip"] or check["errors"]: raise ValueError("Built archive failed integrity check.")
            art = self.artifact(meta["id"], out, "modified.jar")
            report = {"replaced": replaced, "removed_signatures": removed_signatures,
                      "build_mode": "resource_repack_only", "inspection": check}
            rp = work / "build_report.json"; rp.write_text(json.dumps(report, indent=2))
            art2 = self.artifact(meta["id"], rp, "build_report.json", "application/json")
            log(f"Created modified JAR. Replaced {len(replaced)} entries.")
            return {"ok": True, "artifacts": [art, art2], **report}
        if action == "research":
            experiment = {"id": uid(), "hypothesis": str(opts.get("hypothesis", "Unspecified"))[:1000],
                          "method": str(opts.get("method", "baseline inspection"))[:1000],
                          "created": time.time(), "status": "recorded_not_executed",
                          "guardrail": "Experiments do not modify the running AURORA installation."}
            ep = work / "experiment.json"; ep.write_text(json.dumps(experiment, indent=2))
            art = self.artifact(meta["id"], ep, "research_experiment.json", "application/json")
            log("Research proposal recorded. Human review and a reproducible test are required.")
            return {"ok": True, "experiment": experiment, "artifacts": [art]}
        raise ValueError("Action not implemented.")
