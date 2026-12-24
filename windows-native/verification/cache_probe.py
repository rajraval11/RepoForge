"""Cross-process cache probe. 'put' writes one entry in this process; 'get' (a different process) must read it back."""
import json
import sys

from app.services import llm_cache

mode, key = sys.argv[1], llm_cache.make_key("gemini", "probe-model", "understand", "PaperUnderstanding", "sys", "prompt", None)
if mode == "put":
    llm_cache.put(key, json.dumps({"probe": True, "n": 42}), 111, 222, "understand")
    print("PUT", key)
else:
    hit = llm_cache.get(key)
    print("GET", key, json.dumps(hit))
    raise SystemExit(0 if hit and json.loads(hit["output"]) == {"probe": True, "n": 42} and hit["prompt_tokens"] == 111 else 1)
