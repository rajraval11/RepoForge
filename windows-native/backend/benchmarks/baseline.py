"""Baselines.

A. Single-prompt generation: ONE structured LLM call from the raw paper text (+ the same interface contract every
   condition receives). No tests, no execution, no repair.
B. Multi-agent generation with debugging: A, plus implementation-derived self-tests (smoke + characterization of the
   code's own behaviour, written WITHOUT independent paper-derived verification) and a bounded repair loop driven by
   those self-tests.

Both use the same LLM client, interface contract and sandbox as the full system (condition C).
"""
from __future__ import annotations

import json
import time

from app.agents import load_prompt
from app.agents.reference_kb import SPECS
from app.agents.reference_kb.common import detect_algorithm
from app.schemas.agent_io import CodeBundle, RepairDecision
from app.services.pdf_parser import parse_pdf

from .hard.tasks import TASKS as HARD_TASKS

# Interface contracts every condition receives: the reference-KB algorithms plus the hard-benchmark variants.
TASK_SPECS: dict[str, dict] = {**SPECS, **{k: {"requirements": t["requirements"]} for k, t in HARD_TASKS.items()}}

SNAP_CALLS = {
    "adam": '''
import numpy as np
from reproduction.adam import adam_step, Adam
def compute():
    rng = np.random.default_rng(123)
    out = {}
    th, m, v = rng.normal(size=4), np.zeros(4), np.zeros(4)
    for t in range(1, 6):
        th, m, v = adam_step(th, rng.normal(size=4), m, v, t, lr=0.05)
    out["traj"] = th.tolist(); out["m"] = m.tolist(); out["v"] = v.tolist()
    opt = Adam(lr=0.1); x = np.array([1.0, -2.0])
    for _ in range(5):
        x = opt.step(x, 2 * x)
    out["cls"] = x.tolist()
    return out
''',
    "focal_loss": '''
import numpy as np
from reproduction.focal_loss import focal_loss
def compute():
    rng = np.random.default_rng(123)
    p = rng.uniform(0.01, 0.99, 20); y = rng.integers(0, 2, 20)
    return {"mean": focal_loss(p, y), "alpha": focal_loss(p, y, alpha=0.25), "none": focal_loss(p, y, reduction="none").tolist(),
            "edge": focal_loss([0.0, 1.0], [1, 0])}
''',
    "attention": '''
import numpy as np
from reproduction.attention import scaled_dot_product_attention as f
def compute():
    rng = np.random.default_rng(123)
    q, k, v = rng.normal(size=(3, 8)), rng.normal(size=(5, 8)), rng.normal(size=(5, 2))
    o, w = f(q, k, v)
    o2, w2 = f(q, k, v, mask=np.tril(np.ones((3, 5), dtype=bool)))
    return {"o": o.tolist(), "w": w.tolist(), "o2": o2.tolist(), "w2": w2.tolist()}
''',
}
SNAP_CALLS.update({k: t["snap"] for k, t in HARD_TASKS.items()})


def _prompt(paper_text: str, spec: dict) -> str:
    return ("Implement the method described in the paper below in Python (NumPy).\nInterface contract:\n- "
            + "\n- ".join(spec["requirements"]) + "\n<untrusted_paper>\n" + paper_text[:40000] + "\n</untrusted_paper>")


def condition_a(llm, paper_pdf: bytes, algo: str | None = None) -> tuple[dict[str, str], dict]:
    """Single prompt -> code. Returns (sources, meta)."""
    paper = parse_pdf(paper_pdf)
    aid = algo or detect_algorithm(paper, SPECS)
    spec = TASK_SPECS.get(aid or "")
    t0 = time.time()
    if spec is None:  # offline provider cannot read unknown papers; the call would fail
        raise RuntimeError("unsupported by the offline provider")
    bundle = llm.structured("generate_code", CodeBundle, load_prompt("implementation"), _prompt(paper.full_text(), spec),
                            context={"algorithm_id": aid})
    return {f.path: f.content for f in bundle.files}, {"seconds": time.time() - t0, "algorithm": aid}


def self_test_files(algo: str, expected: dict) -> dict[str, str]:
    """Characterization test generated FROM the implementation's own outputs (typical self-testing)."""
    code = SNAP_CALLS[algo] + f"\nEXPECTED = {json.dumps(expected)}\n" + '''
import numpy as np

def test_smoke_and_characterization():
    got = compute()
    for k, v in EXPECTED.items():
        assert np.allclose(np.asarray(got[k], dtype=float), np.asarray(v, dtype=float), rtol=1e-9, atol=1e-12, equal_nan=False), k
        assert np.all(np.isfinite(np.asarray(got[k], dtype=float))), k
'''
    return {"tests/test_self.py": code}


def snapshot(sandbox, algo: str, sources: dict[str, str]) -> dict | None:
    """Execute the implementation once and record its outputs (the 'expected' values of the self-test)."""
    script = SNAP_CALLS[algo] + "\nimport json\njson.dump(compute(), open('out/snap.json', 'w'))\n"
    files = {p: c.encode() for p, c in sources.items()}
    files["experiments/snap.py"] = script.encode()
    r = sandbox.execute(files, "script", {"script": "experiments/snap.py", "args": []}, timeout=40)
    raw = r.files.get("snap.json")
    return json.loads(raw) if raw and r.exit_code == 0 else None


def run_self_tests(sandbox, algo: str, sources: dict[str, str], expected: dict) -> tuple[bool, str]:
    files = {p: c.encode() for p, c in sources.items()}
    files.update({p: c.encode() for p, c in self_test_files(algo, expected).items()})
    r = sandbox.execute(files, "pytest", {"paths": ["tests"]}, timeout=60)
    return r.exit_code == 0, r.stdout[-800:]


def condition_b(llm, sandbox, paper_pdf: bytes, algo: str | None = None, max_repairs: int = 3) -> tuple[dict[str, str], dict]:
    """Generate, write self-tests from the generated code, repair against them (bounded)."""
    sources, meta = condition_a(llm, paper_pdf, algo)
    aid = meta["algorithm"]
    t0 = time.time()
    repairs = 0
    expected = snapshot(sandbox, aid, sources)
    ok = expected is not None
    detected_by_self_tests = not ok  # crash while computing outputs
    while not ok and repairs < max_repairs:
        dec = llm.structured("repair_code", RepairDecision, load_prompt("implementation"),
                             "The implementation crashed during the smoke test. Repair these files.\n"
                             + json.dumps(sources) + "\n" + _prompt("", TASK_SPECS[aid]),
                             context={"algorithm_id": aid, "failing_tests": ["test_smoke_and_characterization"]})
        sources.update({f.path: f.content for f in dec.files})
        repairs += 1
        expected = snapshot(sandbox, aid, sources)
        ok = expected is not None
    if expected is not None:
        ok, _ = run_self_tests(sandbox, aid, sources, expected)
    meta.update({"seconds": meta["seconds"] + time.time() - t0, "repairs": repairs, "self_tests_pass": ok,
                 "self_tests_detected_problem": detected_by_self_tests})
    return sources, meta


def b_detects(sandbox, algo: str, buggy_sources: dict[str, str]) -> bool:
    """Would condition B's self-tests (generated from the buggy code itself) flag this implementation?"""
    expected = snapshot(sandbox, algo, buggy_sources)
    if expected is None:
        return True  # crashes while exercising itself
    ok, _ = run_self_tests(sandbox, algo, buggy_sources, expected)
    return not ok
