"""Alertmanager payload parsing and RCA report data structures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AlertItem:
    status: str
    alertname: str
    severity: str
    namespace: str
    pod: str
    container: str
    deployment: str
    summary: str
    description: str
    starts_at: str
    fingerprint: str
    labels: dict[str, str] = field(default_factory=dict)
    annotations: dict[str, str] = field(default_factory=dict)
    generator_url: str = ""

    @property
    def target(self) -> str:
        parts = [self.namespace]
        if self.pod:
            parts.append(self.pod)
        elif self.deployment:
            parts.append(self.deployment)
        base = "/".join(p for p in parts if p)
        if self.container:
            return f"{base} ({self.container})"
        return base or "cluster"

    @property
    def dedup_key(self) -> str:
        if self.fingerprint:
            return self.fingerprint
        return f"{self.alertname}:{self.namespace}:{self.pod}:{self.container}:{self.deployment}"

    def to_prompt_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "alertname": self.alertname,
            "severity": self.severity,
            "namespace": self.namespace,
            "pod": self.pod,
            "container": self.container,
            "deployment": self.deployment,
            "summary": self.summary,
            "description": self.description,
            "starts_at": self.starts_at,
            "labels": self.labels,
        }


@dataclass(frozen=True)
class RCAReport:
    alert: AlertItem
    root_cause: str
    evidence: list[str]
    suggested_steps: list[str]
    confidence: str
    runbook: str = ""
    mode: str = "llm"  # "llm" or "fallback"
    tools_used: list[str] = field(default_factory=list)


def parse_alertmanager_payload(payload: dict[str, Any]) -> list[AlertItem]:
    """Parse an Alertmanager webhook v4 payload into AlertItem objects."""
    raw_alerts = payload.get("alerts")
    if not isinstance(raw_alerts, list):
        return []

    parsed: list[AlertItem] = []
    for raw in raw_alerts:
        if not isinstance(raw, dict):
            continue
        labels = {str(k): str(v) for k, v in (raw.get("labels") or {}).items()}
        annotations = {str(k): str(v) for k, v in (raw.get("annotations") or {}).items()}

        status = str(raw.get("status") or payload.get("status") or "firing").lower()
        parsed.append(
            AlertItem(
                status=status,
                alertname=labels.get("alertname") or "UnknownAlert",
                severity=labels.get("severity") or "warning",
                namespace=labels.get("namespace") or "dcmusic",
                pod=labels.get("pod") or "",
                container=labels.get("container") or "",
                deployment=labels.get("deployment") or labels.get("statefulset") or labels.get("daemonset") or "",
                summary=annotations.get("summary") or "",
                description=annotations.get("description") or "",
                starts_at=str(raw.get("startsAt", "")),
                fingerprint=str(raw.get("fingerprint", "")),
                labels=labels,
                annotations=annotations,
                generator_url=str(raw.get("generatorURL", "")),
            )
        )
    return parsed
