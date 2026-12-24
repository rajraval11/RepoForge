"""Verify settings load from .env without printing secrets."""
from app.config import get_settings

s = get_settings()
k = s.gemini_api_key
print("provider:", s.llm_provider, "-> resolved:", s.resolved_provider)
print("model:", s.gemini_model)
print("key loaded:", bool(k), "| length:", len(k or ""), "| looks like Google key (starts 'AIza'):", (k or "").startswith("AIza"))
print("repr(settings) leaks key:", bool(k) and k in repr(s))
