# Deploy AURORA 0.2 to Render from GitHub (Android-friendly)

## What this deployment provides
- Render runs the Python HTTP server and serves the web UI.
- GitHub stores source code and deployment configuration.
- `render.yaml` asks Render for a Free web service and generates `AURORA_TOKEN`.

## Deploy
1. Upload the **contents** of this project folder to the root of a GitHub repository. Do not upload only the ZIP archive.
2. In Render, choose **New +** -> **Blueprint** (or create a Web Service and connect the repository).
3. Select the GitHub repository containing `render.yaml` and apply the Blueprint.
4. Wait for the first deploy. Open the generated `https://...onrender.com` URL.
5. In Render dashboard -> service -> Environment, reveal/copy `AURORA_TOKEN` and enter it in the AURORA page when prompted.

## Free-plan limitations
- Free services can spin down after inactivity and take time to wake.
- The free service has limited RAM/CPU; large JARs or heavy decompilers may exceed it.
- The filesystem is ephemeral. Uploaded JARs, projects, and build artifacts can be lost on restart, redeploy, or spin-down. Download important outputs immediately and keep originals/backups elsewhere.
- This MVP does not yet include CFR, a Java ME compiler/preverifier, or a working emulator integration. `decompile` and `test` report unavailable adapters unless configured. `build` currently supports resource replacement and repackaging, not Java source compilation.

## Security
- Never commit API tokens, private JARs, or game assets to a public GitHub repository.
- Keep the repository private if it contains proprietary source/assets.
- Do not share the Render service URL and token together publicly.

## Smoke test
Open `https://YOUR-SERVICE.onrender.com/api/health`. Expected JSON includes `"ok": true` and version `0.2`.
