# Interview Guide — AI Alert Troubleshooting Agent

Use this for DevOps / SRE / Cloud / AIOps interviews when explaining the AI agent added to the **DC Music** platform.

---

## 1. Elevator Pitch (30 Seconds)

> "On top of my DC Music EKS observability stack (Prometheus, Alertmanager, Loki, Promtail, Grafana), I built a lightweight, read-only AI Troubleshooting Agent in Python/FastAPI. When a Prometheus or Loki alert fires, Alertmanager routes it in parallel to the agent while keeping normal Slack alerts intact. The agent fetches an exact runtime runbook, queries live Kubernetes pod state, Prometheus metrics, and Loki logs, redacts secrets, runs a bounded tool-calling loop against Gemini/OpenAI/Anthropic/Grok/Groq, and posts a root-cause analysis with GitOps-safe remediation steps to `#dcmusic-alerts`."

---

## 2. Key Architecture Decisions (and Why)

- **Why not run a local LLM on EKS?**
  My nodes are `c7i-flex.large` (2 vCPU, 4 GiB RAM). Calling an external LLM API keeps the agent pod tiny (`50m/128Mi` request, `250m/256Mi` limit) without starving Prometheus, Loki, Grafana, or app pods.
- **Why no LangChain / LangGraph / Vector DB?**
  For 4 read-only tools and 16 exact alert rules, a custom `httpx` REST tool-calling loop and exact `alertname`-keyed runbooks mean fewer dependencies, faster cold starts, predictable step/timeout limits, zero extra infra/RAM, and zero fuzzy false positives.
- **Why keep `ai-agent/runbooks/` separate from `Documentation/troubleshoot.md`?**
  `Documentation/troubleshoot.md` captures whole-project setup history (Terraform, IAM, Jenkins, RDS Free Tier). Indexing it into a live alert agent pollutes diagnoses with unrelated past errors. Dedicated `## AlertName` runbooks guarantee exact 1-to-1 matching for all 16 live rules.
- **Why parallel Alertmanager routing (`continue: true`)?**
  The AI agent must never become a single point of failure for alerting. Raw Alertmanager → Slack alerts still fire immediately even if the agent pod or LLM API is down.
- **Why read-only Phase 1 instead of auto-remediation?**
  Safety and GitOps integrity. The `ClusterRole` has only `get`/`list` (zero writes, zero `secrets` access), and remediation recommendations point to Git commits on `helm/dcmusic/values.yaml` (synced by ArgoCD) instead of imperative `kubectl patch` commands that cause drift.

---

## 3. Common Interview Questions & Short Answers

1. **How do you prevent secret leaks to the LLM?**
   Two layers: RBAC blocks reading Kubernetes `Secret` objects entirely, and `redact.py` strips passwords, JWTs, Bearer tokens, AWS keys, LLM API keys, JDBC URL credentials, and Slack webhooks from every tool output, log warning, and Slack payload.
2. **How do you prevent Alertmanager timeouts and alert storms?**
   `POST /webhook/alert` returns `202 Accepted` immediately and runs investigations asynchronously via FastAPI `BackgroundTasks`. An in-memory TTL cache deduplicates by Alertmanager `fingerprint` for 15 minutes (cleared on `resolved`), and `Watchdog`/`InfoInhibitor` are silenced first.
3. **What happens if the LLM API goes down or quota runs out?**
   The agent gracefully switches to deterministic `fallback` mode — it still loads the alert's runtime runbook, checks K8s pod diagnostics, runs a sanitized Loki error query, and posts triage context + `kubectl` commands to Slack.
4. **How do you prevent blocking liveness probes during slow investigations?**
   The synchronous `/analyze` endpoint offloads blocking HTTP/K8s/LLM work with `run_in_threadpool` so `/healthz` and `/readyz` stay responsive on the event loop.
5. **How did you make the Jenkins pipeline reliable across environments?**
   `Jenkinsfile.ai-agent.aws` runs unit tests inside the built Docker image (no host Python dependency), uses `#!/usr/bin/env bash` for `pipefail` safety (avoiding Ubuntu `dash` traps), never overwrites an existing working Slack secret, preserves Grafana's `externalUrl` during Alertmanager upgrades, and dumps pod diagnostics automatically on failure.
6. **What would you build in Phase 2?**
   ArgoCD sync/Git commit correlation (to flag regressions right after deploys), Jenkins CI/CD failure triage (`/webhook/jenkins`), and human-in-the-loop Slack approval actions that open GitHub PRs against Helm values rather than mutating the cluster directly.
