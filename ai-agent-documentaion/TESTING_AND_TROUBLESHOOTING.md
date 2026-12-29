# Testing & Troubleshooting

## 1. Automated Tests

### Unit Tests (pure Python stdlib)
```bash
cd ai-agent
python3 -m unittest discover -s tests -v
```
Tests covered in `ai-agent/tests/test_agent.py` (9 total):
1. `test_dedicated_alert_runbooks_cover_all_rules` — verifies all 16 Prometheus + Loki alert rules map to `ai-agent/runbooks/`
2. `test_dedup_cooldown_and_clear` — TTL cooldown and clear-on-resolved
3. `test_fallback_mode_without_api_key` — deterministic triage when no LLM key is set
4. `test_grok_and_groq_provider_defaults` — `grok`/`groq` defaults and `LLM_BASE_URL` override
5. `test_k8s_404_pod_falls_back_to_namespace_list` — handles replaced/deleted pod names gracefully
6. `test_k8s_namespace_allowlist` — blocks access outside `ALLOWED_NAMESPACES` (e.g. `kube-system`)
7. `test_parse_sample_alert_and_llm_flow` — end-to-end sample alert, tool-calling, secret redaction, Slack formatting
8. `test_secret_redaction` — Slack webhooks, JWTs, Bearer tokens, AWS keys, JDBC creds, `password`/`api_key`, and LLM keys (`grok_`, `xai-`, `gsk_`)
9. `test_truncate_text` — output bounding

### Jenkins In-Container Test Run
`Jenkinsfile.ai-agent.aws` runs the exact same suite inside the built image:
```bash
docker run --rm \
  -v "$PWD/ai-agent/tests:/app/tests:ro" \
  -v "$PWD/ai-agent/sample_alerts:/app/sample_alerts:ro" \
  -v "$PWD/monitoring:/monitoring:ro" \
  -w /app \
  <AI_AGENT_IMAGE> \
  python -m unittest discover -s tests -v
```
*(Note: mounting `monitoring:/monitoring:ro` is required because `test_agent.py` reads `alerting-rules.yaml` from `parents[2]/monitoring`.)*

---

## 2. Live Cluster Verification

```bash
# 1. Pod & service status
kubectl get pods,svc -n monitoring -l app=ai-troubleshoot-agent -o wide

# 2. Port-forward for local inspection
kubectl port-forward svc/ai-troubleshoot-agent 8000:8000 -n monitoring

# 3. Check config & runbook count (expect alert_runbooks: 16)
curl -s http://127.0.0.1:8000/healthz | python3 -m json.tool

# 4. Dry-run (no Slack message)
curl -s -X POST "http://127.0.0.1:8000/analyze?post_slack=false" \
  -H "Content-Type: application/json" \
  -d @ai-agent/sample_alerts/oomkilled.json | python3 -m json.tool

# 5. Live Slack test (posts to #dcmusic-alerts)
curl -s -X POST "http://127.0.0.1:8000/analyze?post_slack=true" \
  -H "Content-Type: application/json" \
  -d @ai-agent/sample_alerts/db_pool_exhausted.json | python3 -m json.tool

# 6. Watch agent logs
kubectl logs -f -n monitoring -l app=ai-troubleshoot-agent
```

### Verify Alertmanager Webhook Wiring
```bash
kubectl port-forward svc/prometheus-kube-prometheus-alertmanager 9093:9093 -n monitoring
curl -s http://127.0.0.1:9093/api/v2/status | python3 -m json.tool | grep -A 8 ai-agent
```

---

## 3. Common Issues & Fixes

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| Agent always returns `mode: "fallback"` | `llm-api-key` secret missing, empty, or LLM API call returned 4xx/5xx | Check `kubectl logs -n monitoring -l app=ai-troubleshoot-agent` for the redacted HTTP error; verify `/healthz` shows `"llm_configured": true`. |
| `401` / `API key not valid` with `grok_` key | `grok_...` is not the official xAI (`xai-`) or Groq (`gsk_`) prefix, or `LLM_BASE_URL` / `LLM_MODEL` doesn't match the key's provider | Confirm the exact `/v1` base URL and model name from your provider dashboard and pass them via `LLM_BASE_URL` and `LLM_MODEL`. |
| Updating `LLM_API_KEY` or `LLM_PROVIDER` had no effect | Pods only read `ConfigMap`/`Secret` env vars at startup | Run `kubectl rollout restart deployment/ai-troubleshoot-agent -n monitoring` (`Jenkinsfile.ai-agent.aws` and `monitoring/install.sh` do this automatically). |
| No RCA posted to Slack (`slack_posted: false`) | `alertmanager-slack-secret` missing or still holds `PLACEHOLDER` | Update secret with real webhook URL and restart the agent deployment. |
| IDE shows `Unexpected keyword argument 'runbook' in RCAReport.__init__` | Stale Python language server cache | Run **Command Palette → `Python: Restart Language Server`** or **`Developer: Reload Window`**. `runbook: str = ""` is present in `ai-agent/app/models.py`. |
| `bash`/`dash` error `set: Illegal option -o pipefail` or `<<<` error in Jenkins | Ubuntu/Debian Jenkins default `/bin/sh` is `dash` | Already fixed in `Jenkinsfile.ai-agent.aws` with column-0 `#!/usr/bin/env bash` and POSIX `<` redirection. |
| `kubectl exec ... curl` fails inside agent pod | `python:3.12-slim` does not include `curl` | Use Python `urllib.request` inside `kubectl exec` (already done in `Jenkinsfile.ai-agent.aws`). |
| Requested pod not found (`404`) during RCA | Pod restarted/replaced or sample alert pod name doesn't exist | Handled automatically — `k8s.py` falls back to listing unhealthy pods in the namespace with a `note`. |
| Slack links to Grafana break after upgrading Alertmanager | `helm upgrade prometheus` ran without `externalUrl` | Already handled in `Jenkinsfile.ai-agent.aws` — resolves `svc/prometheus-grafana` LB URL and passes `--set-string alertmanager.alertmanagerSpec.externalUrl=http://${GRAFANA_URL}`. |
| Duplicate alerts don't trigger new RCAs immediately | 15-minute cooldown cache by `fingerprint` | Expected anti-spam behavior; clears automatically when Alertmanager sends `status: resolved`, or test with a fresh `fingerprint` in the JSON payload. |
| `pip` / `ensurepip` missing on Ubuntu host | Minimal Python package installed | Run `sudo apt update && sudo apt install -y python3-venv python3-pip`. |
