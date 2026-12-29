"""Unit tests for the DC Music AI Troubleshooting Agent (stdlib only)."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from app.agent import TroubleshootingAgent
from app.config import Settings
from app.dedup import AlertDeduplicator
from app.models import parse_alertmanager_payload
from app.redact import redact_secrets, truncate_text
from app.slack import format_slack_payload
from app.tools.k8s import KubernetesTool
from app.tools.registry import ToolRegistry
from app.tools.runbooks import AlertRunbookStore

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNBOOKS_DIR = Path(__file__).resolve().parents[1] / "runbooks"
SAMPLE_OOM = Path(__file__).resolve().parents[1] / "sample_alerts" / "oomkilled.json"


class _FakePrometheus:
    def query(self, promql: str) -> dict:
        return {"query": promql, "result_count": 1, "results": [{"metric": {}, "value": "0.995"}]}


class _FakeLoki:
    def query_logs(self, logql: str, minutes: int | None = None, limit: int = 40) -> dict:
        return {
            "query": logql,
            "lookback_minutes": minutes or 15,
            "line_count": 1,
            "lines": [
                {
                    "pod": "dcmusic-backend-6d9f7b-x2k9p",
                    "container": "backend",
                    "line": "ERROR JDBC password=supersecretvalue failed",
                }
            ],
        }


class _FakeK8s:
    def get_pod_diagnostics(self, namespace: str, pod: str = "", container: str = "", tail_lines: int = 50) -> dict:
        return {
            "namespace": namespace,
            "pods": [
                {
                    "name": pod or "dcmusic-backend-6d9f7b-x2k9p",
                    "phase": "Running",
                    "containers": [
                        {
                            "name": container or "backend",
                            "ready": False,
                            "restarts": 4,
                            "last_terminated": {"reason": "OOMKilled", "exit_code": 137},
                        }
                    ],
                }
            ],
            "events": [],
            "logs": {},
        }


class _FakeLLM:
    def run_investigation(self, system_prompt, user_prompt, tool_definitions, execute_tool, max_steps=6):
        rb = execute_tool("get_alert_runbook", {"alertname": "ContainerOOMKilled"})
        k8s = execute_tool("get_k8s_pod_diagnostics", {"namespace": "dcmusic", "pod": "dcmusic-backend-6d9f7b-x2k9p"})
        loki = execute_tool("query_loki", {"logql": '{namespace="dcmusic"} |= "ERROR"'})
        prom = execute_tool("query_prometheus", {"promql": "container_memory_working_set_bytes"})
        assert "supersecretvalue" not in loki, "Secrets must be redacted before reaching LLM"
        assert "oom-and-memory.md" in rb
        assert "137" in k8s
        assert "0.995" in prom
        answer = json.dumps({
            "root_cause": "Container exceeded 768Mi memory limit and was OOMKilled (exit 137).",
            "evidence": ["last_terminated.reason=OOMKilled exit_code=137", "Memory utilization at 99.5%"],
            "suggested_steps": ["Update backend.resources.limits.memory in helm/dcmusic/values.yaml via Git"],
            "confidence": "High",
            "runbook": "oom-and-memory.md#ContainerOOMKilled",
        })
        return answer, ["get_alert_runbook", "get_k8s_pod_diagnostics", "query_loki", "query_prometheus"]


class TestAIAgent(unittest.TestCase):
    def test_secret_redaction(self) -> None:
        raw = (
            "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abcDEF123456.xyz789012345 "
            "jdbc:mysql://admin:MyDbPass123@rds:3306/db "
            "password=topsecret api_key=AKIAIOSFODNN7EXAMPLE "
            "https://hooks.slack.com/services/T123/B456/SECRETKEY"
        )
        cleaned = redact_secrets(raw)
        for leak in ("MyDbPass123", "topsecret", "AKIAIOSFODNN7EXAMPLE", "SECRETKEY", "abcDEF123456"):
            self.assertNotIn(leak, cleaned)
        self.assertIn("[REDACTED_SLACK_WEBHOOK]", cleaned)
        self.assertIn("[REDACTED_JWT]", cleaned)
        self.assertNotIn("]]", cleaned)

        fake_llm_keys = "grok_00001111222233334444_aaaabbbbccccddddeeeeffff xai-1234567890abcdefghij gsk_1234567890abcdefghij"
        redacted_keys = redact_secrets(fake_llm_keys)
        self.assertNotIn("00001111222233334444", redacted_keys)
        self.assertNotIn("1234567890abcdefghij", redacted_keys)
        self.assertIn("[REDACTED_LLM_KEY]", redacted_keys)

    def test_grok_and_groq_provider_defaults(self) -> None:
        from app.llm import LLMClient
        import os
        from unittest.mock import patch

        with patch.dict(os.environ, {"LLM_PROVIDER": "grok", "LLM_API_KEY": "fake"}, clear=True):
            s = Settings.from_env()
            self.assertEqual(s.llm_provider, "grok")
            self.assertEqual(s.llm_base_url, "https://api.x.ai/v1")
            self.assertEqual(s.llm_model, "grok-3-mini")

        with patch.dict(os.environ, {"LLM_PROVIDER": "groq", "LLM_API_KEY": "fake", "LLM_BASE_URL": "https://custom.example/v1/"}, clear=True):
            s = Settings.from_env()
            self.assertEqual(s.llm_provider, "groq")
            self.assertEqual(s.llm_base_url, "https://custom.example/v1")
            client = LLMClient(s.llm_provider, s.llm_api_key, s.llm_model, base_url=s.llm_base_url)
            self.assertEqual(client.base_url, "https://custom.example/v1")

    def test_truncate_text(self) -> None:
        text = "A" * 5000
        out = truncate_text(text, 1000)
        self.assertLessEqual(len(out), 1060)
        self.assertIn("truncated", out)

    def test_dedup_cooldown_and_clear(self) -> None:
        now = [100.0]
        dedup = AlertDeduplicator(cooldown_seconds=300, clock=lambda: now[0])
        self.assertTrue(dedup.should_investigate("fp-1"))
        self.assertFalse(dedup.should_investigate("fp-1"))
        now[0] += 301.0
        self.assertTrue(dedup.should_investigate("fp-1"))
        dedup.clear("fp-1")
        self.assertTrue(dedup.should_investigate("fp-1"))

    def test_dedicated_alert_runbooks_cover_all_rules(self) -> None:
        store = AlertRunbookStore(RUNBOOKS_DIR)
        rule_files = [
            REPO_ROOT / "monitoring" / "prometheus" / "alerting-rules.yaml",
            REPO_ROOT / "monitoring" / "loki" / "alerting-rules.yaml",
        ]
        alert_names: list[str] = []
        for path in rule_files:
            text = path.read_text(encoding="utf-8")
            alert_names.extend(re.findall(r"^\s*-\s*alert:\s*([A-Za-z0-9_-]+)", text, re.MULTILINE))
        self.assertEqual(len(alert_names), 16)
        for name in alert_names:
            entry = store.get(name)
            self.assertIsNotNone(entry, f"Missing dedicated runtime runbook for {name}")
        self.assertIsNone(store.get("NonExistentAlert"))

    def test_k8s_namespace_allowlist(self) -> None:
        k8s = KubernetesTool(allowed_namespaces=("dcmusic",), enabled=True)
        result = k8s.get_pod_diagnostics(namespace="kube-system")
        self.assertIn("not in ALLOWED_NAMESPACES", result["error"])

    def test_k8s_404_pod_falls_back_to_namespace_list(self) -> None:
        from types import SimpleNamespace

        class _NotFound(Exception):
            status = 404

        fake_pod = SimpleNamespace(
            metadata=SimpleNamespace(name="dcmusic-backend-live-abc12"),
            status=SimpleNamespace(phase="Running", container_statuses=[]),
            spec=SimpleNamespace(
                node_name="node-1",
                containers=[SimpleNamespace(name="backend", resources=None)],
            ),
        )

        class _FakeCore:
            def read_namespaced_pod(self, name, namespace):
                raise _NotFound("Not Found")

            def list_namespaced_pod(self, namespace):
                return SimpleNamespace(items=[fake_pod])

            def list_namespaced_event(self, namespace, field_selector=None):
                return SimpleNamespace(items=[])

            def read_namespaced_pod_log(self, name, namespace, container=None, tail_lines=50, previous=False):
                return "INFO started" if not previous else ""

        k8s = KubernetesTool(allowed_namespaces=("dcmusic",), enabled=True)
        k8s._core = _FakeCore()
        result = k8s.get_pod_diagnostics(namespace="dcmusic", pod="deleted-pod-123")
        self.assertIn("note", result)
        self.assertEqual(result["pods"][0]["name"], "dcmusic-backend-live-abc12")
        self.assertEqual(result["logs"]["current_logs"], "INFO started")

    def test_parse_sample_alert_and_llm_flow(self) -> None:
        payload = json.loads(SAMPLE_OOM.read_text(encoding="utf-8"))
        alerts = parse_alertmanager_payload(payload)
        self.assertEqual(len(alerts), 1)
        alert = alerts[0]
        self.assertEqual(alert.alertname, "ContainerOOMKilled")
        self.assertEqual(alert.target, "dcmusic/dcmusic-backend-6d9f7b-x2k9p (backend)")

        registry = ToolRegistry(_FakePrometheus(), _FakeLoki(), _FakeK8s(), AlertRunbookStore(RUNBOOKS_DIR))
        agent = TroubleshootingAgent(Settings(llm_api_key="dummy"), registry, llm_client=_FakeLLM())
        report = agent.investigate(alert)

        self.assertEqual(report.mode, "llm")
        self.assertEqual(report.confidence, "High")
        self.assertEqual(report.runbook, "oom-and-memory.md#ContainerOOMKilled")
        self.assertIn("OOMKilled", report.root_cause)

        slack_payload = format_slack_payload(report)
        self.assertEqual(slack_payload["channel"], "#dcmusic-alerts")
        self.assertIn("ContainerOOMKilled", slack_payload["attachments"][0]["title"])
        self.assertIn("oom-and-memory.md#ContainerOOMKilled", slack_payload["attachments"][0]["text"])

    def test_fallback_mode_without_api_key(self) -> None:
        payload = json.loads(SAMPLE_OOM.read_text(encoding="utf-8"))
        alert = parse_alertmanager_payload(payload)[0]
        registry = ToolRegistry(_FakePrometheus(), _FakeLoki(), _FakeK8s(), AlertRunbookStore(RUNBOOKS_DIR))
        agent = TroubleshootingAgent(Settings(llm_api_key=""), registry)
        report = agent.investigate(alert)

        self.assertEqual(report.mode, "fallback")
        self.assertEqual(report.runbook, "oom-and-memory.md#ContainerOOMKilled")
        self.assertTrue(any("exit 137" in e for e in report.evidence))
        self.assertFalse(any("supersecretvalue" in e for e in report.evidence))

    def test_large_k8s_output_never_breaks_json_or_fallback(self) -> None:
        class _HugeK8s:
            def get_pod_diagnostics(self, namespace, pod="", container="", tail_lines=50):
                return {
                    "namespace": namespace,
                    "pods": [
                        {
                            "name": "dcmusic-backend-big-1",
                            "phase": "Running",
                            "containers": [
                                {
                                    "name": "backend",
                                    "ready": False,
                                    "restarts": 5,
                                    "last_terminated": {"reason": "OOMKilled", "exit_code": 137},
                                }
                            ],
                        }
                    ],
                    "events": [],
                    "logs": {"current_logs": ("INFO line password=leakme123\n" * 400)},
                }

        registry = ToolRegistry(_FakePrometheus(), _FakeLoki(), _HugeK8s(), AlertRunbookStore(RUNBOOKS_DIR), max_output_chars=4000)
        # execute() must always return VALID JSON even when oversized
        text = registry.execute("get_k8s_pod_diagnostics", {"namespace": "dcmusic"})
        parsed = json.loads(text)
        self.assertNotIn("leakme123", text)
        self.assertIn("pods", parsed if "pods" in parsed else parsed.get("preview", ""))

        # fallback triage must never raise JSONDecodeError on oversized output
        payload = json.loads(SAMPLE_OOM.read_text(encoding="utf-8"))
        alert = parse_alertmanager_payload(payload)[0]
        agent = TroubleshootingAgent(Settings(llm_api_key=""), registry)
        report = agent.investigate(alert)
        self.assertEqual(report.mode, "fallback")
        self.assertTrue(any("exit 137" in e for e in report.evidence))


if __name__ == "__main__":
    unittest.main()
