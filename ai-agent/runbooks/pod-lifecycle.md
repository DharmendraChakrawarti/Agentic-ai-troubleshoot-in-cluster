# Runtime Alert Runbooks — Pod Lifecycle & Availability

## PodCrashLooping
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - K8s: `get_k8s_pod_diagnostics` for `restarts`, `last_terminated` (`reason`, `exit_code`), `waiting.message`, and `previous_logs`.
  - LogQL: `{namespace="dcmusic"} |~ "(?i)exception|error|failed|denied|refused"`.
- **Common causes:**
  - Exit code `137`: OOMKilled or SIGKILL during probe failure / shutdown.
  - Exit code `143`: Liveness probe killed Spring Boot while still booting (`initialDelaySeconds` too short or slow DB startup).
  - Exit code `1`: Application startup exception (bad env var, missing DB secret, schema mismatch, port conflict).
- **Safe remediation (GitOps):**
  - Inspect previous crash output: `kubectl logs -p <pod> -n dcmusic -c <container> --tail=100`.
  - Check recent rollout/events: `kubectl describe pod <pod> -n dcmusic`.
  - Fix probe timings, env vars, or image tag in `helm/dcmusic/values.yaml` via Git (ArgoCD sync); rollback in ArgoCD if triggered right after a deploy.

## PodNotReady
- **Severity:** warning
- **Namespace:** `dcmusic`
- **What to check:**
  - K8s: pod `phase`, `waiting.reason` (`ImagePullBackOff`, `CreateContainerConfigError`, `Pending`), readiness probe events.
  - PromQL: `kube_pod_status_ready{namespace="dcmusic", condition="true"}`.
- **Common causes:**
  - Failing `/actuator/health` readiness probe (e.g., RDS unreachable or slow boot).
  - Missing Secret/ConfigMap, ECR image pull error, or insufficient node CPU/memory (`FailedScheduling`).
- **Safe remediation (GitOps):**
  - Run `kubectl describe pod <pod> -n dcmusic` and inspect the `Events` section.
  - If `FailedScheduling`, check node capacity (`kubectl describe nodes`). If probe failure, check `backend` logs and DB health.

## DCMusicBackendDown
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - K8s: deployment available replicas, pod phases, termination reasons, and recent Warning events.
  - PromQL: `up{namespace="dcmusic", job=~".*backend.*"}` and `kube_deployment_status_replicas_available{namespace="dcmusic", deployment=~".*backend.*"}`.
  - LogQL: `{namespace="dcmusic", container="backend"} |~ "(?i)error|exception|communications|killed"`.
- **Common causes:**
  - All backend pods failing readiness/liveness probes, crash-looping, or stuck in `ImagePullBackOff`.
  - Broken ServiceMonitor or scrape target/port mismatch (if pods are healthy but `up == 0`).
  - RDS MySQL outage preventing Spring Boot startup or `/actuator/health` from returning `UP`.
- **Safe remediation (GitOps):**
  - Verify pods and endpoints: `kubectl get pods,endpoints -n dcmusic`.
  - If caused by a recent release, roll back the image tag in Git/ArgoCD rather than patching the Deployment directly.

## DCMusicFrontendDown
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - K8s: frontend deployment replicas, pod status, and events.
  - LogQL: `{namespace="dcmusic", container="frontend"} |~ "(?i)error|emerg|crit|upstream"`.
- **Common causes:**
  - Nginx config error on startup (`emerg`), bad image pull, or node scheduling pressure.
- **Safe remediation (GitOps):**
  - Inspect `kubectl describe deploy -n dcmusic` and `kubectl logs -l app=frontend -n dcmusic --tail=50`.
  - Roll back the frontend image tag via Git/ArgoCD if a recent deploy introduced the failure.
