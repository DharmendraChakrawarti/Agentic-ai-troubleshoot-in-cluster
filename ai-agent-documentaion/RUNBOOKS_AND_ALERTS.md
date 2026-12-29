# Runtime Alert Runbooks & Coverage

## Why Dedicated Runbooks (`ai-agent/runbooks/`)?

The repository already has `Documentation/troubleshoot.md`, which documents **whole-project setup and build history** (Terraform, IAM, RDS Free Tier, Jenkins, Git pull conflicts, player URL bugs, etc.). Using that file for live Kubernetes alert triage would cause noisy, irrelevant matches (e.g., matching Grafana OOMKilled for a backend pod alert).

Instead, the AI agent uses **only** `ai-agent/runbooks/` with **exact `alertname` lookup** (`AlertRunbookStore` in `ai-agent/app/tools/runbooks.py`):
- Zero fuzzy matching / false positives.
- Only live **PromQL**, **LogQL**, **Kubernetes checks**, common runtime causes, and GitOps-safe remediations.
- Self-contained inside `ai-agent/` (copied directly into the Docker image at `/app/runbooks`).

---

## Complete Alert Coverage (16 / 16 Rules)

Verified automatically by `test_dedicated_alert_runbooks_cover_all_rules` in `ai-agent/tests/test_agent.py`.

### Prometheus Alerts (`monitoring/prometheus/alerting-rules.yaml` — 12)

| Alert Name | Severity | Namespace | Dedicated Runbook |
| :--- | :--- | :--- | :--- |
| `ContainerOOMKilled` | critical | `dcmusic` | `oom-and-memory.md#ContainerOOMKilled` |
| `HighMemoryUsage` | warning | `dcmusic` | `oom-and-memory.md#HighMemoryUsage` |
| `PodCrashLooping` | critical | `dcmusic` | `pod-lifecycle.md#PodCrashLooping` |
| `PodNotReady` | warning | `dcmusic` | `pod-lifecycle.md#PodNotReady` |
| `DCMusicBackendDown` | critical | `dcmusic` | `pod-lifecycle.md#DCMusicBackendDown` |
| `DCMusicFrontendDown` | critical | `dcmusic` | `pod-lifecycle.md#DCMusicFrontendDown` |
| `DBConnectionPoolExhausted` | critical | `dcmusic` | `database-hikaricp.md#DBConnectionPoolExhausted` |
| `HighErrorRate` | critical | `dcmusic` | `http-and-logs.md#HighErrorRate` |
| `HighResponseLatency` | warning | `dcmusic` | `http-and-logs.md#HighResponseLatency` |
| `HighPodCPU` | warning | `dcmusic` | `http-and-logs.md#HighPodCPU` |
| `LokiDown` | critical | `monitoring` | `observability-stack.md#LokiDown` |
| `PromtailDown` | warning | `monitoring` | `observability-stack.md#PromtailDown` |

### Loki LogQL Alerts (`monitoring/loki/alerting-rules.yaml` — 4)

| Alert Name | Severity | Namespace | Dedicated Runbook |
| :--- | :--- | :--- | :--- |
| `DatabaseConnectionLogErrors` | critical | `dcmusic` | `database-hikaricp.md#DatabaseConnectionLogErrors` |
| `BackendHighErrorLogs` | warning | `dcmusic` | `http-and-logs.md#BackendHighErrorLogs` |
| `BackendExceptionSpike` | critical | `dcmusic` | `http-and-logs.md#BackendExceptionSpike` |
| `FrontendNginx5xxLogs` | warning | `dcmusic` | `http-and-logs.md#FrontendNginx5xxLogs` |

---

## How to Add a Runbook for a New Alert

1. Add the alert rule in `monitoring/prometheus/alerting-rules.yaml` or `monitoring/loki/alerting-rules.yaml`.
2. Add a matching `## <ExactAlertName>` section in the appropriate file inside `ai-agent/runbooks/` (or create a new `*.md` file there) with:
   - Severity & namespace
   - Live PromQL / LogQL / K8s checks
   - Common runtime causes
   - Safe GitOps remediation steps
3. Update the rule count assertion in `test_dedicated_alert_runbooks_cover_all_rules` (`ai-agent/tests/test_agent.py`) and run `python3 -m unittest discover -s tests -v`.
4. Rebuild/deploy via `Jenkinsfile.ai-agent.aws`.
