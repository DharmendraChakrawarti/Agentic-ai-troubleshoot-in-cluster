# Setup & Deployment Guide

## 1. Security Warning — Secrets & `.env`

- **`.env` is ONLY for local testing** — AWS EKS and Jenkins never read `.env`.
- **Never commit real API keys** to `.env.example` or any Git-tracked file.
- If a key was ever pasted into `.env.example` or chat, **revoke/rotate it immediately** and reset `ai-agent/.env.example` to placeholders (`LLM_PROVIDER=gemini`, `LLM_API_KEY=your-api-key-here`).

---

## 2. Supported LLM Providers

Switch providers using `LLM_PROVIDER` (no code changes needed):

| `LLM_PROVIDER` | API Protocol | Default Base URL | Default Model | Env Key Fallbacks |
| :--- | :--- | :--- | :--- | :--- |
| `gemini` | Gemini REST (`v1beta`) | `generativelanguage.googleapis.com` | `gemini-3.5-flash-lite` | `LLM_API_KEY`, `GEMINI_API_KEY` |
| `openai` | OpenAI Chat Completions | `https://api.openai.com/v1` | `gpt-4o-mini` | `LLM_API_KEY`, `OPENAI_API_KEY` |
| `anthropic` | Anthropic Messages | `https://api.anthropic.com/v1/messages` | `claude-3-5-haiku-latest` | `LLM_API_KEY`, `ANTHROPIC_API_KEY` |
| `grok` | OpenAI-compatible | `https://api.x.ai/v1` | `grok-3-mini` | `LLM_API_KEY`, `XAI_API_KEY`, `GROK_API_KEY` |
| `groq` | OpenAI-compatible | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` | `LLM_API_KEY`, `GROQ_API_KEY` |

### Free-Tier Recommendation
- **Google Gemini** (`https://aistudio.google.com/apikey`): best overall for tool-calling + RCA quality. Both legacy `AIza...` and newer `AQ....` auth key formats work natively.
- **Groq** (`https://console.groq.com/keys`, `gsk_...`): fast free tier, OpenAI-compatible.

### Pipeline Execution Order (AWS)
- **Existing cluster:** run **`Jenkinsfile.ai-agent.aws`** only.
- **Fresh account:** `Jenkinsfile.infra` → `Jenkinsfile` → `Jenkinsfile.ai-agent.aws` (optional updates later).
- **Teardown:** `Jenkinsfile.infra.delete`.

### Custom OpenAI-Compatible Endpoint / Proxy
If your API key comes from a third-party gateway (note: official **xAI** keys start with `xai-`, official **Groq** keys start with `gsk_`; a `grok_...` prefix likely comes from a custom provider/proxy), set:
- `LLM_PROVIDER=grok` (or `openai`/`groq`)
- `LLM_BASE_URL=<provider's /v1 base URL>`
- `LLM_MODEL=<provider's model name>`

---

## 3. Local Testing

```bash
# Ubuntu/Debian prerequisite if pip/venv missing
sudo apt update && sudo apt install -y python3-venv python3-pip

cd ai-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Create local .env (do NOT commit .env!)
cp .env.example .env
# Edit .env with your rotated LLM_API_KEY, keep K8S_ENABLED=false for local runs

set -a && source .env && set +a
uvicorn app.main:app --port 8000
```

Optionally port-forward Prometheus and Loki from EKS to test against live cluster data:
```bash
kubectl port-forward svc/prometheus-kube-prometheus-prometheus 9090:9090 -n monitoring
kubectl port-forward svc/loki 3100:3100 -n monitoring
```

Send a dry-run test alert (no Slack post):
```bash
curl -s http://127.0.0.1:8000/healthz | python3 -m json.tool

curl -s -X POST "http://127.0.0.1:8000/analyze?post_slack=false" \
  -H "Content-Type: application/json" \
  -d @ai-agent/sample_alerts/oomkilled.json | python3 -m json.tool
```

---

## 4. Jenkins Credentials Setup (AWS)

Go to **Manage Jenkins → Credentials → System → Global credentials → Add Credentials**:

| Credential ID | Kind | Required? | Purpose |
| :--- | :--- | :--- | :--- |
| `aws-credentials` | AWS Credentials | **Yes** | Existing credential for ECR + EKS access |
| `llm-api-key` | Secret text | Optional (recommended) | Stored in K8s secret `ai-agent-secret` (`llm-api-key`); if absent, agent runs in fallback mode |
| `slack-webhook-url` | Secret text | Optional | Only needed if the cluster does not already have `alertmanager-slack-secret` (existing secret is never overwritten) |

---

## 5. Deploy to Existing AWS EKS via `Jenkinsfile.ai-agent.aws` (Recommended)

