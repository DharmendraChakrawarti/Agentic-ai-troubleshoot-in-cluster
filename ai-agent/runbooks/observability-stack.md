# Runtime Alert Runbooks — Observability Stack

## LokiDown
- **Severity:** critical
- **Namespace:** `monitoring`
- **What to check:**
  - K8s: `get_k8s_pod_diagnostics(namespace="monitoring")` targeting StatefulSet `loki`.
  - PromQL: `kube_statefulset_status_replicas_ready{namespace="monitoring", statefulset="loki"}`.
  - LogQL/K8s logs: check `previous_logs` and events on the `loki-0` pod.
- **Common causes:**
  - OOMKilled or memory limit hit during heavy log ingestion/queries.
  - Disk pressure or PVC/storage issue on the node.
  - Bad ruler/config reload error in `loki-alert-rules`.
- **Safe remediation (GitOps):**
  - Run `kubectl describe statefulset loki -n monitoring` and `kubectl describe pod loki-0 -n monitoring`.
  - Check `kubectl logs -p loki-0 -n monitoring --tail=100` for config/OOM errors.
  - Adjust Loki memory/config in `monitoring/loki/values.yaml` via Git if resource-constrained.

## PromtailDown
- **Severity:** warning
- **Namespace:** `monitoring`
- **What to check:**
  - K8s: `get_k8s_pod_diagnostics(namespace="monitoring")` for DaemonSet `promtail` pods.
  - PromQL: `kube_daemonset_status_number_unavailable{namespace="monitoring", daemonset="promtail"}`.
- **Common causes:**
  - Node NotReady or disk pressure preventing DaemonSet scheduling.
  - Promtail pod crashing or unable to push to `http://loki.monitoring.svc.cluster.local:3100`.
  - Insufficient node resources or missing tolerations.
- **Safe remediation (GitOps):**
  - Run `kubectl get ds promtail -n monitoring` and `kubectl get pods -n monitoring -l app.kubernetes.io/name=promtail -o wide`.
  - Verify Loki is healthy first (`LokiDown`), then inspect the unavailable Promtail pod's events/logs.
