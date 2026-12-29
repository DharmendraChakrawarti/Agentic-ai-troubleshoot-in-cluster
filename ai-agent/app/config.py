"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash-lite",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
    "grok": "grok-3-mini",
    "groq": "llama-3.3-70b-versatile",
}

DEFAULT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "grok": "https://api.x.ai/v1",
    "groq": "https://api.groq.com/openai/v1",
}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _default_runbooks_dir() -> str:
    in_container = Path("/app/runbooks")
    if in_container.exists():
        return str(in_container)
    return str(Path(__file__).resolve().parents[1] / "runbooks")


@dataclass(frozen=True)
class Settings:
    # LLM configuration (optional — falls back to deterministic summary if unset)
    llm_provider: str = "gemini"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_base_url: str = ""

    # In-cluster observability endpoints
    prometheus_url: str = "http://prometheus-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090"
    loki_url: str = "http://loki.monitoring.svc.cluster.local:3100"
    alertmanager_url: str = "http://prometheus-kube-prometheus-alertmanager.monitoring.svc.cluster.local:9093"

    # Slack output (optional when running /analyze dry-runs locally)
    slack_webhook_url: str = ""
    slack_channel: str = "#dcmusic-alerts"

    # Dedicated alert-specific runtime runbooks directory (ai-agent/runbooks/)
    runbooks_dir: str = ""

    # Safety & rate-limit guardrails
    allowed_namespaces: tuple[str, ...] = ("dcmusic", "monitoring")
    dedup_cooldown_seconds: int = 900
    max_tool_steps: int = 6
    investigation_timeout_seconds: float = 60.0
    http_timeout_seconds: float = 15.0
    max_tool_output_chars: int = 4000
    loki_lookback_minutes: int = 15
    k8s_enabled: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
        if provider not in DEFAULT_MODELS:
            provider = "gemini"

        api_key = (
            os.getenv("LLM_API_KEY", "").strip()
            or os.getenv("GEMINI_API_KEY", "").strip()
            or os.getenv("OPENAI_API_KEY", "").strip()
            or os.getenv("ANTHROPIC_API_KEY", "").strip()
            or os.getenv("XAI_API_KEY", "").strip()
            or os.getenv("GROK_API_KEY", "").strip()
            or os.getenv("GROQ_API_KEY", "").strip()
        )
        model = os.getenv("LLM_MODEL", "").strip() or DEFAULT_MODELS[provider]
        base_url = os.getenv("LLM_BASE_URL", "").strip() or DEFAULT_BASE_URLS.get(provider, "")

        raw_ns = os.getenv("ALLOWED_NAMESPACES", "dcmusic,monitoring")
        allowed_ns = tuple(ns.strip() for ns in raw_ns.split(",") if ns.strip())

        k8s_enabled = os.getenv("K8S_ENABLED", "true").strip().lower() not in {"0", "false", "no"}

        return cls(
            llm_provider=provider,
            llm_api_key=api_key,
            llm_model=model,
            llm_base_url=base_url.rstrip("/"),
            prometheus_url=os.getenv(
                "PROMETHEUS_URL",
                "http://prometheus-kube-prometheus-prometheus.monitoring.svc.cluster.local:9090",
            ).rstrip("/"),
            loki_url=os.getenv(
                "LOKI_URL",
                "http://loki.monitoring.svc.cluster.local:3100",
            ).rstrip("/"),
            alertmanager_url=os.getenv(
                "ALERTMANAGER_URL",
                "http://prometheus-kube-prometheus-alertmanager.monitoring.svc.cluster.local:9093",
            ).rstrip("/"),
            slack_webhook_url=os.getenv("SLACK_WEBHOOK_URL", "").strip(),
            slack_channel=os.getenv("SLACK_CHANNEL", "#dcmusic-alerts").strip(),
            runbooks_dir=os.getenv("RUNBOOKS_DIR", "").strip() or _default_runbooks_dir(),
            allowed_namespaces=allowed_ns or ("dcmusic", "monitoring"),
            dedup_cooldown_seconds=_env_int("DEDUP_COOLDOWN_SECONDS", 900),
            max_tool_steps=_env_int("MAX_TOOL_STEPS", 6),
            investigation_timeout_seconds=_env_float("INVESTIGATION_TIMEOUT_SECONDS", 60.0),
            http_timeout_seconds=_env_float("HTTP_TIMEOUT_SECONDS", 15.0),
            max_tool_output_chars=_env_int("MAX_TOOL_OUTPUT_CHARS", 4000),
            loki_lookback_minutes=_env_int("LOKI_LOOKBACK_MINUTES", 15),
            k8s_enabled=k8s_enabled,
        )
