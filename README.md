# AURORA 0.2 — J2ME JAR Workbench

A server-side J2ME modding workbench controlled from an Android browser.
This is a runnable **MVP foundation**, not a claim that every JAR can be
decompiled/recompiled automatically.

## Architecture
- Android: responsive web control panel (`web/index.html`); upload JAR, submit
  jobs, monitor status/logs, download artifacts.
- Server: Python 3.11+ standard-library HTTP API, token authentication,
  background task queue, per-project workspaces.
- Pipeline: safe ZIP/JAR inspection, manifest/MIDlet checks, resource replacement,
  optional CFR decompilation, optional external emulator/FreeJ2ME command,
  reproducible artifact and report.
- Tool adapters: external executables are configured explicitly. No shell command
  is accepted from the phone.

## Run on a server
```bash
python3 -m aurora_server --host 0.0.0.0 --port 8765 --data ./aurora-data
```
Set a strong API token:
```bash
export AURORA_TOKEN='replace-with-a-long-random-secret'
```
Open `http://SERVER_IP:8765/` from Android on the same trusted network.
For internet access, put the server behind HTTPS (Caddy/nginx), firewall the port,
and never expose the unauthenticated development configuration.

## Android
No native APK is required for this MVP. Open the server URL in Chrome and use
"Add to Home screen". The UI sends the token in `Authorization: Bearer ...`.
The token is stored in the browser's local storage; use only on a trusted device.
A native Android client can later wrap the same API.

## API
- `GET /api/health`
- `POST /api/projects` multipart field `jar` — create project/upload source JAR
- `GET /api/projects`
- `GET /api/projects/{project_id}`
- `POST /api/projects/{project_id}/jobs` JSON: `{"action":"inspect|decompile|build|test|recover|research", ...}`
- `GET /api/jobs/{job_id}`
- `GET /api/jobs/{job_id}/report`
- `GET /api/projects/{project_id}/artifacts`
- `GET /api/artifacts/{artifact_id}` — download

All `/api/*` routes except health require the bearer token.

## Supported operations in this MVP
- `inspect`: ZIP integrity, entries, manifest, MIDlet attributes, class versions,
  likely CLDC/MIDP clues, resource inventory.
- `decompile`: inspect first; invokes CFR only if `CFR_JAR` points to a CFR jar
  and Java is installed. Otherwise records a clear "not configured" status.
- `build`: creates a new JAR from original entries and optional resource replacements.
  JSON accepts `replacements`: `{ "path/in/jar.png": "base64..." }`.
  Replacements are restricted to safe relative paths. Original is never overwritten.
  This does not compile Java source or preverify classes.
- `test`: static validation. Optional `AURORA_EMULATOR_CMD` can be configured as a
  fixed executable command template; no arbitrary client command is allowed.
- `recover`: makes a recovery copy and records available source/backup files.
- `research`: records a controlled experiment definition and its result; no
  self-modification of AURORA.

## J2ME correctness notes
- MIDlet JARs commonly need valid `MANIFEST.MF`, `MIDlet-*` entries, compatible
  CLDC/MIDP APIs and classfile versions, and preverification for the target VM.
- Editing a signed JAR invalidates its signature. This MVP strips signature
  files from a rebuilt archive and reports that fact.
- Decompiler output is approximate. CFR is not a CLDC/MIDP compiler.
- Runtime emulator success is not asserted unless an emulator is configured and
  actually returns success.
- Keep original JARs and compare outputs before installing on a phone.

## Security
This is a development MVP. Run it as an unprivileged user, isolate it in a
container/VM, restrict network access, set a strong token, use HTTPS, limit
uploads, back up `--data`, and do not run untrusted emulator/tool binaries on a
production host. The worker does not accept arbitrary shell commands from API.

## Android-only cloud deployment
- Render + GitHub: see `docs/RENDER_DEPLOY.md` and `render.yaml` (free service; ephemeral storage and limited resources).
- Oracle Cloud Ubuntu VM: see `docs/ANDROID_ONLY_DEPLOY.md` and `deploy/oci-ubuntu-setup.sh` (may require a payment card).

Public/network binds require `AURORA_TOKEN`. Never commit real tokens or private game files to GitHub.
