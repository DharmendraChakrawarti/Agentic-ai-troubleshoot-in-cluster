"""Secret redaction utilities applied before text leaves the cluster to an LLM or Slack."""

from __future__ import annotations

import re

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Slack incoming webhooks
    (
        re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9_/-]+"),
        "[REDACTED_SLACK_WEBHOOK]",
    ),
    # JWTs (before generic Bearer so JWTs are tagged specifically)
    (
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
        "[REDACTED_JWT]",
    ),
    # Bearer tokens
    (
        re.compile(r"(?i)(bearer\s+)(?!\[REDACTED)[A-Za-z0-9._~+/=-]{12,}"),
        r"\1[REDACTED_TOKEN]",
    ),
    # AWS access keys
    (
        re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
        "[REDACTED_AWS_KEY]",
    ),
    # LLM provider API keys (OpenAI/Anthropic/xAI/Groq/custom grok_)
    (
        re.compile(r"\b(?:xai-[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9_-]{20,}|grok_[A-Za-z0-9_-]{20,}|sk-(?:ant-)?[A-Za-z0-9_-]{20,})\b"),
        "[REDACTED_LLM_KEY]",
    ),
    # JDBC credentials in URLs or query strings
    (
        re.compile(r"(?i)(jdbc:[a-z0-9]+://)([^/\s:@]+):(?!\[REDACTED)([^/\s@]+)@"),
        r"\1\2:[REDACTED]@",
    ),
    (
        re.compile(r"(?i)((?:user|username|password|passwd|pwd)=)(?!\[REDACTED)([^&\s,;'\"]+)"),
        r"\1[REDACTED]",
    ),
    # Generic key/value secret assignments in logs or env dumps
    (
        re.compile(
            r"""(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|private[_-]?key|jwt[_-]?secret)(\s*[:=]\s*)(["']?)(?!\[REDACTED)([^\s"',;}\]]{4,})\3"""
        ),
        r"\1\2[REDACTED]",
    ),
)


def redact_secrets(text: str) -> str:
    """Redact common credentials, tokens, and webhook URLs from logs and tool outputs."""
    if not text:
        return text
    cleaned = text
    for pattern, replacement in _PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def truncate_text(text: str, max_chars: int = 4000) -> str:
    """Bound text size so tool outputs do not blow up LLM context limits."""
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    head = int(max_chars * 0.7)
    tail = max_chars - head - 40
    if tail <= 0:
        return text[:max_chars] + "...[truncated]"
    return f"{text[:head]}\n...[truncated {len(text) - head - tail} chars]...\n{text[-tail:]}"
