# AURORA Connector (isolated REST gateway)

This service is a separate authenticated gateway. It does not modify the AURORA application or its data.

## Environment
- `AURORA_BASE_URL`: base URL of the existing AURORA service, without a trailing slash.
- `AURORA_TOKEN`: existing AURORA bearer token. Set only in the Render secret environment UI.
- `CONNECTOR_TOKEN`: a new, independent long random bearer token. Set only in the Render secret environment UI.

Never commit tokens or send them through chat.

## Endpoints
- `GET /health` (public configuration status; never returns secrets)
- `GET /v1/projects`
- `POST /v1/projects` multipart field `jar`
- `GET /v1/projects/{id}`
- `GET /v1/projects/{id}/artifacts`
- `POST /v1/projects/{id}/jobs`
- `GET /v1/jobs/{id}`
- `GET /v1/jobs/{id}/report`
- `GET /v1/artifacts/{id}`

All /v1 routes require `Authorization: Bearer $CONNECTOR_TOKEN`.
Allowed job actions: inspect, decompile, build, test, recover, research.

## Important limits
This is a REST gateway, not yet a remote MCP server or a ChatGPT-installed plugin. It proxies the current AURORA REST API. The AURORA backend uses local filesystem storage; a Render Free restart, redeploy, or instance replacement may lose uploaded projects and artifacts. Download artifacts promptly. No persistent storage is promised.
