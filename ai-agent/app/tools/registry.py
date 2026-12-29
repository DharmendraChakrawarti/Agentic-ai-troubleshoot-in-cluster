"""Tool schema definitions and safe execution dispatcher (redacts & truncates all outputs)."""

from __future__ import annotations

import json
from typing import Any

from app.redact import redact_secrets, truncate_text
from app.tools.k8s import KubernetesTool
from app.tools.loki import LokiTool
from app.tools.prometheus import PrometheusTool
from app.tools.runbooks import AlertRunbookStore

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "query_prometheus",
        "description": (
            "Run a read-only instant PromQL query to inspect DC Music or monitoring metrics "
            "(CPU/memory vs limits, HTTP 5xx rate, P95 latency, HikariCP DB pool, pod restarts)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "promql": {
                    "type": "string",
                    "description": "Valid PromQL expression, e.g. kube_pod_container_status_restarts_total{namespace='dcmusic'}",
                }
            },
            "required": ["promql"],
        },
    },
    {
        "name": "query_loki",
        "description": (
            "Run a read-only LogQL query over container logs in Loki to find ERROR, Exception, "
            "timeout, HikariCP, or Nginx 5xx lines."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "logql": {
                    "type": "string",
                    "description": "Valid LogQL selector/filter, e.g. {namespace='dcmusic', container='backend'} |= 'ERROR'",
                },
                "minutes": {
                    "type": "integer",
                    "description": "Lookback window in minutes (1-120, default 15).",
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum log lines to return (1-100, default 40).",
                },
            },
            "required": ["logql"],
        },
    },
    {
        "name": "get_k8s_pod_diagnostics",
        "description": (
            "Inspect read-only Kubernetes pod status, container termination reason/exit code, "
            "restarts, resource limits, recent events, and current/previous container logs."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "namespace": {
                    "type": "string",
                    "description": "Target namespace (must be in ALLOWED_NAMESPACES, e.g. dcmusic or monitoring).",
                },
                "pod": {
                    "type": "string",
                    "description": "Optional exact pod name; omit to inspect unhealthy pods first.",
                },
                "container": {
                    "type": "string",
                    "description": "Optional container name (e.g. backend, frontend).",
                },
                "tail_lines": {
                    "type": "integer",
                    "description": "Tail lines to read from pod logs (1-120, default 50).",
                },
            },
            "required": ["namespace"],
        },
    },
    {
        "name": "get_alert_runbook",
        "description": (
            "Fetch the dedicated runtime troubleshooting runbook for an exact alertname "
            "from ai-agent/runbooks/ (returns exact PromQL/LogQL checks, causes, and GitOps fixes)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "alertname": {
                    "type": "string",
                    "description": "Exact Alertmanager alertname, e.g. ContainerOOMKilled or DBConnectionPoolExhausted.",
                }
            },
            "required": ["alertname"],
        },
    },
]


def _redact_obj(value: Any) -> Any:
    """Recursively redact secrets inside dicts/lists/strings while keeping valid structure."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, dict):
        return {k: _redact_obj(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_obj(item) for item in value]
    return value


class ToolRegistry:
    def __init__(
        self,
        prometheus: PrometheusTool,
        loki: LokiTool,
        k8s: KubernetesTool,
        runbooks: AlertRunbookStore | None = None,
        max_output_chars: int = 4000,
    ) -> None:
        self._prometheus = prometheus
        self._loki = loki
        self._k8s = k8s
        self._runbooks = runbooks
        self._max_output_chars = max_output_chars

    @property
    def definitions(self) -> list[dict[str, Any]]:
        return TOOL_DEFINITIONS

    def execute_raw(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        """Dispatch a tool call safely and return a redacted Python dict (never broken JSON)."""
        try:
            if name == "query_prometheus":
                raw = self._prometheus.query(str(args.get("promql", "")))
            elif name == "query_loki":
                raw = self._loki.query_logs(
                    logql=str(args.get("logql", "")),
                    minutes=args.get("minutes"),
                    limit=args.get("limit", 40),
                )
            elif name == "get_k8s_pod_diagnostics":
                raw = self._k8s.get_pod_diagnostics(
                    namespace=str(args.get("namespace", "dcmusic")),
                    pod=str(args.get("pod", "")),
                    container=str(args.get("container", "")),
                    tail_lines=args.get("tail_lines", 50),
                )
            elif name == "get_alert_runbook":
                entry = self._runbooks.get(str(args.get("alertname", ""))) if self._runbooks else None
                raw = {"found": entry is not None, "runbook": entry}
            else:
                raw = {"error": f"Unknown tool: {name}"}
        except Exception as exc:
            raw = {"error": f"Tool '{name}' raised an error: {exc}"}

        return _redact_obj(raw)

    def execute(self, name: str, args: dict[str, Any]) -> str:
        """Dispatch a tool call safely and return redacted, size-bounded VALID JSON text."""
        cleaned = self.execute_raw(name, args)
        serialized = json.dumps(cleaned, ensure_ascii=False, default=str)
        if len(serialized) <= self._max_output_chars:
            return serialized

        # First shrink large embedded log strings inside K8s diagnostics
        if isinstance(cleaned.get("logs"), dict):
            cleaned["logs"] = {
                k: truncate_text(str(v), max(400, self._max_output_chars // 4))
                for k, v in cleaned["logs"].items()
            }
            serialized = json.dumps(cleaned, ensure_ascii=False, default=str)
            if len(serialized) <= self._max_output_chars:
                return serialized

        # Final fallback: always return valid JSON wrapper around truncated preview
        return json.dumps(
            {
                "truncated": True,
                "original_chars": len(serialized),
                "preview": truncate_text(serialized, max(200, self._max_output_chars - 120)),
            },
            ensure_ascii=False,
        )
