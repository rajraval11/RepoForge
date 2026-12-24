"""Trusted in-container runner. Executes untrusted code under /work and writes /work/out/result.json.

Modes (argv[1]); argv[2] is a JSON argument string:
  pytest    {"paths": ["tests"], "timeout": 60}
  script    {"script": "experiments/exp.py", "args": ["configs/a.json", "out/a.json"], "timeout": 60}
  mutation  {"source_dir": "reproduction", "tests": ["tests"], "max_mutants": 12, "per_mutant_timeout": 30, "seed": 0}
  manifest  {}
"""
from __future__ import annotations

import ast
import copy
import json
import os
import platform
import random
import shutil
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

WORK = Path("/work")
OUT = WORK / "out"
CAP = 200_000  # bytes of captured output kept per stream


def _cap(text: str) -> str:
    if len(text) <= CAP:
        return text
    return text[: CAP // 2] + "\n...[output truncated]...\n" + text[-CAP // 2 :]


def _run(cmd, timeout, cwd=WORK, env_extra=None):
    env = dict(os.environ)
    env.update(env_extra or {})
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout, env=env)
        return {"returncode": p.returncode, "stdout": _cap(p.stdout), "stderr": _cap(p.stderr),
                "timed_out": False, "duration_s": round(time.time() - t0, 3)}
    except subprocess.TimeoutExpired as e:
        so = (e.stdout.decode() if isinstance(e.stdout, bytes) else e.stdout) or ""
        se = (e.stderr.decode() if isinstance(e.stderr, bytes) else e.stderr) or ""
        return {"returncode": None, "stdout": _cap(so), "stderr": _cap(se), "timed_out": True,
                "duration_s": round(time.time() - t0, 3)}


def mode_pytest(a):
    paths = a.get("paths") or ["tests"]
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short",
           f"--junitxml={OUT / 'junit.xml'}", *paths]
    return _run(cmd, a.get("timeout", 60))


def mode_script(a):
    script = a["script"]
    cmd = [sys.executable, script, *[str(x) for x in a.get("args", [])]]
    return _run(cmd, a.get("timeout", 60))


# ---------------------------------------------------------------- mutation testing
class _Mutator(ast.NodeTransformer):
    SWAP_BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
    SWAP_CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}

    def __init__(self, target: int | None):
        self.target = target
        self.count = 0
        self.info = None

    def _hit(self, node, desc):
        idx = self.count
        self.count += 1
        if self.target is not None and idx == self.target:
            self.info = {"line": getattr(node, "lineno", None), "description": desc}
            return True
        return False

    def visit_BinOp(self, node):
        self.generic_visit(node)
        new = self.SWAP_BIN.get(type(node.op))
        if new and self._hit(node, f"binary operator {type(node.op).__name__} -> {new.__name__}"):
            node.op = new()
        return node

    def visit_Compare(self, node):
        self.generic_visit(node)
        for i, op in enumerate(node.ops):
            new = self.SWAP_CMP.get(type(op))
            if new and self._hit(node, f"comparison {type(op).__name__} -> {new.__name__}"):
                node.ops[i] = new()
        return node

    def visit_UnaryOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.USub) and self._hit(node, "unary minus removed"):
            return node.operand
        return node

    def visit_Constant(self, node):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            if self._hit(node, f"constant {node.value!r} -> {node.value + 1!r}"):
                return ast.copy_location(ast.Constant(value=node.value + 1), node)
        return node


def _count_mutants(tree) -> int:
    m = _Mutator(None)
    m.visit(copy.deepcopy(tree))
    return m.count


def mode_mutation(a):
    src_dir = WORK / a.get("source_dir", "reproduction")
    tests = a.get("tests") or ["tests"]
    max_m = int(a.get("max_mutants", 12))
    per_t = int(a.get("per_mutant_timeout", 30))
    rng = random.Random(int(a.get("seed", 0)))
    candidates = []
    for f in sorted(src_dir.glob("*.py")):
        if f.name == "__init__.py":
            continue
        tree = ast.parse(f.read_text())
        for i in range(_count_mutants(tree)):
            candidates.append((f, i))
    rng.shuffle(candidates)
    chosen = sorted(candidates[:max_m], key=lambda c: (str(c[0]), c[1]))
    results = []
    for n, (f, idx) in enumerate(chosen):
        tree = ast.parse(f.read_text())
        mut = _Mutator(idx)
        new_tree = mut.visit(tree)
        ast.fix_missing_locations(new_tree)
        mdir = Path(f"/tmp/mut_{n}")
        if mdir.exists():
            shutil.rmtree(mdir)
        shutil.copytree(WORK, mdir, ignore=shutil.ignore_patterns("out", ".hypothesis", "__pycache__", ".pytest_cache"))
        (mdir / f.relative_to(WORK)).write_text(ast.unparse(new_tree))
        r = _run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests], per_t,
                 cwd=mdir, env_extra={"PYTHONPATH": str(mdir)})
        status = "killed" if (r["timed_out"] or r["returncode"] not in (0, 5)) else "survived"
        results.append({"id": f"mut-{n + 1}", "file": str(f.relative_to(WORK)), "line": (mut.info or {}).get("line"),
                        "description": (mut.info or {}).get("description"), "status": status,
                        "duration_s": r["duration_s"]})
        shutil.rmtree(mdir, ignore_errors=True)
    killed = sum(1 for m in results if m["status"] == "killed")
    return {"returncode": 0, "stdout": "", "stderr": "", "timed_out": False, "duration_s": 0,
            "mutants": results, "total_candidates": len(candidates),
            "mutation_score": (killed / len(results)) if results else None}


def mode_manifest(_a):
    pk = {}
    for name in ("numpy", "scipy", "scikit-learn", "sympy", "pytest", "hypothesis", "torch"):
        try:
            pk[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            pk[name] = None
    return {"returncode": 0, "stdout": "", "stderr": "", "timed_out": False, "duration_s": 0,
            "python": platform.python_version(), "platform": platform.platform(), "packages": pk}


MODES = {"pytest": mode_pytest, "script": mode_script, "mutation": mode_mutation, "manifest": mode_manifest}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    if mode not in MODES:
        res = {"returncode": 2, "stdout": "", "stderr": f"unknown mode {mode!r}", "timed_out": False, "duration_s": 0}
    else:
        try:
            res = MODES[mode](args)
        except Exception as e:  # runner bug or bad args; never hide it
            res = {"returncode": 2, "stdout": "", "stderr": f"runner error: {type(e).__name__}: {e}",
                   "timed_out": False, "duration_s": 0}
    res["mode"] = mode
    (OUT / "result.json").write_text(json.dumps(res))
    print("REPROFORGE_DONE")


if __name__ == "__main__":
    main()
