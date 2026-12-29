# API, Config & Kubernetes Reference

## 1. HTTP Endpoints (`ai-agent/app/main.py`)

| Method & Path | Status Codes | Purpose |
| :--- | :--- | :--- |
| `GET /healthz` | `200` | Liveness check — returns `status`, `llm_provider`, `llm_model`, `llm_configured`, `k8s_enabled`, `allowed_namespaces`, and `alert_runbooks` count |
| `GET /readyz` | `200` | Readiness check (`{"status": "ready"}`) |
| `POST /webhook/alert` | `202`, `400` | Alertmanager webhook v4 endpoint. Returns `202` immediately with `{"queued": [...], "skipped": [...]}` and runs investigations via `BackgroundTasks`. Clears cooldown cache on `resolved`; ignores `Watchdog` & `InfoInhibitor`. Returns `400` on invalid JSON. |
| `POST /analyze?post_slack=false` | `200`, `400` | Synchronous test endpoint (up to 3 alerts per request). Runs blocking work via `run_in_threadpool` so `/healthz` stays responsive. Set `post_slack=true` to test live Slack delivery. |

### Example `/healthz` Response
```json
{
  "status": "ok",
  "llm_provider": "gemini",
  "llm_model": "gemini-3.5-flash-lite",
  "llm_configured": true,
  "k8s_enabled": true,
  "allowed_namespaces": ["dcmusic", "monitoring"],
  "alert_runbooks": 16
}
```

---

## 2. Environment Variables (`ai-agent/app/config.py`)

| Variable | Default | Where Set on EKS | Notes |
| :--- | :--- | :--- | :--- |
| `LLM_PROVIDER` | `gemini` | `ConfigMap` (`ai-troubleshoot-agent-config`) | `gemini`, `openai`, `anthropic`, `grok`, `groq` |
| `LLM_API_KEY` | `""` | `Secret` (`ai-agent-secret`, key `llm-api-key`, `optional: true`) | Also checks `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `XAI_API_KEY`, `GROK_API_KEY`, `GROQ_API_KEY`. Empty → fallback mode |
| `LLM_MODEL` | provider default | Optional `ConfigMap` patch | Defaults: `gemini-3.5-flash-lite`, `gpt-4o-mini`, `claude-3-5-haiku-latest`, `grok-3-mini`, `llama-3.3-70b-versatile` |
| `LLM_BASE_URL` | provider default | Optional `ConfigMap` patch | OpenAI-compatible `/v1` base URL override (trailing slash trimmed) |
| `PROMETHEUS_URL` | `http://prometheus-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090` | `ConfigMap` | Use `http://127.0.0.1:9090` locally |
| `LOKI_URL` | `http://loki.monitoring.svc.cluster.local:3100` | `ConfigMap` | Use `http://127.0.0.1:3100` locally |
| `ALERTMANAGER_URL` | `http://prometheus-kube-prometheus-alertmanager.monitoring.svc.cluster.local:9093` | `ConfigMap` | Use `http://127.0.0.1:9093` locally |
| `SLACK_WEBHOOK_URL` | `""` | `Secret` (`alertmanager-slack-secret`, key `slack-api-url`, `optional: true`) | Skips posting cleanly if empty or contains `PLACEHOLDER` |
| `SLACK_CHANNEL` | `#dcmusic-alerts` | `ConfigMap` | Target Slack channel |
| `RUNBOOKS_DIR` | `/app/runbooks` (container) / `ai-agent/runbooks` (local) | Auto-detected | Dedicated alert-specific runbook folder |
| `ALLOWED_NAMESPACES` | `dcmusic,monitoring` | `ConfigMap` | Strict allowlist for read-only K8s API access |
| `DEDUP_COOLDOWN_SECONDS` | `900` | `ConfigMap` | Per-fingerprint cooldown (15 min) |
| `MAX_TOOL_STEPS` | `6` | `ConfigMap` | Max LLM tool-calling iterations per alert |
| `INVESTIGATION_TIMEOUT_SECONDS` | `60` | `ConfigMap` | Hard timeout budget per alert investigation |
| `HTTP_TIMEOUT_SECONDS` | `15` | Default | Timeout for Prometheus/Loki calls |
| `MAX_TOOL_OUTPUT_CHARS` | `4000` | Default | Head+tail truncation cap per tool result |
| `LOKI_LOOKBACK_MINUTES` | `15` | `ConfigMap` | Default LogQL query window |
| `K8S_ENABLED` | `true` | `ConfigMap` | Set `false` for local tests without cluster access |

---

## 3. Kubernetes Manifests (`ai-agent/k8s/`)

| File | Resource(s) | Key Settings |
| :--- | :--- | :--- |
| `rbac.yaml` | `ServiceAccount`, `ClusterRole`, `ClusterRoleBinding` | Namespace `monitoring`. Verbs: `get`, `list` only. **No `secrets`, no write verbs.** |
| `configmap.yaml` | `ConfigMap/ai-troubleshoot-agent-config` | Non-secret defaults and in-cluster service DNS |
| `deployment.yaml` | `Deployment/ai-troubleshoot-agent` | 1 replica, `imagePullPolicy: Always`, `terminationGracePeriodSeconds: 30`, UID/GID `10001`, `readOnlyRootFilesystem: true`, `drop: ["ALL"]`, `50m–250m` CPU, `128Mi–256Mi` RAM, `/healthz` + `/readyz` probes, `emptyDir` at `/tmp` |
| `service.yaml` | `Service/ai-troubleshoot-agent` | `ClusterIP`, port `8000` → targetPort `http` |

---

## 4. Terraform ECR Output

- Module resource: `aws_ecr_repository.ai_agent` (`dcmusic-ai-agent`, `force_delete = true`) in `terraform/modules/ecr/main.tf`
- Module output: `ai_agent_repository_url` in `terraform/modules/ecr/outputs.tf`
- Root output: `ecr_ai_agent_url` in `terraform/outputs.tf`
