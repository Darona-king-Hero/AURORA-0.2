# API examples

```bash
# Upload
curl -H "Authorization: Bearer $AURORA_TOKEN" \
  -F "jar=@game.jar" http://127.0.0.1:8765/api/projects

# Submit inspection
curl -X POST -H "Authorization: Bearer $AURORA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action":"inspect"}' \
  http://127.0.0.1:8765/api/projects/PROJECT_ID/jobs

# Submit research note
curl -X POST -H "Authorization: Bearer $AURORA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"action":"research","hypothesis":"Compare decompiler output","method":"Run CFR and inspect compile fidelity"}' \
  http://127.0.0.1:8765/api/projects/PROJECT_ID/jobs
```

Resource replacement example (base64 is the raw replacement file):
```json
{
  "action": "build",
  "replacements": {
    "res/title.png": "iVBORw0KGgo..."
  }
}
```
