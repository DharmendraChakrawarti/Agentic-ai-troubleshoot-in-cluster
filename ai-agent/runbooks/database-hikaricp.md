# Runtime Alert Runbooks — Database & HikariCP

## DBConnectionPoolExhausted
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - PromQL:
    - `hikaricp_connections_active{namespace="dcmusic"}`
    - `hikaricp_connections_max{namespace="dcmusic"}`
    - `hikaricp_connections_pending{namespace="dcmusic"}`
  - LogQL: `{namespace="dcmusic", container="backend"} |~ "(?i)HikariPool|JDBC|Communications|timeout|SQLException"`.
- **Common causes:**
  - Slow or locked MySQL queries holding connections open.
  - Connection leak or spike in concurrent API requests exceeding pool size.
  - Network/security-group disruption or RDS CPU/memory saturation.
- **Safe remediation (GitOps):**
  - Check affected pod metrics and slow/timeout logs; correlate with `HighResponseLatency` and `HighErrorRate`.
  - Verify RDS health, active connections, and security group connectivity in AWS Console.
  - Only increase HikariCP pool size if RDS `max_connections` has headroom (remember total = `pool_size * replica_count`).

## DatabaseConnectionLogErrors
- **Severity:** critical
- **Namespace:** `dcmusic`
- **What to check:**
  - LogQL: `{namespace="dcmusic", container="backend"} |~ "Communications link failure|Unable to acquire JDBC Connection|HikariPool-.*Connection is not available"`.
  - PromQL: `hikaricp_connections_pending{namespace="dcmusic"}` and `hikaricp_connections_timeout_total{namespace="dcmusic"}`.
- **Common causes:**
  - RDS MySQL unreachable (instance stopped, failover, SG rule change, DNS issue).
  - Wrong or rotated DB credentials in Kubernetes Secret.
  - Pool exhausted by slow queries or connection leaks.
- **Safe remediation (GitOps):**
  - Confirm RDS instance status and endpoint reachability from a pod inside the VPC.
  - Do NOT log or paste raw DB passwords/JDBC credentials. If credentials rotated, update the external secret and restart pods via rollout.
