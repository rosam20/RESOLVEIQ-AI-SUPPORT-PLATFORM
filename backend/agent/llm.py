"""Provider-neutral LLM adapter with tool calling.

Supports:
  - ``mock``      : offline deterministic rule-based tool-calling agent (zero API keys)
  - ``openai``    : OpenAI OR any OpenAI-compatible API via OPENAI_BASE_URL / LLM_BASE_URL
                    (Groq, Ollama, Together, DeepSeek, Gemini OpenAI compat, etc.)
  - ``anthropic`` : Anthropic Claude models
"""
import json
from dataclasses import dataclass, field

from django.conf import settings


class LLMError(Exception):
    """Normalized LLM provider error. The agent runner converts it into a safe hand-off."""


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list = field(default_factory=list)


class BaseLLM:
    provider = "base"

    def chat(self, *, system, messages, tools):  # pragma: no cover
        raise NotImplementedError


class AnthropicLLM(BaseLLM):
    provider = "anthropic"

    def __init__(self, api_key=None, model=None, client=None):
        self.model = model or settings.ANTHROPIC_MODEL
        if client is None:
            api_key = api_key or settings.ANTHROPIC_API_KEY
            if not api_key:
                raise LLMError("ANTHROPIC_API_KEY is not set.")
            try:
                import anthropic
            except ImportError as exc:
                raise LLMError("Install anthropic: pip install -r requirements-llm.txt") from exc
            client = anthropic.Anthropic(api_key=api_key, timeout=30.0, max_retries=2)
        self.client = client

    @staticmethod
    def convert_messages(messages):
        out = []
        for m in messages:
            role = m["role"]
            if role == "user":
                if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], str):
                    out[-1]["content"] += "\n\n" + m["content"]
                else:
                    out.append({"role": "user", "content": m["content"]})
            elif role == "assistant":
                blocks = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": m["content"]})
                for tc in m.get("tool_calls", []):
                    blocks.append({"type": "tool_use", "id": tc["id"], "name": tc["name"], "input": tc["args"]})
                out.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "(no reply)"}]})
            elif role == "tool":
                block = {"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}
                last = out[-1] if out else None
                if (
                    last
                    and last["role"] == "user"
                    and isinstance(last["content"], list)
                    and last["content"]
                    and last["content"][0].get("type") == "tool_result"
                ):
                    last["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
        return out

    def chat(self, *, system, messages, tools):
        try:
            response = self.client.messages.create(
                model=self.model,
                max_tokens=1024,
                system=system,
                messages=self.convert_messages(messages),
                tools=[
                    {"name": t["name"], "description": t["description"], "input_schema": t["parameters"]}
                    for t in tools
                ],
            )
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"Anthropic request failed: {exc}") from exc
        text, calls = [], []
        for block in response.content:
            if block.type == "text":
                text.append(block.text)
            elif block.type == "tool_use":
                calls.append(ToolCall(id=block.id, name=block.name, args=dict(block.input or {})))
        return LLMResponse(text="".join(text).strip(), tool_calls=calls)


class OpenAILLM(BaseLLM):
    provider = "openai"

    def __init__(self, api_key=None, model=None, base_url=None, client=None):
        self.model = model or settings.OPENAI_MODEL
        self.base_url = base_url if base_url is not None else settings.OPENAI_BASE_URL
        if client is None:
            api_key = api_key or settings.OPENAI_API_KEY
            if not api_key:
                raise LLMError("OPENAI_API_KEY (or LLM_API_KEY) is not set.")
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise LLMError("Install openai: pip install -r requirements-llm.txt") from exc
            kwargs = {"api_key": api_key, "timeout": 30.0, "max_retries": 2}
            if self.base_url:
                kwargs["base_url"] = self.base_url
            client = OpenAI(**kwargs)
        self.client = client

    @staticmethod
    def convert_messages(system, messages):
        out = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "assistant":
                msg = {"role": "assistant", "content": m.get("content") or None}
                if m.get("tool_calls"):
                    msg["tool_calls"] = [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {"name": tc["name"], "arguments": json.dumps(tc["args"])},
                        }
                        for tc in m["tool_calls"]
                    ]
                out.append(msg)
            elif m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
            else:
                out.append({"role": "user", "content": m["content"]})
        return out

    def chat(self, *, system, messages, tools):
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                max_tokens=1024,
                messages=self.convert_messages(system, messages),
                tools=[
                    {
                        "type": "function",
                        "function": {
                            "name": t["name"],
                            "description": t["description"],
                            "parameters": t["parameters"],
                        },
                    }
                    for t in tools
                ],
            )
        except Exception as exc:  # noqa: BLE001
            raise LLMError(f"OpenAI-compatible request failed: {exc}") from exc
        message = response.choices[0].message
        calls = []
        for tc in message.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            calls.append(ToolCall(id=tc.id, name=tc.function.name, args=args))
        return LLMResponse(text=(message.content or "").strip(), tool_calls=calls)


_clients = {}


def get_llm():
    provider = settings.LLM_PROVIDER
    if provider == "mock":
        from .mock_llm import MockLLM

        return MockLLM()
    cache_key = (
        provider,
        settings.OPENAI_BASE_URL,
        settings.OPENAI_MODEL,
        settings.ANTHROPIC_MODEL,
        bool(settings.OPENAI_API_KEY),
        bool(settings.ANTHROPIC_API_KEY),
    )
    if cache_key not in _clients:
        if provider == "anthropic":
            _clients[cache_key] = AnthropicLLM()
        elif provider == "openai":
            _clients[cache_key] = OpenAILLM()
        else:
            raise LLMError(f"Unknown LLM_PROVIDER '{provider}'. Use mock, openai, or anthropic.")
    return _clients[cache_key]
