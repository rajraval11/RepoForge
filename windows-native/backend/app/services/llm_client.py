"""LLM access with structured outputs.

Two providers share one interface:
* `GeminiClient`: Google Gemini with JSON-schema constrained output, validated again with Pydantic.
* `OfflineReferenceClient`: a deterministic, scripted *reference* provider used when no API key is
  configured (development, CI, mechanics benchmarks). It is NOT an LLM and every run records
  `provider=offline_reference` so its results are never mistaken for model capability.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, TypeVar

from pydantic import BaseModel, ValidationError

from ..config import Settings, get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class BudgetExceeded(Exception):
    pass


class LLMError(Exception):
    pass


class QuotaExhausted(LLMError):
    """Free-tier quota is used up; retrying would be pointless (and could incur nothing but failures)."""


@dataclass
class LLMUsage:
    calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.prompt_tokens + self.output_tokens


class LLMClient:
    provider = "base"
    model: str | None = None

    secret: str | None = None  # never logged; used only to scrub error text

    def __init__(self, token_budget: int | None = None, on_usage: Callable[[LLMUsage], None] | None = None,
                 on_call: Callable[[dict], None] | None = None):
        self.usage = LLMUsage()
        self.token_budget = token_budget
        self.on_usage = on_usage
        self.on_call = on_call  # receives one telemetry dict per attempt (task, latency, tokens, ok, error)
        self.call_log: list[dict] = []

    def _telemetry(self, **rec) -> None:
        rec["provider"] = self.provider
        rec.setdefault("agent", TASKS.get(rec.get("task"), ("unknown", 0))[0])
        rec["model"] = self.model
        if rec.get("error"):
            rec["error"] = self.scrub(rec["error"])
        self.call_log.append(rec)
        if self.on_call:
            self.on_call(rec)

    def scrub(self, text: str) -> str:
        if self.secret:
            text = text.replace(self.secret, "[redacted]")
        return text[:400]

    def _check_budget(self, est_prompt_tokens: int) -> None:
        if self.token_budget is not None and self.usage.total + est_prompt_tokens > self.token_budget:
            raise BudgetExceeded(f"token budget {self.token_budget} would be exceeded "
                                 f"(used {self.usage.total}, next prompt ~{est_prompt_tokens})")

    def _record(self, p: int, o: int) -> None:
        self.usage.calls += 1
        self.usage.prompt_tokens += p
        self.usage.output_tokens += o
        if self.on_usage:
            self.on_usage(self.usage)

    def structured(self, task: str, schema: type[T], system: str, prompt: str,
                   context: dict[str, Any] | None = None, images: list[bytes] | None = None) -> T:
        raise NotImplementedError


# task -> (owning agent, max output tokens). Caps bound runaway generations (observed outputs are ~1/3 of the cap).
TASKS = {
    "understand": ("understanding", 4500), "generate_tests": ("verification", 6000), "fix_tests": ("verification", 4500),
    "explain_verdicts": ("verification", 1800), "plan": ("implementation", 1500), "generate_code": ("implementation", 3500),
    "repair_code": ("implementation", 3500), "design_experiments": ("experimentation", 5000),
    "repair_experiment": ("experimentation", 3500), "review_test": ("verification", 4500),
}


class GeminiClient(LLMClient):
    provider = "gemini"

    def __init__(self, settings: Settings, **kw):
        super().__init__(**kw)
        from google import genai

        self.model = settings.gemini_model
        self.secret = settings.gemini_api_key
        self.use_cache = settings.llm_cache
        self._genai = genai
        self._client = genai.Client(api_key=settings.gemini_api_key,
                                    http_options=genai.types.HttpOptions(
                                        # a stalled request cannot hold a run forever
                                        timeout=getattr(settings, "gemini_request_timeout_ms", 180_000),
                                        retry_options=genai.types.HttpRetryOptions(attempts=1)))

    def _config(self, types, schema, system, task):
        kw = dict(system_instruction=system, response_mime_type="application/json", response_schema=schema, temperature=0.2,
                  max_output_tokens=TASKS.get(task, ("?", 4000))[1])
        return types.GenerateContentConfig(**kw)

    def structured(self, task, schema, system, prompt, context=None, images=None):
        """Gemini structured output with caching. There is NO fallback to another provider: failures raise LLMError."""
        from . import llm_cache, public_access

        agent = TASKS.get(task, ("unknown", 0))[0]
        public = public_access.enabled()
        run_id = getattr(self, "public_run_id", None)
        namespace = f"{self.provider}:{run_id}" if public else self.provider
        key = llm_cache.make_key(namespace, self.model, task, schema.__name__, system, prompt, images)
        if self.use_cache and (hit := llm_cache.get(key)):
            try:
                out = schema.model_validate_json(hit["output"])
                self._telemetry(task=task, agent=agent, attempt=0, latency_s=0.0, prompt_tokens=0, output_tokens=0, ok=True,
                                error=None, cache_hit=True, saved_prompt_tokens=hit["prompt_tokens"], saved_output_tokens=hit["output_tokens"])
                return out
            except (ValidationError, KeyError, TypeError):
                pass  # stale entry (schema changed): fall through to a real call
        output_cap = TASKS.get(task, ("unknown", 4000))[1]
        from google.genai import types
        parts: list[Any] = [prompt]
        for img in images or []:
            parts.append(types.Part.from_bytes(data=img, mime_type="image/png"))
        last_err: Exception | None = None
        attempt = 0
        while attempt < 3:
            # Schema validation retries can have both a longer prompt and a
            # smaller remaining budget than the first generation.
            if getattr(self, "strict_text_budget", False):
                if any(not isinstance(part, str) for part in parts):
                    raise BudgetExceeded("The staged text-only budget does not cover media inputs")
                # Conservative local reservation for the text-only benchmark:
                # UTF-8 bytes including schema, framing allowance and full output.
                request = system + "".join(parts) + json.dumps(schema.model_json_schema())
                self._check_budget(len(request.encode("utf-8")) + 256 + output_cap)
            else:
                self._check_budget(len(system + parts[0]) // 3 + output_cap)
            t0 = time.time()
            p_tok = o_tok = 0
            cfg = self._config(types, schema, system, task)
            if public:
                request_text = system + parts[0] + json.dumps(schema.model_json_schema())
                estimate = len(request_text.encode("utf-8")) + 1024 + 4096 * len(images or []) + output_cap
                self._check_budget(estimate)
                reservation = public_access.reserve(run_id, estimate)
            try:
                resp = self._client.models.generate_content(model=self.model, contents=parts, config=cfg)
                um = getattr(resp, "usage_metadata", None)
                p_tok = getattr(um, "prompt_token_count", 0) or 0
                o_tok = (getattr(um, "candidates_token_count", 0) or 0) + (getattr(um, "thoughts_token_count", 0) or 0)
                if public and p_tok and o_tok:
                    public_access.settle(reservation, max(p_tok + o_tok, getattr(um, "total_token_count", 0) or 0))
                self._record(p_tok, o_tok)
                if getattr(resp, "parsed", None) is not None and isinstance(resp.parsed, schema):
                    out = resp.parsed
                else:
                    out = schema.model_validate_json(resp.text)
                self._telemetry(task=task, agent=agent, attempt=attempt + 1, latency_s=round(time.time() - t0, 3), prompt_tokens=p_tok,
                                output_tokens=o_tok, ok=True, error=None, cache_hit=False)
                if self.use_cache:
                    try:
                        llm_cache.put(key, out.model_dump_json(), p_tok, o_tok, task)
                    except OSError:
                        log.warning("Could not save LLM response cache. Keeping the validated answer.")
                return out
            except (ValidationError, json.JSONDecodeError) as e:
                attempt += 1
                last_err = e
                detail = str(e)[:500]
                if task == "generate_tests":
                    detail = ("Return complete tests/test_*.py files and a nonempty specs array. "
                              "Every spec must name an actual test function in the matching file. "
                              "Include all required fields and use the supplied claim IDs.")
                self._telemetry(task=task, agent=agent, attempt=attempt, latency_s=round(time.time() - t0, 3), prompt_tokens=p_tok,
                                output_tokens=o_tok, ok=False, error=f"schema validation: {type(e).__name__}: {detail[:200]}", cache_hit=False)
                parts[0] = prompt + f"\n\nYour previous output failed schema validation: {detail} Return valid JSON only."
            except BudgetExceeded:
                raise
            except Exception as e:  # network / quota / safety; recorded with the key scrubbed, never swallowed silently
                last_err = e
                msg = str(e)
                code = getattr(e, "code", None) or getattr(e, "status_code", None)
                attempt += 1
                self._telemetry(task=task, agent=agent, attempt=attempt, latency_s=round(time.time() - t0, 3), prompt_tokens=0,
                                output_tokens=0, ok=False, error=f"{type(e).__name__}: {msg}", cache_hit=False)
                if code in (400, 401, 403, 404):  # permanent: retrying cannot help (bad model name, bad key, no access)
                    raise LLMError(f"Gemini call for task {task!r} failed permanently (HTTP {code}): {self.scrub(msg)[:220]}") from None
                rate_limited = code == 429 or "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower()
                if rate_limited:
                    if public:
                        public_access.pause()
                    raise QuotaExhausted(f"Gemini quota or rate limit reached for {task!r}. Stopping requests.") from None
                if code == 503 and attempt == 3:
                    raise LLMError(f"Gemini is temporarily unavailable (503) during {task} after 3 attempts. "
                                   "Try again later.") from None
                if attempt < 3:
                    time.sleep(3.0 * attempt)
        if task == "generate_tests" and isinstance(last_err, (ValidationError, json.JSONDecodeError)):
            raise LLMError("Gemini did not return a usable independent test suite after 3 attempts. "
                           "Resume to retry test generation.") from None
        raise LLMError(f"Gemini call for task {task!r} failed after 3 attempts: {type(last_err).__name__}: "
                       f"{self.scrub(str(last_err))[:200]}")


class OfflineReferenceClient(LLMClient):
    provider = "offline_reference"
    model = "scripted-reference-kb"

    def __init__(self, settings: Settings, **kw):
        super().__init__(**kw)
        self.fault_injection = settings.offline_fault_injection

    def structured(self, task, schema, system, prompt, context=None, images=None):
        from ..agents.reference_kb import dispatch

        ctx = dict(context or {})
        ctx["fault_injection"] = self.fault_injection
        out = dispatch(task, ctx)
        self._record(0, 0)  # no tokens are consumed; counted calls only
        self._telemetry(task=task, attempt=1, latency_s=0.0, prompt_tokens=0, output_tokens=0, ok=True, error=None)
        return schema.model_validate(out)


def make_llm(settings: Settings | None = None, **kw) -> LLMClient:
    s = settings or get_settings()
    if s.resolved_provider == "gemini":
        if not s.gemini_api_key:
            raise LLMError("LLM_PROVIDER=gemini but GEMINI_API_KEY is not set")
        return GeminiClient(s, **kw)
    return OfflineReferenceClient(s, **kw)
