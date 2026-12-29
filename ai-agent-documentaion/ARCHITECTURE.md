# Architecture & Design

## 1. High-Level Flow

```mermaid
flowchart LR
    P["Prometheus\n(12 alert rules)"] --> AM["Alertmanager\n(monitoring ns)"]
    L["Loki Ruler\n(4 LogQL rules)"] --> AM

    AM -->|"normal alert\n(always preserved)"| SL["Slack\n#dcmusic-alerts"]
    AM -->|"continue: true\nPOST /webhook/alert"| AG["AI Troubleshooting Agent\n(FastAPI, monitoring ns)"]

    AG --> RB["ai-agent/runbooks/\n(exact alertname lookup)"]
    AG -->|"PromQL\n/api/v1/query"| P
    AG -->|"LogQL\n/loki/api/v1/query_range"| L
    AG -->|"read-only API\n(ServiceAccount RBAC)"| K8S["Kubernetes API\n(dcmusic, monitoring)"]
    AG -->|"tool-calling REST"| LLM["External LLM API\n(Gemini / OpenAI / Anthropic /\nGrok / Groq / Custom)"]
    AG -->|"RCA report"| SL
```

### Why External LLM API?
DC Music runs on AWS EKS **`c7i-flex.large`** nodes (2 vCPU, 4 GiB RAM per node). Hosting a local LLM on the cluster would exhaust node memory. Keeping the agent pod lightweight (`50m` CPU / `128Mi` RAM request, `250m` / `256Mi` limit) and calling an external LLM REST API fits comfortably alongside Prometheus, Alertmanager, Loki, Promtail, Grafana, and ArgoCD.

---

## 2. Alertmanager Parallel Routing

Configured in `monitoring/prometheus/values.yaml`:

1. `Watchdog` and `InfoInhibitor` match **first** and route to `null` (so heartbeats never trigger LLM calls).
2. `severity =~ "critical|warning"` routes to `ai-agent` with **`continue: true`** (`send_resolved: false`, `max_alerts: 5`, `group_wait: 15s`, `repeat_interval: 15m`).
3. Alertmanager then **continues** evaluating sibling routes so `slack-notifications` still fires normally — even if the agent pod or LLM API is down.
4. `repeat_interval: 15m` aligns with the agent's `DEDUP_COOLDOWN_SECONDS=900` (15 minutes).

---

## 3. Repository Layout (`ai-agent/`)

```text
ai-agent/
├── Dockerfile                # python:3.12-slim, non-root UID 10001
├── .env.example              # Local testing template (placeholders only)
├── requirements.txt          # fastapi, uvicorn, httpx, kubernetes, pydantic
├── README.md                 # Quickstart guide
├── app/
│   ├── main.py               # FastAPI endpoints (/healthz, /readyz, /webhook/alert, /analyze)
│   ├── config.py             # Env-based Settings dataclass + provider defaults
│   ├── models.py             # AlertItem & RCAReport dataclasses + Alertmanager v4 parser
│   ├── agent.py              # Tool-calling loop + deterministic fallback triage
│   ├── llm.py                # Provider-agnostic httpx REST client (no vendor SDKs/LangChain)
│   ├── redact.py             # Secret redaction + output truncation
│   ├── dedup.py              # Thread-safe in-memory TTL cooldown cache
│   ├── slack.py              # Slack attachment formatter & webhook sender
│   └── tools/
│       ├── prometheus.py     # Read-only instant PromQL tool
│       ├── loki.py           # Read-only LogQL query_range tool
│       ├── k8s.py            # Read-only K8s pod diagnostics (404 fallback + multi-container safe)
│       ├── runbooks.py       # Exact alertname-keyed loader for ai-agent/runbooks/
│       └── registry.py       # Tool schemas + redacted/truncated dispatcher
├── runbooks/                 # Dedicated runtime alert runbooks (16/16 rules)
│   ├── oom-and-memory.md
│   ├── pod-lifecycle.md
│   ├── database-hikaricp.md
│   ├── http-and-logs.md
│   └── observability-stack.md
├── k8s/                      # Deployment manifests (namespace: monitoring)
│   ├── rbac.yaml             # Strictly read-only ClusterRole (no Secrets, no writes)
│   ├── configmap.yaml        # Non-secret defaults & in-cluster service DNS
│   ├── deployment.yaml       # Hardened pod (non-root, readOnlyRootFilesystem, probes)
│   └── service.yaml          # ClusterIP :8000
├── sample_alerts/            # Test Alertmanager JSON payloads
│   ├── oomkilled.json
│   └── db_pool_exhausted.json
└── tests/
    └── test_agent.py         # Pure-stdlib unittest suite (10 tests)
```

