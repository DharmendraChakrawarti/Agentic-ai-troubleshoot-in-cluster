"""Provider-agnostic tool-calling LLM client using plain httpx REST calls."""

from __future__ import annotations

import json
from typing import Any, Callable

from app.redact import redact_secrets

ToolExecutor = Callable[[str, dict[str, Any]], str]


def _raise_for_status(provider: str, resp: Any) -> None:
    if resp.status_code >= 400:
        detail = redact_secrets((resp.text or "")[:300]).strip()
        raise RuntimeError(f"{provider} HTTP {resp.status_code}: {detail}")


DEFAULT_OPENAI_COMPAT_BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "grok": "https://api.x.ai/v1",
    "groq": "https://api.groq.com/openai/v1",
}


class LLMClient:
    """Runs a bounded tool-calling loop against Gemini, OpenAI-compatible (OpenAI/Grok/Groq), or Anthropic APIs."""

    def __init__(
        self,
        provider: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 30.0,
        base_url: str = "",
    ) -> None:
        self.provider = provider.lower()
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.base_url = (base_url or DEFAULT_OPENAI_COMPAT_BASE_URLS.get(self.provider, "")).rstrip("/")

    def run_investigation(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_definitions: list[dict[str, Any]],
        execute_tool: ToolExecutor,
        max_steps: int = 6,
    ) -> tuple[str, list[str]]:
        """Execute the tool-calling loop and return (final_text, tools_used)."""
        if self.provider == "gemini":
            return self._run_gemini(system_prompt, user_prompt, tool_definitions, execute_tool, max_steps)
        if self.provider in DEFAULT_OPENAI_COMPAT_BASE_URLS:
            return self._run_openai(system_prompt, user_prompt, tool_definitions, execute_tool, max_steps)
        if self.provider == "anthropic":
            return self._run_anthropic(system_prompt, user_prompt, tool_definitions, execute_tool, max_steps)
        raise ValueError(f"Unsupported LLM_PROVIDER: {self.provider}")

    def _run_gemini(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_definitions: list[dict[str, Any]],
        execute_tool: ToolExecutor,
        max_steps: int,
    ) -> tuple[str, list[str]]:
        import httpx

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        contents: list[dict[str, Any]] = [
            {"role": "user", "parts": [{"text": user_prompt}]}
        ]
        tools = [
            {
                "functionDeclarations": [
                    {
                        "name": t["name"],
                        "description": t["description"],
                        "parameters": t["parameters"],
                    }
                    for t in tool_definitions
                ]
            }
        ]
        tools_used: list[str] = []

        with httpx.Client(timeout=self.timeout_seconds) as client:
            for _ in range(max_steps + 1):
                payload = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "tools": tools,
                    "generationConfig": {"temperature": 0.1},
                }
                resp = client.post(url, headers=headers, json=payload)
                _raise_for_status("gemini", resp)
                data = resp.json()

                candidates = data.get("candidates") or []
                if not candidates:
                    raise RuntimeError("Gemini returned no candidates.")
                content = candidates[0].get("content") or {}
                parts = content.get("parts") or []
                contents.append(content)

                func_calls = [p["functionCall"] for p in parts if "functionCall" in p]
                if not func_calls:
                    text = "\n".join(p.get("text", "") for p in parts if "text" in p).strip()
                    return text, tools_used

                response_parts: list[dict[str, Any]] = []
                for call in func_calls:
                    name = call.get("name", "")
                    args = call.get("args") or {}
                    tools_used.append(name)
                    result_text = execute_tool(name, args)
                    response_parts.append({
                        "functionResponse": {
                            "name": name,
                            "response": {"result": result_text},
                        }
                    })
                contents.append({"role": "user", "parts": response_parts})

        raise RuntimeError(f"Gemini exceeded max_steps ({max_steps}) without a final answer.")

    def _run_openai(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_definitions: list[dict[str, Any]],
        execute_tool: ToolExecutor,
        max_steps: int,
    ) -> tuple[str, list[str]]:
        import httpx

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        tools = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["parameters"],
                },
            }
            for t in tool_definitions
        ]
        tools_used: list[str] = []

        with httpx.Client(timeout=self.timeout_seconds) as client:
            for _ in range(max_steps + 1):
                payload = {
                    "model": self.model,
                    "messages": messages,
                    "tools": tools,
                    "temperature": 0.1,
                }
                resp = client.post(url, headers=headers, json=payload)
                _raise_for_status(self.provider, resp)
                data = resp.json()

                msg = data["choices"][0]["message"]
                messages.append(msg)
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    return (msg.get("content") or "").strip(), tools_used

                for call in tool_calls:
                    fn = call.get("function") or {}
                    name = fn.get("name", "")
                    raw_args = fn.get("arguments") or "{}"
                    try:
                        args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    except json.JSONDecodeError:
                        args = {}
                    tools_used.append(name)
                    result_text = execute_tool(name, args)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": call.get("id", ""),
                        "content": result_text,
                    })

        raise RuntimeError(f"{self.provider} exceeded max_steps ({max_steps}) without a final answer.")

    def _run_anthropic(
        self,
        system_prompt: str,
        user_prompt: str,
        tool_definitions: list[dict[str, Any]],
        execute_tool: ToolExecutor,
        max_steps: int,
    ) -> tuple[str, list[str]]:
        import httpx

        url = "https://api.anthropic.com/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }
        messages: list[dict[str, Any]] = [{"role": "user", "content": user_prompt}]
        tools = [
            {
                "name": t["name"],
                "description": t["description"],
                "input_schema": t["parameters"],
            }
            for t in tool_definitions
        ]
        tools_used: list[str] = []

        with httpx.Client(timeout=self.timeout_seconds) as client:
            for _ in range(max_steps + 1):
                payload = {
                    "model": self.model,
                    "system": system_prompt,
                    "messages": messages,
                    "tools": tools,
                    "max_tokens": 1200,
                    "temperature": 0.1,
                }
                resp = client.post(url, headers=headers, json=payload)
                _raise_for_status("anthropic", resp)
                data = resp.json()

                content = data.get("content") or []
                messages.append({"role": "assistant", "content": content})

                tool_uses = [block for block in content if block.get("type") == "tool_use"]
                if not tool_uses:
                    text = "\n".join(
                        block.get("text", "") for block in content if block.get("type") == "text"
                    ).strip()
                    return text, tools_used

                tool_results: list[dict[str, Any]] = []
                for block in tool_uses:
                    name = block.get("name", "")
                    args = block.get("input") or {}
                    tools_used.append(name)
                    result_text = execute_tool(name, args)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.get("id", ""),
                        "content": result_text,
                    })
                messages.append({"role": "user", "content": tool_results})

        raise RuntimeError(f"Anthropic exceeded max_steps ({max_steps}) without a final answer.")
