"""Core alert troubleshooting agent with LLM tool-calling and deterministic fallback."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from app.config import Settings
from app.llm import LLMClient
from app.models import AlertItem, RCAReport
from app.redact import redact_secrets
from app.tools.registry import ToolRegistry

logger = logging.getLogger("ai_agent")

SYSTEM_PROMPT = """You are an SRE Alert Troubleshooting Agent for the DC Music platform running on Kubernetes (namespace: dcmusic, observability: monitoring).

Your stack:
- Backend: Spring Boot 3.2 (Java 17) + HikariCP -> RDS MySQL 8.0, container name "backend", port 8080, Actuator /actuator/health & /actuator/prometheus.
- Frontend: React + Nginx Alpine, container name "frontend", port 80.
- GitOps: ArgoCD reconciles Helm charts from helm/dcmusic/values.yaml — recommend Git commits rather than direct kubectl patches for persistent config changes.
- Observability: Prometheus, Alertmanager, Loki, Promtail, Grafana.

Rules:
1. Investigate using the read-only tools BEFORE concluding: fetch the alert's dedicated runtime runbook (`get_alert_runbook`), then verify against live Kubernetes pod diagnostics, Prometheus metrics, and Loki logs.
2. Stay strictly factual — cite exact metrics, exit codes, log snippets, or events returned by the tools. Never fabricate evidence.
3. Recommend only safe, read-only verification commands and GitOps-friendly remediation steps.
4. Return ONLY valid JSON matching this schema (no markdown fences):
{
  "root_cause": "1-2 concise sentences explaining the most likely root cause",
  "evidence": ["bullet 1 with exact metric/log/event", "bullet 2"],
  "suggested_steps": ["step 1 with exact kubectl command or file path", "step 2"],
  "confidence": "High | Medium | Low",
  "runbook": "filename.md#AlertName or empty string"
}
"""

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    text = raw_text.strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        pass

    fenced = _JSON_BLOCK_RE.search(text)
    if fenced:
        try:
            parsed = json.loads(fenced.group(1))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(text[start : end + 1])
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            pass
    return None


def _as_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [redact_secrets(str(item)).strip() for item in value if str(item).strip()]


class TroubleshootingAgent:
    def __init__(
        self,
        settings: Settings,
        tools: ToolRegistry,
        llm_client: LLMClient | None = None,
    ) -> None:
        self._settings = settings
        self._tools = tools
        if llm_client is not None:
            self._llm = llm_client
        elif settings.llm_api_key:
            self._llm = LLMClient(
                provider=settings.llm_provider,
                api_key=settings.llm_api_key,
                model=settings.llm_model,
                timeout_seconds=min(30.0, settings.investigation_timeout_seconds),
                base_url=settings.llm_base_url,
            )
        else:
            self._llm = None

    def investigate(self, alert: AlertItem) -> RCAReport:
        """Investigate a single firing alert and return a structured RCAReport."""
        deadline = time.monotonic() + self._settings.investigation_timeout_seconds

        if self._llm is not None:
            try:
                user_prompt = (
                    "Investigate this firing Alertmanager alert and return the RCA JSON:\n\n"
                    f"{json.dumps(alert.to_prompt_dict(), indent=2)}"
                )

                def _bounded_execute(name: str, args: dict[str, Any]) -> str:
                    if time.monotonic() > deadline:
                        return json.dumps({"error": "Investigation timeout budget reached."})
                    return self._tools.execute(name, args)

                raw_answer, tools_used = self._llm.run_investigation(
                    system_prompt=SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    tool_definitions=self._tools.definitions,
                    execute_tool=_bounded_execute,
                    max_steps=self._settings.max_tool_steps,
                )
                parsed = _extract_json_object(raw_answer)
                if parsed:
                    return RCAReport(
                        alert=alert,
                        root_cause=redact_secrets(str(parsed.get("root_cause", "Investigation complete."))),
                        evidence=_as_str_list(parsed.get("evidence")) or ["No concrete evidence returned."],
                        suggested_steps=_as_str_list(parsed.get("suggested_steps")) or [
                            f"kubectl describe pod {alert.pod} -n {alert.namespace}"
                            if alert.pod
                            else f"kubectl get pods -n {alert.namespace}"
                        ],
                        confidence=str(parsed.get("confidence", "Medium")),
                        runbook=redact_secrets(str(parsed.get("runbook", ""))).strip(),
                        mode="llm",
                        tools_used=tools_used,
                    )
                return RCAReport(
                    alert=alert,
                    root_cause=redact_secrets(raw_answer[:600]) or "LLM returned an empty response.",
                    evidence=["LLM did not return structured JSON; showing raw summary."],
                    suggested_steps=[f"kubectl get pods,events -n {alert.namespace}"],
                    confidence="Low",
                    mode="llm",
                    tools_used=tools_used,
                )
            except Exception as exc:
                logger.warning(
                    "LLM investigation failed for %s (%s); falling back to rule-based triage.",
                    alert.alertname,
                    redact_secrets(str(exc)),
                )

        return self._fallback_triage(alert)

    def _fallback_triage(self, alert: AlertItem) -> RCAReport:
        """Deterministic fallback when no LLM API key is set or the LLM call fails."""
        tools_used: list[str] = []
        evidence: list[str] = []
        runbook_ref = ""

        rb_raw = json.loads(self._tools.execute("get_alert_runbook", {"alertname": alert.alertname}))
        tools_used.append("get_alert_runbook")
        rb_entry = rb_raw.get("runbook") if rb_raw.get("found") else None
        if isinstance(rb_entry, dict):
            runbook_ref = f"{rb_entry.get('source', '')}#{rb_entry.get('alertname', '')}"

        k8s_raw = json.loads(
            self._tools.execute(
                "get_k8s_pod_diagnostics",
                {"namespace": alert.namespace, "pod": alert.pod, "container": alert.container, "tail_lines": 30},
            )
        )
        tools_used.append("get_k8s_pod_diagnostics")
        if "error" in k8s_raw:
            evidence.append(f"Kubernetes check unavailable: {k8s_raw['error']}")
        else:
            for p in (k8s_raw.get("pods") or [])[:3]:
                for c in p.get("containers") or []:
                    if c.get("last_terminated"):
                        t = c["last_terminated"]
                        evidence.append(
                            f"{p['name']}/{c['name']} last terminated: {t.get('reason')} (exit {t.get('exit_code')})"
                        )
                    elif not c.get("ready") or c.get("restarts", 0) > 0:
                        evidence.append(
                            f"{p['name']}/{c['name']} ready={c.get('ready')} restarts={c.get('restarts')}"
                        )

        safe_ns = re.sub(r'[^a-zA-Z0-9._-]', '', alert.namespace) or "dcmusic"
        safe_container = re.sub(r'[^a-zA-Z0-9._-]', '', alert.container)
        container_filter = f', container="{safe_container}"' if safe_container else ""
        logql = f'{{namespace="{safe_ns}"{container_filter}}} |~ "(?i)error|exception|oom|timeout|502|503|504"'
        loki_raw = json.loads(self._tools.execute("query_loki", {"logql": logql, "minutes": 15, "limit": 5}))
        tools_used.append("query_loki")
        if "error" in loki_raw:
            evidence.append(f"Loki check unavailable: {loki_raw['error']}")
        elif loki_raw.get("lines"):
            sample = loki_raw["lines"][0].get("line", "")[:180]
            evidence.append(f"Recent matching log ({loki_raw.get('line_count')} lines): {sample}")

        if not evidence:
            evidence.append(alert.description or alert.summary or f"Alert {alert.alertname} is firing.")

        target_cmd = (
            f"kubectl describe pod {alert.pod} -n {alert.namespace}"
            if alert.pod
            else f"kubectl get pods,events -n {alert.namespace}"
        )
        steps = [
            target_cmd,
            f"kubectl logs -n {alert.namespace} {alert.pod or '-l app=' + (alert.container or 'backend')} --tail=100",
        ]
        if runbook_ref:
            steps.append(f"Follow runtime guide: ai-agent/runbooks/{runbook_ref}")

        root_cause = alert.summary or alert.description or f"{alert.alertname} triggered in {alert.target}."
        return RCAReport(
            alert=alert,
            root_cause=redact_secrets(f"{root_cause} (automated fallback triage — LLM unavailable or no API key configured)"),
            evidence=[redact_secrets(e) for e in evidence],
            suggested_steps=steps,
            confidence="Low",
            runbook=runbook_ref,
            mode="fallback",
            tools_used=tools_used,
        )
