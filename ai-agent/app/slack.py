"""Slack webhook formatter and sender for RCA reports."""

from __future__ import annotations

from typing import Any

from app.models import RCAReport
from app.redact import redact_secrets


def format_slack_payload(report: RCAReport, channel: str = "#dcmusic-alerts") -> dict[str, Any]:
    """Build a Slack webhook payload containing the structured RCA report."""
    alert = report.alert
    color = "#D93025" if alert.severity == "critical" else "#F29900"

    evidence_text = "\n".join(f"• {redact_secrets(item)}" for item in report.evidence[:6])
    steps_text = "\n".join(
        f"{idx}. {redact_secrets(step)}" for idx, step in enumerate(report.suggested_steps[:6], start=1)
    )
    meta_parts = [
        f"*Confidence:* {report.confidence}",
        f"*Mode:* {report.mode}",
    ]
    if report.runbook:
        meta_parts.append(f"*Runbook:* `{report.runbook}`")
    if report.tools_used:
        unique_tools = list(dict.fromkeys(report.tools_used))
        meta_parts.append(f"*Tools:* {', '.join(unique_tools)}")

    title = f"🤖 AI Troubleshooting Report — {alert.alertname} ({alert.severity})"
    body = (
        f"*Target:* `{alert.target}`\n"
        f"*Likely Root Cause:* {redact_secrets(report.root_cause)}\n\n"
        f"*Evidence:*\n{evidence_text}\n\n"
        f"*Suggested Next Steps:*\n{steps_text}\n\n"
        + " · ".join(meta_parts)
    )

    return {
        "channel": channel,
        "username": "DC Music AI Troubleshooter",
        "icon_emoji": ":mag_right:",
        "attachments": [
            {
                "color": color,
                "fallback": f"{title}: {redact_secrets(report.root_cause)}",
                "title": title,
                "text": body,
                "mrkdwn_in": ["text"],
            }
        ],
    }


def post_slack_report(webhook_url: str, report: RCAReport, channel: str = "#dcmusic-alerts", timeout_seconds: float = 10.0) -> bool:
    """Post an RCA report to Slack. Returns False cleanly if webhook is unset or placeholder."""
    if not webhook_url or "PLACEHOLDER" in webhook_url:
        return False

    import httpx

    payload = format_slack_payload(report, channel=channel)
    with httpx.Client(timeout=timeout_seconds) as client:
        resp = client.post(webhook_url, json=payload)
        resp.raise_for_status()
    return True
