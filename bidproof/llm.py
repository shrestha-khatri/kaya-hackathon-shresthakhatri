"""Provider-agnostic LLM client that always returns JSON.

Supported providers (set BIDPROOF_PROVIDER):
  gemini     - Google Gemini API (GEMINI_API_KEY)
  anthropic  - Anthropic Messages API (ANTHROPIC_API_KEY)
  openai     - OpenAI or any OpenAI-compatible server (OPENAI_API_KEY, OPENAI_BASE_URL)
  ollama     - local open-weight models via Ollama (no key, fully offline)

Every call is logged (agent, model, tokens, latency, estimated cost) and cached on
disk, so re-running the same package costs nothing and returns identical results.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

try:  # use the OS certificate store (fixes SSL errors behind corporate proxies / AV)
    import truststore

    truststore.inject_into_ssl()
except Exception:  # pragma: no cover
    pass

import requests

DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash-lite",
    "anthropic": "claude-sonnet-5-5",
    "openai": "gpt-5-mini",
    "ollama": "qwen3:14b",
}

# USD per 1M tokens (input, output). Rough list prices used only for the per-run
# cost estimate shown in every result. Override with BIDPROOF_PRICE_IN / _OUT.
PRICES = {
    "gemini-3.5-flash": (1.50, 9.00),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "claude-sonnet-5-5": (3.00, 15.00),
    "claude-haiku-5-5": (1.00, 5.00),
    "gpt-5-mini": (0.25, 2.00),
}

CACHE_DIR = Path(os.getenv("BIDPROOF_CACHE_DIR", ROOT / ".cache" / "llm"))
# Read-only answers recorded for the bundled sample package, so the demo replays
# instantly (and identically) without spending API quota. Any other input calls the model.
SAMPLE_CACHE_DIR = ROOT / "samples" / "project_alpha_cache"
USE_CACHE = os.getenv("BIDPROOF_CACHE", "1") != "0"

_log_lock = threading.Lock()
RUN_LOG: list[dict[str, Any]] = []

# Client-side throttling so free-tier rate limits are respected instead of hit.
_SLOTS = threading.BoundedSemaphore(int(os.getenv("BIDPROOF_MAX_CONCURRENCY", "3")))
_MIN_INTERVAL = float(os.getenv("BIDPROOF_MIN_INTERVAL", "2"))
_pace_lock = threading.Lock()
_last_call = [0.0]


def _pace() -> None:
    with _pace_lock:
        wait = _last_call[0] + _MIN_INTERVAL - time.time()
        if wait > 0:
            time.sleep(wait)
        _last_call[0] = time.time()


def reset_log() -> None:
    with _log_lock:
        RUN_LOG.clear()


def log_summary() -> dict[str, Any]:
    with _log_lock:
        calls = list(RUN_LOG)
    tin = sum(c["input_tokens"] for c in calls)
    tout = sum(c["output_tokens"] for c in calls)
    return {
        "llm_calls": len(calls),
        "cache_hits": sum(1 for c in calls if c["cached"]),
        "input_tokens": tin,
        "output_tokens": tout,
        "est_cost_usd": round(sum(c["est_cost_usd"] for c in calls), 4),
        "llm_seconds": round(sum(c["seconds"] for c in calls), 1),
        "models": sorted({c["model"] for c in calls}),
        "calls": calls,
    }


class LLMError(RuntimeError):
    pass


def _extract_json(text: str) -> Any:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
    end = max(text.rfind("}"), text.rfind("]"))
    if start >= 0 and end > start:
        return json.loads(text[start : end + 1])
    raise LLMError(f"Model did not return JSON: {text[:200]}")


class LLM:
    def __init__(self, provider: str | None = None, model: str | None = None):
        self.provider = (provider or os.getenv("BIDPROOF_PROVIDER", "gemini")).lower()
        if self.provider not in DEFAULT_MODELS:
            raise LLMError(f"Unknown provider {self.provider}")
        self.model = model or os.getenv("BIDPROOF_MODEL") or DEFAULT_MODELS[self.provider]
        self.fallback_model = os.getenv("BIDPROOF_FALLBACK_MODEL") or (
            ("gemini-3.1-flash-lite" if self.model == "gemini-3.5-flash-lite" else "gemini-3.5-flash-lite")
            if self.provider == "gemini" else None
        )
        self.timeout = float(os.getenv("BIDPROOF_TIMEOUT", "90"))

    # ------------------------------------------------------------------ public
    def json(self, system: str, prompt: str, agent: str) -> Any:
        key = hashlib.sha256(
            json.dumps([self.provider, self.model, system, prompt]).encode()
        ).hexdigest()[:32]
        cache_file = CACHE_DIR / f"{key}.json"
        hit = next((f for f in (cache_file, SAMPLE_CACHE_DIR / f"{key}.json") if f.exists()), None)
        if USE_CACHE and hit:
            data = json.loads(hit.read_text(encoding="utf-8"))
            self._log(agent, data["model"], data["usage"], data.get("seconds", 0.0), cached=True)
            return data["output"]

        model = self.model
        last_err: Exception | None = None
        rate_limited = 0
        for attempt in range(7):
            t0 = time.time()
            try:
                with _SLOTS:
                    _pace()
                    text, usage = self._call(model, system, prompt)
                out = _extract_json(text)
                dt = time.time() - t0
                self._log(agent, model, usage, dt, cached=False)
                if USE_CACHE:
                    CACHE_DIR.mkdir(parents=True, exist_ok=True)
                    cache_file.write_text(
                        json.dumps({"model": model, "usage": usage, "seconds": round(dt, 2), "output": out}),
                        encoding="utf-8",
                    )
                return out
            except (requests.Timeout, requests.ConnectionError) as e:
                last_err = e
                if self.fallback_model and attempt >= 1:
                    model = self.fallback_model
            except _Retryable as e:
                last_err = e
                if "429" in str(e):
                    rate_limited += 1
                    m = re.search(r'"retryDelay":\s*"(\d+)', str(e))
                    wait = int(m.group(1)) + 1 if m else 20
                    if self.fallback_model and model != self.fallback_model:
                        model = self.fallback_model  # logged per call, so the switch is visible
                        continue
                    time.sleep(min(wait, 65))
                    continue
            except (LLMError, json.JSONDecodeError) as e:
                if "is not set" in str(e):
                    raise  # missing API key: retrying cannot help
                last_err = e
            time.sleep(min(2 * (attempt + 1) ** 2, 30))
        raise LLMError(f"{agent}: LLM call failed after retries: {last_err}")

    # ----------------------------------------------------------------- private
    def _log(self, agent: str, model: str, usage: dict, seconds: float, cached: bool):
        tin, tout = usage.get("in", 0), usage.get("out", 0)
        pin, pout = PRICES.get(model, (float(os.getenv("BIDPROOF_PRICE_IN", 0)), float(os.getenv("BIDPROOF_PRICE_OUT", 0))))
        # cost/seconds are what the call costs fresh (cached calls replay the original figures)
        cost = 0.0 if self.provider == "ollama" else (tin * pin + tout * pout) / 1e6
        with _log_lock:
            RUN_LOG.append(
                {
                    "agent": agent,
                    "provider": self.provider,
                    "model": model,
                    "input_tokens": tin,
                    "output_tokens": tout,
                    "seconds": round(seconds, 2),
                    "est_cost_usd": round(cost, 5),
                    "cached": cached,
                }
            )

    def _call(self, model: str, system: str, prompt: str) -> tuple[str, dict]:
        if self.provider == "gemini":
            return self._gemini(model, system, prompt)
        if self.provider == "anthropic":
            return self._anthropic(model, system, prompt)
        return self._openai_compat(model, system, prompt)

    def _check(self, r: requests.Response) -> None:
        if r.status_code in (429, 500, 502, 503, 504):
            raise _Retryable(f"HTTP {r.status_code}: {r.text[:3000]}")
        if not r.ok:
            raise LLMError(f"HTTP {r.status_code}: {r.text[:300]}")

    def _gemini(self, model, system, prompt):
        key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not key:
            raise LLMError("GEMINI_API_KEY is not set (see .env.example)")
        gen = {"responseMimeType": "application/json", "temperature": 0, "maxOutputTokens": 16384}
        level = os.getenv("BIDPROOF_THINKING", "low")
        if level and "lite" not in model:
            gen["thinkingConfig"] = {"thinkingLevel": level}
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": gen,
            },
            timeout=self.timeout,
        )
        self._check(r)
        j = r.json()
        try:
            text = "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError):
            raise _Retryable(f"Empty Gemini response: {str(j)[:200]}")
        u = j.get("usageMetadata", {})
        return text, {
            "in": u.get("promptTokenCount", 0),
            "out": u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0),
        }

    def _anthropic(self, model, system, prompt):
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        r = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
            json={
                "model": model,
                "max_tokens": 16000,
                "temperature": 0,
                "system": system + "\nRespond with a single JSON object only.",
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=self.timeout,
        )
        self._check(r)
        j = r.json()
        text = "".join(b.get("text", "") for b in j.get("content", []))
        u = j.get("usage", {})
        return text, {"in": u.get("input_tokens", 0), "out": u.get("output_tokens", 0)}

    def _openai_compat(self, model, system, prompt):
        if self.provider == "ollama":
            base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
            key = "ollama"
        else:
            base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
            key = os.getenv("OPENAI_API_KEY", "")
        r = requests.post(
            f"{base.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=max(self.timeout, 600 if self.provider == "ollama" else 0),
        )
        self._check(r)
        j = r.json()
        u = j.get("usage", {})
        return j["choices"][0]["message"]["content"], {
            "in": u.get("prompt_tokens", 0),
            "out": u.get("completion_tokens", 0),
        }


class _Retryable(Exception):
    pass