---

## 4. Tech Stack & Design Choices

| Layer | Choice | Why |
| :--- | :--- | :--- |
| Runtime | Python 3.12 (`python:3.12-slim`) | Small image, fast startup, easy maintenance |
| HTTP Server | FastAPI `0.115.6` + Uvicorn `0.34.0` | Async webhook ack (`202`) + `BackgroundTasks` + `run_in_threadpool` |
| HTTP Client | `httpx 0.28.1` | Single client for Prometheus, Loki, Slack, and all LLM REST APIs |
| K8s Client | `kubernetes 31.0.0` | Official in-cluster / kubeconfig read-only diagnostics |
| Validation | `pydantic 2.10.4` | FastAPI dependency |
| Agent Loop | Custom loop (no LangChain/LangGraph) | Zero bloat, predictable max steps/timeout, easy debugging |
| Runbook Lookup | Exact `alertname` dict (no vector DB) | Instant, zero RAM/infra cost, zero fuzzy false positives |
| Unit Tests | Python stdlib `unittest` | Runs cleanly with minimal dependencies |

---

## 5. Investigation & Fallback Flow

1. **LLM Mode (`LLM_API_KEY` set):**
   - Calls the configured LLM with 4 read-only tool definitions (`get_alert_runbook`, `get_k8s_pod_diagnostics`, `query_prometheus`, `query_loki`).
   - Bounded by `MAX_TOOL_STEPS=6` and `INVESTIGATION_TIMEOUT_SECONDS=60`.
   - Every tool output passes through `redact_secrets()` and `truncate_text(max_chars=4000)` before returning to the LLM.
   - Expects structured JSON (`root_cause`, `evidence`, `suggested_steps`, `confidence`, `runbook`). Falls back to raw redacted summary if JSON parsing fails.
   - For Gemini 2.5+, preserves the full `content` object returned by the model in conversation history.
2. **Fallback Mode (no `LLM_API_KEY` or LLM HTTP/timeout error):**
   - Logs a redacted warning.
   - Still executes `get_alert_runbook`, `get_k8s_pod_diagnostics`, and a sanitized LogQL query in `query_loki`.
   - Returns a structured report with `mode="fallback"` and `confidence="Low"` so on-call engineers still receive immediate triage context.

---

## 6. Security & Reliability Guardrails

- **Strictly read-only RBAC:** `ai-agent/k8s/rbac.yaml` grants only `get`/`list` on `pods`, `pods/log`, `events`, `services`, `namespaces`, `deployments`, `replicasets`, `statefulsets`, and `daemonsets`. **No write verbs and no `secrets` access.**
- **Namespace allowlist:** `ALLOWED_NAMESPACES` restricts K8s API reads to `dcmusic,monitoring`.
- **Container hardening:** Non-root (`UID/GID 10001`), `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, `capabilities.drop: ["ALL"]`, writable `emptyDir` mounted only at `/tmp`.
- **Secret redaction (`app/redact.py`) & log safety:** Recursively redacts Slack webhooks, JWTs, Bearer tokens, AWS keys (`AKIA`/`ASIA`), LLM keys (`xai-`, `gsk_`, `grok_`, `sk-`), JDBC URL passwords, and generic `password`/`secret`/`api_key`/`token` key-value pairs before sending data to LLMs, Slack, or logs. `httpx` INFO logging is silenced in `app/main.py` so Slack webhook URLs are never printed to pod logs.
- **Valid-JSON truncation & raw fallback:** `ToolRegistry.execute()` shrinks embedded log fields first and always wraps oversized responses in valid JSON, while internal fallback triage uses `ToolRegistry.execute_raw()` (recursively redacted Python `dict`) so oversized outputs can never raise `JSONDecodeError`.
- **Event-loop safety:** `POST /analyze` runs blocking HTTP/K8s calls via `run_in_threadpool` so `/healthz` and `/readyz` stay responsive during investigations.
- **LogQL sanitization:** Fallback LogQL filters strip unexpected characters from `namespace` and `container`.
- **GitOps-safe recommendations:** System prompt and runbooks instruct the agent to recommend Git commits against `helm/dcmusic/values.yaml` (synced by ArgoCD) rather than direct `kubectl patch` mutations.