Use this when your EKS cluster and monitoring stack are **already running** — it deploys **only** the AI agent and updates Alertmanager's webhook route without touching Terraform, Loki, Promtail, Grafana dashboards, or DC Music app pods.

### Create the Jenkins Job
1. **New Item → Pipeline** (e.g. `dcmusic-ai-agent-aws`)
2. **Pipeline → Definition:** `Pipeline script from SCM`
3. **SCM:** `Git` → your repository URL, branch `main`
4. **Script Path:** **`Jenkinsfile.ai-agent.aws`**

### Pipeline Parameters
| Parameter | Default | Description |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | `gemini` | `gemini`, `openai`, `anthropic`, `grok`, or `groq` |
| `LLM_MODEL` | *(blank)* | Optional model override |
| `LLM_BASE_URL` | *(blank)* | Optional OpenAI-compatible `/v1` base URL |
| `UPDATE_ALERTMANAGER` | `true` | Upgrades Alertmanager config while preserving Grafana `externalUrl` |
| `RUN_SMOKE_TEST` | `true` | Runs `/healthz` and `/analyze?post_slack=false` inside the pod |

### Pipeline Stages (8)
1. **Checkout** — Pulls code from GitHub.
2. **AWS Setup** — Gets AWS Account ID via STS; ensures ECR repo `dcmusic-ai-agent` exists.
3. **Docker Build** — Builds `dcmusic-ai-agent:${BUILD_NUMBER}` and `:latest` from `ai-agent/`.
4. **Unit Tests** — Runs `unittest` inside the built Python 3.12 container (mounts `ai-agent/tests`, `sample_alerts`, and `monitoring`).
5. **Security Scan** — Runs Trivy `CRITICAL` scan (cleanly skips if Trivy is not installed on the Jenkins agent).
6. **Push to ECR** — Logs into ECR and pushes `:${BUILD_NUMBER}` and `:latest`.
7. **Deploy to EKS** — Syncs optional `llm-api-key` secret, preserves existing `alertmanager-slack-secret`, applies `ai-agent/k8s/`, patches `LLM_PROVIDER` / `LLM_MODEL` / `LLM_BASE_URL`, pins the exact build tag, restarts & waits for rollout, and optionally updates Alertmanager.
8. **Verify Rollout** — Shows `pods -o wide` and `svc`, then runs `/healthz` and dry-run `/analyze?post_slack=false` using Python `urllib` (no `curl` required inside the slim container).

### Post Actions
- **Success:** Prints image URI, provider, and live Slack verification command.
- **Failure:** Automatically fetches pod list, `kubectl describe pods`, active logs, and `--previous` crashed logs.
- **Always:** Removes local build tags and runs `docker image prune -f`.

---

## 6. Alternative Deployment Paths

### A. Fresh Full-Stack Infra (`Jenkinsfile.infra`)
`Jenkinsfile.infra` Stage 9 (`Deploy Monitoring Stack`) also builds/pushes `dcmusic-ai-agent` and runs `monitoring/install.sh` with `ENABLE_AI_AGENT=true`. Terraform (`terraform/modules/ecr/main.tf`) provisions `aws_ecr_repository.ai_agent` with `force_delete = true` and exports `ecr_ai_agent_url` in `terraform/outputs.tf`.

### B. Manual CLI Deploy
```bash
# 1. Create ECR repo (if not created by Terraform)
aws ecr create-repository --repository-name dcmusic-ai-agent --region ap-south-1

# 2. Build & push
aws ecr get-login-password --region ap-south-1 | \
  docker login --username AWS --password-stdin <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com
docker build -t <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/dcmusic-ai-agent:latest ai-agent/
docker push <ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/dcmusic-ai-agent:latest

# 3. Deploy alongside monitoring stack
ENABLE_AI_AGENT=true \
AI_AGENT_IMAGE="<ACCOUNT_ID>.dkr.ecr.ap-south-1.amazonaws.com/dcmusic-ai-agent:latest" \
LLM_PROVIDER="gemini" \
LLM_API_KEY="<your-rotated-key>" \
SLACK_WEBHOOK_URL="https://hooks.slack.com/services/..." \
bash monitoring/install.sh
```
*(Optional: set `LLM_MODEL` when overriding the default model.)*

---

## 7. Teardown / Disable

- To remove only the AI agent without affecting monitoring:
  ```bash
  kubectl delete -f ai-agent/k8s/
  kubectl delete secret ai-agent-secret -n monitoring --ignore-not-found
  ```
- During full AWS teardown (`Jenkinsfile.infra.delete` / `terraform destroy`), the agent uses only a `ClusterIP` service (no LoadBalancer/PVC) and the ECR repo has `force_delete = true`, so teardown completes cleanly.
