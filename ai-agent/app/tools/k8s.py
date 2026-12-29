"""Read-only Kubernetes diagnostics tool (never reads Secrets, never mutates state)."""

from __future__ import annotations

from typing import Any


class KubernetesTool:
    def __init__(
        self,
        allowed_namespaces: tuple[str, ...] = ("dcmusic", "monitoring"),
        enabled: bool = True,
    ) -> None:
        self._allowed = frozenset(allowed_namespaces)
        self._enabled = enabled
        self._core = None
        self._apps = None
        self._init_error: str | None = None

    def _ensure_clients(self) -> bool:
        if not self._enabled:
            self._init_error = "Kubernetes diagnostics disabled (K8S_ENABLED=false)."
            return False
        if self._core is not None:
            return True
        try:
            from kubernetes import client, config

            try:
                config.load_incluster_config()
            except config.ConfigException:
                config.load_kube_config()
            self._core = client.CoreV1Api()
            return True
        except Exception as exc:
            self._init_error = f"Kubernetes client unavailable: {exc}"
            return False

    def _check_namespace(self, namespace: str) -> str | None:
        ns = (namespace or "").strip()
        if not ns:
            return "Namespace is required."
        if ns not in self._allowed:
            return f"Namespace '{ns}' is not in ALLOWED_NAMESPACES ({sorted(self._allowed)})."
        return None

    def get_pod_diagnostics(
        self,
        namespace: str,
        pod: str = "",
        container: str = "",
        tail_lines: int = 50,
    ) -> dict[str, Any]:
        """Collect pod status, container termination reasons, restarts, events, and logs."""
        ns_err = self._check_namespace(namespace)
        if ns_err:
            return {"error": ns_err}
        if not self._ensure_clients():
            return {"error": self._init_error or "Kubernetes client unavailable."}

        tail = max(1, min(int(tail_lines), 120))
        requested_pod_not_found = ""
        try:
            if pod:
                try:
                    pods = [self._core.read_namespaced_pod(name=pod, namespace=namespace)]
                except Exception as exc:
                    if getattr(exc, "status", None) != 404:
                        raise
                    requested_pod_not_found = pod
                    pod_list = self._core.list_namespaced_pod(namespace=namespace)
                    pods = sorted(
                        pod_list.items,
                        key=lambda p: (
                            p.status.phase == "Running"
                            and all((cs.ready for cs in (p.status.container_statuses or []))),
                            p.metadata.name,
                        ),
                    )[:6]
            else:
                pod_list = self._core.list_namespaced_pod(namespace=namespace)
                # Prioritize unhealthy pods first
                pods = sorted(
                    pod_list.items,
                    key=lambda p: (
                        p.status.phase == "Running"
                        and all((cs.ready for cs in (p.status.container_statuses or []))),
                        p.metadata.name,
                    ),
                )[:6]

            pod_summaries: list[dict[str, Any]] = []
            for p in pods:
                c_statuses: list[dict[str, Any]] = []
                for cs in p.status.container_statuses or []:
                    state_info: dict[str, Any] = {
                        "name": cs.name,
                        "ready": bool(cs.ready),
                        "restarts": int(cs.restart_count or 0),
                    }
                    if cs.state and cs.state.waiting:
                        state_info["waiting"] = {
                            "reason": cs.state.waiting.reason,
                            "message": (cs.state.waiting.message or "")[:240],
                        }
                    if cs.last_state and cs.last_state.terminated:
                        t = cs.last_state.terminated
                        state_info["last_terminated"] = {
                            "reason": t.reason,
                            "exit_code": t.exit_code,
                            "message": (t.message or "")[:240],
                        }
                    c_statuses.append(state_info)

                resources = {
                    c.name: {
                        "requests": (c.resources.requests or {}) if c.resources else {},
                        "limits": (c.resources.limits or {}) if c.resources else {},
                    }
                    for c in (p.spec.containers or [])
                }

                pod_summaries.append({
                    "name": p.metadata.name,
                    "phase": p.status.phase,
                    "node": p.spec.node_name,
                    "containers": c_statuses,
                    "resources": resources,
                })

            # Recent Warning events
            field_selector = f"involvedObject.name={pod}" if (pod and not requested_pod_not_found) else None
            if field_selector:
                ev_list = self._core.list_namespaced_event(namespace=namespace, field_selector=field_selector)
            else:
                ev_list = self._core.list_namespaced_event(namespace=namespace)
            events = [
                {
                    "type": e.type,
                    "reason": e.reason,
                    "object": e.involved_object.name if e.involved_object else "",
                    "count": e.count,
                    "message": (e.message or "")[:240],
                }
                for e in sorted(
                    ev_list.items,
                    key=lambda e: str(e.last_timestamp or e.event_time or ""),
                    reverse=True,
                )[:12]
            ]

            logs_sample: dict[str, str] = {}
            target_pod = ""
            default_container = None
            if pod and not requested_pod_not_found:
                target_pod = pod
                if pods and pods[0].spec.containers:
                    default_container = pods[0].spec.containers[0].name
            elif pod_summaries:
                target_pod = pod_summaries[0]["name"]
                if pods and pods[0].spec.containers:
                    default_container = pods[0].spec.containers[0].name
            if target_pod:
                target_container = container or default_container
                for previous in (True, False):
                    try:
                        raw = self._core.read_namespaced_pod_log(
                            name=target_pod,
                            namespace=namespace,
                            container=target_container,
                            tail_lines=tail,
                            previous=previous,
                        )
                        if raw:
                            key = "previous_logs" if previous else "current_logs"
                            logs_sample[key] = raw
                    except Exception:
                        continue

            result: dict[str, Any] = {
                "namespace": namespace,
                "pods": pod_summaries,
                "events": events,
                "logs": logs_sample,
            }
            if requested_pod_not_found:
                result["note"] = (
                    f"Requested pod '{requested_pod_not_found}' was not found (may have been replaced); "
                    "showing current pods in the namespace instead."
                )
            return result
        except Exception as exc:
            return {"error": f"Kubernetes diagnostics failed: {exc}"}
