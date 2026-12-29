# Runtime Alert Runbooks — Memory & OOM

## ContainerOOMKilled
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - K8s: `last_state.terminated.reason == "OOMKilled"`, `exit_code == 137`, container memory limit (`768Mi` backend / `128Mi` frontend in `helm/dcmusic/values.yaml`).
  - PromQL: `container_memory_working_set_bytes{namespace="dcmusic"}` vs `kube_pod_container_resource_limits{namespace="dcmusic", resource="memory"}`.
  - LogQL: `{namespace="dcmusic", container="backend"} |~ "(?i)OutOfMemoryError|upload|heap"`.
- **Common causes:**
  - JVM heap + metaspace/native memory exceeding the container limit (Spring Boot without `MaxRAMPercentage`).
  - Large audio upload buffering or unbounded in-memory cache in `backend`.
  - Undersized memory limit for current traffic.
- **Safe remediation (GitOps):**
  - Verify current usage: `kubectl top pod -n dcmusic` and `kubectl describe pod <pod> -n dcmusic`.
  - Set `JAVA_TOOL_OPTIONS=-XX:MaxRAMPercentage=70.0` for `backend` and/or bump `resources.limits.memory` in `helm/dcmusic/values.yaml` via Git commit (let ArgoCD sync).

## HighMemoryUsage
- **Severity:** warning
- **Namespace:** `dcmusic`
- **What to check:**
  - PromQL: `sum(container_memory_working_set_bytes{namespace="dcmusic", container!=""}) by (pod) / sum(kube_pod_container_resource_limits{namespace="dcmusic", resource="memory"}) by (pod)`.
  - PromQL (JVM): `jvm_memory_used_bytes{namespace="dcmusic"}` by `area` (`heap` vs `nonheap`).
  - LogQL: `{namespace="dcmusic"} |~ "(?i)OutOfMemory|GC overhead|upload"`.
- **Common causes:**
  - Sustained upward trend suggests a memory leak or unclosed streams during file upload/playback.
  - Flat plateau near 85% suggests heap sizing or container limit is too tight.
- **Safe remediation (GitOps):**
  - Confirm whether memory climbs continuously or stabilizes after GC.
  - Adjust JVM flags or `resources.limits.memory` in `helm/dcmusic/values.yaml` via Git PR before an OOMKill occurs.
