"""FastAPI HTTP server for Alertmanager webhooks and synchronous /analyze testing."""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.agent import TroubleshootingAgent
from app.config import Settings
from app.dedup import AlertDeduplicator
from app.models import AlertItem, parse_alertmanager_payload
from app.slack import post_slack_report
from app.tools.k8s import KubernetesTool
from app.tools.loki import LokiTool
from app.tools.prometheus import PrometheusTool
from app.tools.registry import ToolRegistry
from app.tools.runbooks import AlertRunbookStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# Prevent httpx from logging full Slack webhook URLs at INFO level
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("ai_agent.api")

settings = Settings.from_env()
dedup = AlertDeduplicator(cooldown_seconds=settings.dedup_cooldown_seconds)
runbooks = AlertRunbookStore(settings.runbooks_dir)
tools = ToolRegistry(
    prometheus=PrometheusTool(settings.prometheus_url, settings.http_timeout_seconds),
    loki=LokiTool(settings.loki_url, settings.http_timeout_seconds, settings.loki_lookback_minutes),
    k8s=KubernetesTool(settings.allowed_namespaces, enabled=settings.k8s_enabled),
    runbooks=runbooks,
    max_output_chars=settings.max_tool_output_chars,
)
agent = TroubleshootingAgent(settings=settings, tools=tools)

app = FastAPI(title="DC Music AI Troubleshooting Agent", version="1.0.0")


def _process_alert(alert: AlertItem, post_to_slack: bool = True) -> dict[str, Any]:
    logger.info("Investigating alert=%s target=%s", alert.alertname, alert.target)
    report = agent.investigate(alert)
    posted = False
    if post_to_slack:
        try:
            posted = post_slack_report(
                webhook_url=settings.slack_webhook_url,
                report=report,
                channel=settings.slack_channel,
            )
            if posted:
                logger.info("Posted RCA to Slack for alert=%s", alert.alertname)
            else:
                logger.info("Slack webhook not configured (or placeholder); skipping Slack post.")
        except Exception as exc:
            logger.error("Failed to post RCA to Slack for %s: %s", alert.alertname, exc)
    result = asdict(report)
    result["slack_posted"] = posted
    return result


@app.get("/healthz")
def healthz() -> dict[str, Any]:
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "llm_configured": bool(settings.llm_api_key),
        "k8s_enabled": settings.k8s_enabled,
        "allowed_namespaces": list(settings.allowed_namespaces),
        "alert_runbooks": runbooks.entry_count,
    }


@app.get("/readyz")
def readyz() -> dict[str, str]:
    return {"status": "ready"}


@app.post("/webhook/alert")
async def alertmanager_webhook(request: Request, background_tasks: BackgroundTasks) -> JSONResponse:
    """Receive Alertmanager webhook payloads, return 202 fast, and investigate asynchronously."""
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON payload."})
    alerts = parse_alertmanager_payload(payload)

    queued: list[str] = []
    skipped: list[str] = []

    for alert in alerts:
        if alert.status == "resolved":
            dedup.clear(alert.dedup_key)
            skipped.append(f"{alert.alertname}:resolved")
            continue
        if alert.alertname in {"Watchdog", "InfoInhibitor"}:
            skipped.append(f"{alert.alertname}:ignored")
            continue
        if not dedup.should_investigate(alert.dedup_key):
            skipped.append(f"{alert.alertname}:cooldown")
            continue

        background_tasks.add_task(_process_alert, alert, True)
        queued.append(f"{alert.alertname} ({alert.target})")

    logger.info("Webhook received: queued=%s skipped=%s", queued, skipped)
    return JSONResponse(
        status_code=202,
        content={"queued": queued, "skipped": skipped},
    )


@app.post("/analyze")
async def analyze_sync(
    request: Request,
    post_slack: bool = Query(default=False, description="Also post the RCA to Slack"),
) -> JSONResponse:
    """Synchronous endpoint for local testing with sample Alertmanager JSON payloads."""
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid JSON payload."})
    alerts = parse_alertmanager_payload(payload)
    if not alerts:
        return JSONResponse(status_code=400, content={"error": "No alerts found in payload."})

    # Run blocking HTTP/K8s calls off the event loop so /healthz stays responsive.
    results = [
        await run_in_threadpool(_process_alert, alert, post_slack)
        for alert in alerts[:3]
    ]
    return JSONResponse(status_code=200, content={"reports": results})
