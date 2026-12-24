"""Validates and persists files produced by agents (untrusted model output)."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..schemas.agent_io import SourceFile
from ..security.execution_policy import scan_source
from ..security.path_validation import UnsafePathError, normalize_relative_path
from . import version_manager as vm

ROLE_PREFIXES = {"reproduction/": "source", "tests/": "test", "experiments/": "experiment"}
ALLOWED_ROOTS = tuple(ROLE_PREFIXES) + ("requirements.txt", "README.md")


@dataclass
class SaveReport:
    saved: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    policy_findings: list[dict] = field(default_factory=list)


def _public_signatures(src: str) -> dict[str, dict]:
    """{qualified public function name: {params: [...], defaults: {param: source}}} for top-level functions and methods."""
    import ast

    try:
        tree = ast.parse(src)
    except SyntaxError:
        return {}
    out: dict[str, dict] = {}

    def sig(fn):
        a = fn.args
        pos = a.posonlyargs + a.args
        defaults = {p.arg: ast.unparse(d) for p, d in zip(pos[len(pos) - len(a.defaults):], a.defaults)}
        defaults.update({p.arg: ast.unparse(d) for p, d in zip(a.kwonlyargs, a.kw_defaults) if d is not None})
        return {"params": [p.arg for p in pos + a.kwonlyargs], "defaults": defaults}

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            out[node.name] = sig(node)
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            for m in node.body:
                if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and (not m.name.startswith("_") or m.name == "__init__"):
                    out[f"{node.name}.{m.name}"] = sig(m)
    return out


def interface_drift(old_src: str, new_src: str) -> list[str]:
    """Changes a REPAIR must not make: removing/renaming a public function, changing its parameters, or changing a default.

    Defaults encode the paper's stated values and the pre-registered assumption choices. Changing them to make a failing
    test pass is tuning to the test, which ReproForge forbids; such repairs are rejected and the test is sent for review.
    """
    old, new = _public_signatures(old_src), _public_signatures(new_src)
    problems = []
    for name, o in old.items():
        n = new.get(name)
        if n is None:
            problems.append(f"public function {name} removed or renamed")
            continue
        if n["params"] != o["params"]:
            problems.append(f"{name} parameters changed {o['params']} -> {n['params']}")
        for p, d in o["defaults"].items():
            if p in n["defaults"] and n["defaults"][p] != d:
                problems.append(f"{name}({p}) default changed {d} -> {n['defaults'][p]}")
            elif p not in n["defaults"] and p in n["params"]:
                problems.append(f"{name}({p}) default {d} removed")
    return problems


def role_for(path: str) -> str | None:
    for pref, role in ROLE_PREFIXES.items():
        if path.startswith(pref):
            return role
    return "doc" if path in ("requirements.txt", "README.md") else None


def save_bundle(run_id: str, files: list[SourceFile], *, author: str, reason: str, allowed_roles: set[str],
                freeze_tests: bool = False) -> SaveReport:
    rep = SaveReport()
    for f in files:
        try:
            path = normalize_relative_path(f.path)
        except UnsafePathError as e:
            rep.rejected.append({"path": f.path, "reason": str(e)})
            continue
        role = role_for(path)
        if role is None or role not in allowed_roles:
            rep.rejected.append({"path": path, "reason": f"{author} may not write role {role!r}"})
            continue
        if path.endswith(".py"):
            findings = scan_source(f.content, filename=path)
            if findings:
                rep.policy_findings.extend({"path": path, "line": x.line, "message": x.message} for x in findings)
                rep.rejected.append({"path": path, "reason": "static policy scan: " + "; ".join(x.message for x in findings[:3])})
                continue
        try:
            info = vm.save_file(run_id, path, f.content, role=role, author=author, reason=f.rationale or reason,
                                frozen=freeze_tests and role == "test")
            rep.saved.append(info)
        except vm.FrozenTestViolation as e:
            rep.rejected.append({"path": path, "reason": str(e)})
    return rep
