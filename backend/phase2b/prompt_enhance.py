"""Prompt enhancement buffer (test): rewrites a short free-text idea into a
FLUX-ready descriptive prompt via OpenRouter. Returns text only — generation is
untouched; the client sends the confirmed text as an ordinary prompt.

Never logs prompts. The model ids and system prompt are server-owned.
"""

from __future__ import annotations

import os
import time

ENHANCER_VERSION = "prompt-enhance-1"
PRIMARY_MODEL = "google/gemini-2.5-flash-lite"
FALLBACK_MODEL = "deepseek/deepseek-chat"  # low-cost fallback
INPUT_MAX_CHARS = 2000
OUTPUT_MAX_CHARS = 2000
MAX_TOKENS = 200
TIMEOUT_S = 12.0
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

SYSTEM_PROMPT = (
    "Expand the user's idea into a vivid, natural-language image generation prompt "
    "(50–90 words) optimized for FLUX. Describe subject details, composition, lighting, "
    "color palette, and medium/camera style. Avoid buzzwords like '8k' or 'photorealistic'. "
    "Keep every subject the user named and do not add new main subjects, people, brands or "
    "written text. Output ONLY the enhanced prompt text with no quotes or introductory remarks."
)

# Per-user simple in-memory rate limit (per container): N calls per window.
RATE_LIMIT = 20
RATE_WINDOW_S = 60.0
_calls: dict[str, list[float]] = {}


class EnhanceError(Exception):
    def __init__(self, code: str, status: int = 502):
        super().__init__(code)
        self.code = code
        self.status = status


def validate_input(prompt: object) -> str:
    if not isinstance(prompt, str):
        raise EnhanceError("invalid_request: prompt must be text", 400)
    text = prompt.strip()
    if not text:
        raise EnhanceError("invalid_request: prompt is required", 400)
    if len(text) > INPUT_MAX_CHARS:
        raise EnhanceError(f"invalid_request: prompt exceeds {INPUT_MAX_CHARS} characters", 400)
    return text


def clean_output(raw: object) -> str:
    """Strip quotes/labels the model may add; cap to the prompt limit."""
    if not isinstance(raw, str):
        raise EnhanceError("enhance_empty")
    text = " ".join(raw.strip().split())
    for prefix in ("Enhanced prompt:", "Prompt:"):
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    if len(text) >= 2 and text[0] in "\"'“" and text[-1] in "\"'”":
        text = text[1:-1].strip()
    if not text:
        raise EnhanceError("enhance_empty")
    return text[:OUTPUT_MAX_CHARS]


def check_rate(user_id: str, now: float | None = None) -> None:
    now = time.time() if now is None else now
    recent = [t for t in _calls.get(user_id, []) if now - t < RATE_WINDOW_S]
    if len(recent) >= RATE_LIMIT:
        _calls[user_id] = recent
        raise EnhanceError("rate_limited", 429)
    recent.append(now)
    _calls[user_id] = recent


def build_payload(model: str, prompt: str) -> dict:
    return {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "temperature": 0.7,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    }


def enhance(prompt: str, user_id: str) -> dict:
    import httpx

    text = validate_input(prompt)
    check_rate(user_id)
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        raise EnhanceError("enhance_not_configured", 503)

    last = "enhance_failed"
    for model in (PRIMARY_MODEL, FALLBACK_MODEL):
        try:
            r = httpx.post(
                OPENROUTER_URL,
                headers={"Authorization": f"Bearer {key}", "X-Title": "BrandVerita Generation Test"},
                json=build_payload(model, text),
                timeout=TIMEOUT_S,
            )
            if r.status_code != 200:
                last = f"enhance_provider_{r.status_code}"
                print(f"[prompt_enhance] model={model} status={r.status_code}")
                continue
            content = r.json()["choices"][0]["message"]["content"]
            return {
                "enhanced_prompt": clean_output(content),
                "model": model,
                "enhancer_version": ENHANCER_VERSION,
            }
        except EnhanceError as e:
            last = e.code
        except Exception as e:  # network / parse — never log prompt text
            last = "enhance_failed"
            print(f"[prompt_enhance] model={model} error={type(e).__name__}")
    raise EnhanceError(last, 502)
