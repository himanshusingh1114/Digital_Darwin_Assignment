"""Thin OpenAI-compatible chat client with a hard per-case budget of LLM calls.
Settings: LLM_BASE_URL, LLM_API_KEY, LLM_MODEL (any OpenAI-compatible service, or local Ollama)."""
import asyncio, json, os, random, sys, time
from openai import AsyncOpenAI

MAX_LLM_CALLS = 10


class BudgetExceeded(Exception):
    pass


_COOL = {}  # model -> monotonic time until which it is rate limited (shared by all cases of a run)


def _retry_after(e):
    try:
        return float(e.response.headers.get("retry-after"))
    except Exception:
        return None


class CaseLLM:
    """One instance per case: counts successful LLM calls (rate-limit retries are not generations and are not counted).

    Optional LLM_FALLBACK_MODELS (comma separated): when the main model is rate limited (HTTP 429) the call goes to the
    next model that is not cooling down. Without it, only LLM_MODEL is used."""

    def __init__(self, client, model, max_calls=MAX_LLM_CALLS):
        self.client, self.model, self.max_calls, self.used = client, model, max_calls, 0
        extra = [m.strip() for m in os.environ.get("LLM_FALLBACK_MODELS", "").split(",") if m.strip()]
        self.models = [model] + [m for m in extra if m != model]
        self.models_used = []

    @property
    def remaining(self):
        return self.max_calls - self.used

    def _pick(self):
        now = time.monotonic()
        free = [m for m in self.models if _COOL.get(m, 0) <= now]
        if free:
            return free[0], 0.0
        m = min(self.models, key=lambda x: _COOL.get(x, 0))
        return m, _COOL[m] - now

    async def chat(self, messages, tools=None, tool_choice=None, json_mode=False):
        if self.used >= self.max_calls:
            raise BudgetExceeded(f"LLM call budget of {self.max_calls} used up")
        last, failures, temp = None, 0, 0

        for attempt in range(14):
            model, wait = self._pick()
            if wait > 0:
                await asyncio.sleep(min(wait, 60))
            kw = dict(model=model, messages=messages, temperature=temp, max_tokens=int(os.environ.get("LLM_MAX_TOKENS", 900)))
            if tools:
                kw["tools"] = tools
                kw["tool_choice"] = tool_choice or "auto"
            if json_mode and not tools:
                kw["response_format"] = {"type": "json_object"}
            if "gpt-oss" in model:
                kw["extra_body"] = {"reasoning_effort": "low"}
            try:
                resp = await self.client.chat.completions.create(**kw)
                self.used += 1
                self.models_used.append(model)
                return resp.choices[0].message
            except Exception as e:  # rate limit / transient network / malformed generation -> retry
                last = e
                status = getattr(e, "status_code", None)
                if status == 429:
                    if "too large" in str(e).lower():   # this request can never fit this model's per-minute limit
                        _COOL[model] = time.monotonic() + 3600
                    else:
                        _COOL[model] = time.monotonic() + (_retry_after(e) or 10.0) + 0.5
                    print(f"[llm] 429 on {model}; cooling {(_COOL[model] - time.monotonic()):.0f}s", file=sys.stderr, flush=True)
                    continue
                # other 4xx are not retried, except Groq's "tool_use_failed"/"json_validate_failed"
                # (a malformed generation that usually succeeds on a second try)
                if status == 400 and "validation failed" in str(e):
                    temp = 0.5   # same input at temperature 0 repeats the same invalid tool call; add randomness
                if status and 400 <= status < 500 and not (
                        status == 400 and any(k in str(e) for k in ("tool_use_failed", "json_validate_failed", "validation failed")) and attempt < 3):
                    break
                failures += 1
                if failures >= 3:  # network / server errors: 3 tries, then give up (the case abstains)
                    break
                await asyncio.sleep(1.5 * 2 ** failures + random.random())
        raise RuntimeError(f"LLM request failed: {last}")


def make_client():
    base = os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    key = os.environ.get("LLM_API_KEY", "ollama")
    return AsyncOpenAI(base_url=base, api_key=key, timeout=90, max_retries=0), os.environ.get("LLM_MODEL", "openai/gpt-oss-120b")


def extract_json(text):
    """First JSON object found in a model reply (tolerates code fences / chatter)."""
    if not text:
        raise ValueError("empty reply")
    dec = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch == "{":
            try:
                return dec.raw_decode(text[i:])[0]
            except ValueError:
                continue
    raise ValueError(f"no JSON object in reply: {text[:120]!r}")
