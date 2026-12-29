"""Read-only Prometheus HTTP API client."""

from __future__ import annotations

from typing import Any


class PrometheusTool:
    def __init__(self, base_url: str, timeout_seconds: float = 15.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds

    def query(self, promql: str) -> dict[str, Any]:
        """Run an instant PromQL query against Prometheus /api/v1/query."""
        if not promql or not promql.strip():
            return {"error": "PromQL query must not be empty."}

        import httpx

        url = f"{self._base_url}/api/v1/query"
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(url, params={"query": promql.strip()})
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return {"error": f"Prometheus query failed: {exc}"}

        if data.get("status") != "success":
            return {"error": f"Prometheus returned status={data.get('status')}: {data.get('error', '')}"}

        results = data.get("data", {}).get("result", [])
        compact = [
            {
                "metric": item.get("metric", {}),
                "value": item.get("value", [None, None])[1] if isinstance(item.get("value"), list) else None,
            }
            for item in results[:20]
        ]
        return {
            "query": promql.strip(),
            "result_count": len(results),
            "results": compact,
        }
