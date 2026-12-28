"""One small client for every AI provider, over plain HTTPS, with no extra packages.

- Keys come only from environment variables or a .env file. They are never printed, logged or put in a URL.
- Every call has a hard limit on what the AI may write.
- Every provider reports real token use, so the cost shown afterwards is measured, not guessed.
"""

from __future__ import annotations

import json
import math
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

MAX_OUTPUT = 1200  # includes the model's hidden thinking
PRICES_CHECKED = "2026-12-27"
# US dollars per million tokens (input, output), standard paid tier. Unknown models still work, without a cost.
PRICES = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gpt-6-luna": (0.10, 0.50),
    "gpt-6.1-terra": (1.00, 5.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00),
}


@dataclass(frozen=True)
class Provider:
    key: str | None
    model: str | None
    url: str


PROVIDERS = {
    "gemini": Provider("GEMINI_API_KEY", "gemini-3.1-flash-lite", "https://generativelanguage.googleapis.com/v1beta"),
    "openai": Provider("OPENAI_API_KEY", "gpt-6-luna", "https://api.openai.com/v1"),
    "claude": Provider("ANTHROPIC_API_KEY", "claude-haiku-5-5", "https://api.anthropic.com/v1"),
    "local": Provider(None, None, "http://localhost:11434/v1"),  # Ollama and other OpenAI-compatible servers
}


class AIError(ValueError):
    pass


@dataclass
class Reply:
    data: dict
    input_tokens: int
    output_tokens: int


def load_env(path: Path = Path(".env")) -> None:
    """Read API keys from .env. Only the names above are read, and real environment variables win."""
    if not path.is_file():
        return
    wanted = {p.key for p in PROVIDERS.values() if p.key}
    for line in path.read_text(encoding="utf-8").splitlines():
        name, eq, value = line.strip().removeprefix("export ").partition("=")
        if eq and name.strip() in wanted:
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    if model not in PRICES:
        return None
    i, o = PRICES[model]
    return (input_tokens * i + output_tokens * o) / 1e6


def estimate_tokens(text: str) -> int:
    """A careful guess on the high side, made before anything is sent."""
    return math.ceil(len(text) / 3) + 50


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a redirect could carry the key to another server
        return None


class AIClient:
    def __init__(self, provider: str, model: str | None = None, base_url: str | None = None, pause: float = 15):
        if provider not in PROVIDERS:
            raise AIError(f"Unknown provider '{provider}'. Choose from: {', '.join(PROVIDERS)}")
        p = PROVIDERS[provider]
        self.provider = provider
        self.model = model or p.model
        if not self.model:
            raise AIError("Name the local model with --model, for example --model qwen3")
        if base_url and provider != "local":
            raise AIError("--url only works with --provider local, so your key cannot go to another server.")
        self.url = (base_url or p.url).rstrip("/")
        self._key = os.environ.get(p.key, "").strip() if p.key else ""
        if p.key and not self._key:
            raise AIError(f"No key found. Put {p.key}=your-key in a file named .env in this folder.")
        self.pause = pause

    def __repr__(self) -> str:
        return f"AIClient({self.provider}, {self.model})"  # never the key

    def ask(self, system: str, prompt: str, schema: dict) -> Reply:
        """One question. The answer is always a JSON object with the schema's fields."""
        path, headers, body = getattr(self, f"_{self.provider}")(system, prompt, schema)
        out = self._post(path, headers, body)
        text, used_in, used_out = getattr(self, f"_read_{self.provider}")(out)
        try:
            data = json.loads(text.strip().removeprefix("```json").removesuffix("```"))
            if not isinstance(data, dict) or any(k not in data for k in schema["required"]):
                raise ValueError
        except ValueError:
            error = AIError(f"{self.model} did not give a usable answer.")
            error.tokens = (used_in, used_out)  # it was still paid for, so it must be counted
            raise error from None
        return Reply(data, used_in, used_out)

    # ---------- providers ----------
    def _gemini(self, system, prompt, schema):
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": _with_schema(prompt, schema)}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": MAX_OUTPUT},
        }
        return f"/models/{self.model}:generateContent", {"x-goog-api-key": self._key}, body

    def _read_gemini(self, out):
        parts = ((out.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        u = out.get("usageMetadata", {})
        return ("".join(p.get("text", "") for p in parts if not p.get("thought")), u.get("promptTokenCount", 0),
                u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0))

    def _openai(self, system, prompt, schema):
        body = {
            "model": self.model, "instructions": system, "max_output_tokens": MAX_OUTPUT, "store": False,
            "reasoning": {"effort": "low"},
            "input": prompt,
            "text": {"format": {"type": "json_schema", "name": "answer", "schema": schema, "strict": True}},
        }
        return "/responses", {"Authorization": f"Bearer {self._key}"}, body

    def _read_openai(self, out):
        text = "".join(c.get("text", "") for item in out.get("output", []) if item.get("type") == "message"
                       for c in item.get("content", []) if c.get("type") == "output_text")
        u = out.get("usage", {})
        return text, u.get("input_tokens", 0), u.get("output_tokens", 0)

    def _claude(self, system, prompt, schema):
        body = {
            "model": self.model, "max_tokens": MAX_OUTPUT, "system": system,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        }
        return "/messages", {"x-api-key": self._key, "anthropic-version": "2026-10-21"}, body

    def _read_claude(self, out):
        u = out.get("usage", {})
        return ("".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text"),
                u.get("input_tokens", 0), u.get("output_tokens", 0))

    def _local(self, system, prompt, schema):
        body = {
            "model": self.model, "max_tokens": MAX_OUTPUT, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": _with_schema(prompt, schema)}],
        }
        return "/chat/completions", {}, body

    def _read_local(self, out):
        u = out.get("usage") or {}
        text = ((out.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return text, u.get("prompt_tokens", 0), u.get("completion_tokens", 0)

    # ---------- network ----------
    def _post(self, path: str, headers: dict, body: dict) -> dict:
        opener = urllib.request.build_opener(_NoRedirect)
        data = json.dumps(body).encode()
        for attempt in range(3):
            req = urllib.request.Request(self.url + path, data, {"Content-Type": "application/json", **headers})
            try:
                with opener.open(req, timeout=120) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 529) and attempt < 2:  # busy or rate limited: wait, try again
                    time.sleep(self.pause * (attempt + 1))
                    continue
                raise AIError(self._explain(e)) from None
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                raise AIError(f"Cannot reach {self.provider}: {getattr(e, 'reason', e)}") from None
        raise AssertionError("unreachable")

    def _explain(self, e: urllib.error.HTTPError) -> str:
        try:
            detail = json.loads(e.read()).get("error", {})
            detail = detail.get("message", "") if isinstance(detail, dict) else str(detail)
        except (ValueError, AttributeError):
            detail = ""
        if self._key:
            detail = detail.replace(self._key, "[key]")
        hint = {401: "The key was not accepted. ", 403: "The key has no access. ", 404: "Model not found. ",
                429: "Limit reached. "}.get(e.code, "")
        return f"{self.provider} error {e.code}: {hint}{detail[:300]}".strip()


def _with_schema(prompt: str, schema: dict) -> str:
    return f"{prompt}\n\nReply with only one JSON object that matches this schema:\n{json.dumps(schema)}"
