"""One request to a model through an OpenAI-compatible or Anthropic-compatible gateway.

The bare-model rows use these: a model with a plain persona prompt, what a developer gets by
writing their own. Needs MODEL_API_KEY plus MODEL_OPENAI_BASE_URL (GPT models, Responses
endpoint) or MODEL_ANTHROPIC_BASE_URL (Claude models, Messages endpoint); both base URLs end
in /v1. Returns the reply text and the token counts.
"""
import os

import httpx

from agents.http import post_with_backoff

# One answer takes seconds; a request still open after this is hung.
REQUEST_TIMEOUT_SEC = 120


async def call_gpt(client: httpx.AsyncClient, model: str, system: str, messages: list[dict]) -> tuple[str, dict]:
    res = await post_with_backoff(
        client,
        f"{os.environ['MODEL_OPENAI_BASE_URL'].rstrip('/')}/responses",
        headers={"Authorization": f"Bearer {os.environ['MODEL_API_KEY']}"},
        # The same reasoning effort atypica-persona-1 uses, so the rows differ by instructions only.
        json={"model": model, "instructions": system, "input": messages, "reasoning": {"effort": "low"}},
    )
    res.raise_for_status()
    body = res.json()
    text = "".join(
        c.get("text", "") for o in body.get("output", []) if o.get("type") == "message" for c in o.get("content", [])
    )
    u = body.get("usage") or {}
    return text, {
        "input": u.get("input_tokens", 0),
        "cached": (u.get("input_tokens_details") or {}).get("cached_tokens", 0),
        "output": u.get("output_tokens", 0),
    }


async def call_claude(client: httpx.AsyncClient, model: str, system: str, messages: list[dict], max_tokens: int = 64) -> tuple[str, dict]:
    key = os.environ["MODEL_API_KEY"]
    res = await post_with_backoff(
        client,
        f"{os.environ['MODEL_ANTHROPIC_BASE_URL'].rstrip('/')}/messages",
        headers={"x-api-key": key, "Authorization": f"Bearer {key}", "anthropic-version": "2023-06-01"},
        json={
            "model": model,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            # A second breakpoint on the newest message: the next call reads the whole conversation so far.
            "messages": [
                *messages[:-1],
                {
                    "role": messages[-1]["role"],
                    "content": [{"type": "text", "text": messages[-1]["content"], "cache_control": {"type": "ephemeral"}}],
                },
            ],
        },
    )
    res.raise_for_status()
    body = res.json()
    text = "".join(c.get("text", "") for c in body.get("content", []) if c.get("type") == "text")
    u = body.get("usage") or {}
    cached = u.get("cache_read_input_tokens", 0)
    written = u.get("cache_creation_input_tokens", 0)
    return text, {
        "input": u.get("input_tokens", 0) + cached + written,
        "cached": cached,
        "cache_write": written,
        "output": u.get("output_tokens", 0),
    }


def call_for(model: str):
    return call_claude if model.startswith("claude") else call_gpt
