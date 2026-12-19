# AURORA 0.2 — J2ME JAR Workbench

A server-side J2ME modding workbench controlled from an Android browser. This is an MVP foundation; it does not claim automatic decompilation and recompilation of every JAR.

## Run

Python 3.11+ is recommended. From the repository root:

```bash
export AURORA_TOKEN='use-a-long-random-secret'
python -m aurora_server --host 0.0.0.0 --port 8765 --data ./aurora-data
```

Open the server URL in Chrome on Android. Keep the token private. For public access, use HTTPS and restrict access.

## Repository layout

- `aurora_server/`: Python package and server entry point.
- `web/index.html`: Android control panel.
- `tests/`: automated tests.
- `docs/`: deployment, API examples, roadmap.
- `deploy/`: example Oracle Cloud and reverse-proxy setup.

## API

- `GET /api/health` — public health check.
- `GET /api/capabilities` — authenticated tool availability.
- `POST /api/projects` — multipart upload with field `jar`.
- `GET /api/projects` and `GET /api/projects/{project_id}`.
- `POST /api/projects/{project_id}/jobs` — submit an action.
- `GET /api/jobs/{job_id}` and `GET /api/jobs/{job_id}/report`.
- `GET /api/projects/{project_id}/artifacts`.
- `GET /api/artifacts/{artifact_id}` — download artifact.

All API routes except `/api/health` require a bearer token.

## MVP limits

- Inspection checks ZIP/JAR integrity, manifest, MIDlet attributes and class versions.
- Decompilation requires Java and a configured CFR JAR.
- Build currently repackages resources; it does not compile Java source or run a Java ME preverifier.
- Emulator testing requires an administrator-configured executable.
- Render Free uses ephemeral local storage; uploaded projects may be lost after restart or redeploy. Use persistent storage or a separate backup strategy for important work.

## J2ME notes

Editing a signed JAR invalidates its signatures. Decompiled source is approximate and is not a substitute for the original source. Keep the original JAR and verify modified artifacts on the intended device or emulator.

## Security

Never commit real tokens or private game files. Run as an unprivileged user, use HTTPS, restrict network access, and do not configure untrusted external executables.
