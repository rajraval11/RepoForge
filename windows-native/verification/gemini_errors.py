"""Classify every failed Gemini attempt in both stores (read-only)."""
import json
import re
import sqlite3
from collections import Counter
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_paths import EVIDENCE, STORAGE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
cnt = Counter()
for db in (EVIDENCE / "storage/reproforge.db", STORAGE / "reproforge.db"):
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    for (d,) in c.execute("select data from records where kind='llm_call'"):
        x = json.loads(d)
        if x.get("ok"):
            continue
        e = x.get("error") or ""
        kind = ("429/quota" if re.search(r"429|RESOURCE_EXHAUSTED|quota", e, re.I) else
                "503 overload" if "503" in e else "schema validation" if e.startswith("schema") else e[:60])
        cnt[kind] += 1
print(dict(cnt))
