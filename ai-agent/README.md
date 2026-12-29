# 🤖 DC Music — AI Alert Troubleshooting Agent

Lightweight, **read-only** FastAPI agent that receives firing alerts from Alertmanager, looks up the alert's dedicated runtime runbook in `ai-agent/runbooks/`, investigates live Prometheus metrics, Loki logs, and Kubernetes pod diagnostics, and posts a structured Root Cause Analysis (RCA) to Slack `#dcmusic-alerts`.

## Safety Defaults
- **Read-only RBAC** (`ai-agent/k8s/rbac.yaml`): `get`/`list` only on pods, logs, events, services, deployments, replicasets, statefulsets, daemonsets — **no write verbs and no Secret access**.
- **Parallel Alertmanager route** (`monitoring/prometheus/values.yaml`): existing raw `slack-notifications` still fire normally even if the agent or LLM API is down (`continue: true`).
- **Secret redaction** (`app/redact.py`): strips passwords, JWTs, Bearer tokens, AWS keys, LLM API keys, JDBC credentials, and Slack webhooks before anything goes to the LLM or Slack; `httpx` INFO logging is silenced so webhook URLs never appear in pod logs.
- **Deduplication cooldown** (`app/dedup.py`): 15-minute cooldown per Alertmanager `fingerprint` (cleared on `resolved`).
- **Graceful fallback**: if no `LLM_API_KEY` is set or the LLM call fails, the agent still runs deterministic runbook + K8s + Loki triage.
- **Dedicated runtime runbooks** (`ai-agent/runbooks/`): exact `alertname`-keyed guides for all 12 Prometheus and 4 Loki alerts — completely separate from `Documentation/troubleshoot.md`.

## Supported LLM Providers
Set `LLM_PROVIDER` and `LLM_API_KEY` (no code changes needed):
- `gemini` (default model: `gemini-3.5-flash-lite` — supports newer `AQ.` auth keys natively)
- `groq` (default model: `llama-3.3-70b-versatile`)
- `grok` (default model: `grok-3-mini`, `https://api.x.ai/v1`)
- `openai` (default model: `gpt-4o-mini`)
- `anthropic` (default model: `claude-3-5-haiku-latest`)
- Optional `LLM_BASE_URL` for any custom OpenAI-compatible `/v1` endpoint.

Full documentation lives in **[ai-agent-documentaion/](../ai-agent-documentaion/README.md)**.

## 1. Local Testing
```bash
cd ai-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # set LLM_API_KEY (or leave blank for fallback mode)

set -a && source .env && set +a
uvicorn app.main:app --reload --port 8000
```

Send a sample alert (synchronous dry-run, does not post to Slack):
```bash
curl -s -X POST "http://127.0.0.1:8000/analyze?post_slack=false" \
  -H "Content-Type: application/json" \
  -d @sample_alerts/oomkilled.json | python3 -m json.tool
```

Run unit tests (uses stdlib only):
```bash
python3 -m unittest discover -s tests -v
```

## 2. Build & Deploy on EKS (Recommended: Jenkins)
For an already-running AWS EKS cluster, run **`Jenkinsfile.ai-agent.aws`** (with Jenkins Secret text credential **`llm-api-key`**).

Or build and deploy manually from `ai-agent/`:
```bash
docker build -t <YOUR_ECR_URI>/dcmusic-ai-agent:latest ai-agent/
docker push <YOUR_ECR_URI>/dcmusic-ai-agent:latest
```

Deploy alongside the monitoring stack via `monitoring/install.sh`:
```bash
export SLACK_WEBHOOK_URL="https://hooks.slack.com/services/..."
export ENABLE_AI_AGENT=true
export AI_AGENT_IMAGE="<YOUR_ECR_URI>/dcmusic-ai-agent:latest"
export LLM_PROVIDER="gemini"            # or groq | grok | openai | anthropic
export LLM_API_KEY="your-api-key-here"
bash monitoring/install.sh
```

Or apply the manifests directly:
```bash
kubectl create secret generic ai-agent-secret \
  --from-literal=llm-api-key="your-api-key-here" \
  -n monitoring --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f ai-agent/k8s/
```
