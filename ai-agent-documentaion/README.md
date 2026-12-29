# DC Music — AI Troubleshooting Agent Documentation

Complete documentation for the **AI Alert Troubleshooting Agent** (`ai-agent/`), integrated with **AWS EKS, Prometheus, Alertmanager, Loki, Slack (`#dcmusic-alerts`), Terraform ECR, and Jenkins (`Jenkinsfile.ai-agent.aws`)**.

---

## Documentation Index

| Document | What It Covers |
| :--- | :--- |
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | End-to-end architecture, data flow diagram, component breakdown, tool-calling loop, and security guardrails |
| **[SETUP_AND_DEPLOYMENT.md](SETUP_AND_DEPLOYMENT.md)** | Local testing, LLM providers (`gemini`, `openai`, `anthropic`, `grok`, `groq`, custom `LLM_BASE_URL`), Jenkins credentials, `Jenkinsfile.ai-agent.aws`, `Jenkinsfile.infra`, and manual AWS EKS deployment |
| **[RUNBOOKS_AND_ALERTS.md](RUNBOOKS_AND_ALERTS.md)** | All 16 Prometheus & Loki alert rules mapped to dedicated runtime runbooks in `ai-agent/runbooks/` (separate from `Documentation/troubleshoot.md`) |
| **[API_AND_CONFIG_REFERENCE.md](API_AND_CONFIG_REFERENCE.md)** | HTTP endpoints, all environment variables (local `.env` vs. K8s `ConfigMap`/`Secret`), and Kubernetes manifests |
| **[TESTING_AND_TROUBLESHOOTING.md](TESTING_AND_TROUBLESHOOTING.md)** | Unit tests, mock-HTTP verification, in-cluster smoke tests, live Slack test, and common deployment/runtime issues |
| **[INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md)** | DevOps/AIOps interview talking points, design trade-offs, and Q&A based on this exact implementation |

---

## What the Agent Does (Summary)

When a Prometheus or Loki alert fires in DC Music:

1. **Alertmanager** sends the alert to `POST /webhook/alert` **in parallel** with your normal Slack notification (`continue: true`).
2. The agent returns `202 Accepted` immediately and investigates asynchronously in the background.
3. It checks **cooldown deduplication** (15 min per alert fingerprint, cleared on `resolved`).
4. It gathers **live evidence** using read-only tools:
   - Exact alert runtime runbook (`ai-agent/runbooks/`)
   - Kubernetes pod status, termination reason/exit code, restarts, limits, events, and logs
   - Prometheus instant PromQL queries
   - Loki LogQL error/exception log queries
5. **Secret redaction** strips passwords, JWTs, Bearer tokens, AWS keys, LLM API keys, JDBC credentials, and Slack webhooks before anything leaves the cluster.
6. The LLM reasons over the evidence (or falls back to deterministic rule-based triage if no API key is configured or the LLM call fails).
7. A structured **Root Cause Analysis (RCA)** report is posted to Slack `#dcmusic-alerts`.

---

## Related Project Files

- Agent source code: `ai-agent/app/`
- Dedicated runtime runbooks: `ai-agent/runbooks/`
- Unit tests: `ai-agent/tests/test_agent.py`
- Sample Alertmanager payloads: `ai-agent/sample_alerts/`
- Kubernetes manifests: `ai-agent/k8s/`
- Container build: `ai-agent/Dockerfile`
- Dedicated AWS Jenkins pipeline: `Jenkinsfile.ai-agent.aws`
- Monitoring & Alertmanager config: `monitoring/prometheus/values.yaml`, `monitoring/install.sh`
- Terraform ECR repository: `terraform/modules/ecr/main.tf`
