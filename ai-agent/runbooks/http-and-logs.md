# Runtime Alert Runbooks — HTTP, Latency, CPU & Application Logs

## HighErrorRate
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - PromQL: `sum by (status, uri, pod) (rate(http_server_requests_seconds_count{namespace="dcmusic", status=~"5.."}[5m]))`.
  - LogQL: `{namespace="dcmusic", container="backend"} |~ "(?i)ERROR|Exception|SQLException|NullPointerException"`.
  - LogQL (frontend): `{namespace="dcmusic", container="frontend"} |~ "\" 50[0-9] "`.
- **Common causes:**
  - Unhandled backend exception introduced by a recent deployment.
  - RDS/HikariCP errors causing 500s across API endpoints.
  - Backend pods unreachable or timing out causing Nginx `502`/`504`.
- **Safe remediation (GitOps):**
  - Identify the failing endpoint (`uri`) and top exception from Loki logs.
  - If correlated with a recent ArgoCD sync, roll back in Git/ArgoCD while investigating the stack trace.

## HighResponseLatency
- **Severity:** warning
- **Namespace:** `dcmusic`
- **What to check:**
  - PromQL:
    - `histogram_quantile(0.95, sum by (le, uri) (rate(http_server_requests_seconds_bucket{namespace="dcmusic"}[5m])))`
    - `rate(container_cpu_cfs_throttled_seconds_total{namespace="dcmusic"}[5m])`
    - `hikaricp_connections_pending{namespace="dcmusic"}`
  - LogQL: `{namespace="dcmusic", container="backend"} |~ "(?i)timeout|slow|HikariPool"`.
- **Common causes:**
  - CPU throttling against container limits (`750m` backend / `200m` frontend).
  - Slow DB queries or pending HikariCP connections.
  - High GC pause activity from memory pressure.
- **Safe remediation (GitOps):**
  - Pinpoint the slowest `uri` and check if CPU throttling or DB pool contention matches the timing.
  - Tune CPU limits/replicas or query/pool settings in `helm/dcmusic/values.yaml` via Git.

## HighPodCPU
- **Severity:** warning
- **Namespace:** `dcmusic`
- **What to check:**
  - PromQL: `sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="dcmusic", container!=""}[5m])) / sum by (pod) (kube_pod_container_resource_limits{namespace="dcmusic", resource="cpu"})`.
  - PromQL: `rate(http_server_requests_seconds_count{namespace="dcmusic"}[5m])` (traffic spike vs runaway loop).
- **Common causes:**
  - Legitimate traffic surge with fixed replica count.
  - Heavy GC churn due to near-limit memory usage.
  - Tight CPU loop or expensive audio upload/streaming work.
- **Safe remediation (GitOps):**
  - Check whether HTTP request rate rose alongside CPU.
  - If sustained under normal traffic, profile the pod; for traffic growth, increase `replicaCount` or enable HPA in `helm/dcmusic/values.yaml` via Git.

## BackendHighErrorLogs
- **Severity:** warning
- **Namespace:** `dcmusic`
- **What to check:**
  - LogQL: `{namespace="dcmusic", container="backend"} |= "ERROR"`.
  - PromQL: compare against `HighErrorRate` (`status=~"5.."`) to gauge user impact.
- **Common causes:**
  - Noisy handled errors, intermittent upstream/RDS timeouts, or validation/auth issues.
- **Safe remediation (GitOps):**
  - Group the top recurring ERROR signatures from Loki and check whether they correlate with 5xx responses or a recent deploy.

## BackendExceptionSpike
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - LogQL: `{namespace="dcmusic", container="backend"} |~ "OutOfMemoryError|StackOverflowError|NullPointerException|SQLException|CommunicationsException"`.
  - K8s: check pod restarts and `last_terminated` reasons.
- **Common causes:**
  - Specific critical Java exception repeating on requests (bug, null payload, DB error, or OOM).
- **Safe remediation (GitOps):**
  - Pull the exact exception class and top stack frame from Loki.
  - If `OutOfMemoryError`, follow memory mitigation; if `CommunicationsException`/`SQLException`, check RDS/HikariCP; if `NullPointerException`, inspect the latest release and consider rollback.

## FrontendNginx5xxLogs
- **Severity:** warning
- **Namespace:** `dcmusic`
- **What to check:**
  - LogQL: `{namespace="dcmusic", container="frontend"} |~ "\" 50[0-9] "`.
  - K8s: verify `backend` pod readiness and Service endpoints (`kubectl get endpoints -n dcmusic`).
- **Common causes:**
  - `502 Bad Gateway`: Nginx cannot reach `backend` upstream (pod down, wrong host/port, DNS/Service mismatch).
  - `504 Gateway Timeout`: backend request exceeded Nginx proxy timeout.
  - `500 Internal Server Error`: backend error proxied through Nginx or Nginx internal issue.
- **Safe remediation (GitOps):**
  - Check whether status is `502`, `504`, or `500` in Loki logs, then verify backend pod health and Nginx upstream config.
