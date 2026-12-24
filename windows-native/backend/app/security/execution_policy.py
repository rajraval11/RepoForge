"""Execution policy for untrusted generated code.

* `container_kwargs` builds the (only) Docker configuration used to run generated code.
* `assert_policy` verifies a configuration against the policy before anything starts.
* `scan_source` is a *defense-in-depth* static scan. It is NOT the security boundary;
  the container is.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass

from ..config import Settings

FORBIDDEN_IMPORTS = {"socket", "subprocess", "ctypes", "multiprocessing", "http", "urllib", "requests",
                     "ftplib", "smtplib", "telnetlib", "pty", "shutil", "importlib", "pickle", "marshal", "docker"}
FORBIDDEN_NAME_CALLS = {"eval", "exec", "compile", "__import__"}
FORBIDDEN_ATTR_CALLS = {"system", "popen", "fork", "spawn", "execv", "execve", "startfile"}


@dataclass
class ScanFinding:
    line: int
    message: str


def scan_source(source: str, *, filename: str = "<generated>") -> list[ScanFinding]:
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as e:
        return [ScanFinding(e.lineno or 0, f"syntax error: {e.msg}")]
    out: list[ScanFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] in FORBIDDEN_IMPORTS:
                    out.append(ScanFinding(node.lineno, f"forbidden import {a.name}"))
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module.split(".")[0] in FORBIDDEN_IMPORTS:
                out.append(ScanFinding(node.lineno, f"forbidden import from {node.module}"))
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in FORBIDDEN_NAME_CALLS:
                out.append(ScanFinding(node.lineno, f"forbidden call {f.id}()"))
            elif isinstance(f, ast.Attribute) and f.attr in FORBIDDEN_ATTR_CALLS:
                out.append(ScanFinding(node.lineno, f"forbidden call .{f.attr}()"))
    return out


def container_kwargs(s: Settings, *, volume: str, command: list[str], name: str) -> dict:
    return dict(
        image=s.sandbox_image,
        command=command,
        name=name,
        user="10001:10001",
        network_mode="none",
        read_only=True,
        cap_drop=["ALL"],
        security_opt=["no-new-privileges:true"],
        mem_limit=s.sandbox_memory,
        memswap_limit=s.sandbox_memory,  # no swap
        nano_cpus=int(s.sandbox_cpus * 1e9),
        pids_limit=s.sandbox_pids,
        tmpfs={"/tmp": f"rw,noexec,nosuid,size={s.sandbox_tmpfs_mb}m"},
        volumes={volume: {"bind": "/work", "mode": "rw"}},
        environment={"PYTHONHASHSEED": "0", "HOME": "/tmp"},  # no host env / credentials passed
        working_dir="/work",
        detach=True,
        privileged=False,
        auto_remove=False,
        labels={"reproforge": "sandbox"},
    )


def assert_policy(kw: dict) -> None:
    """Raise if a container config violates the execution policy."""
    problems = []
    if kw.get("network_mode") != "none":
        problems.append("network must be disabled")
    if kw.get("user", "root").split(":")[0] in ("", "0", "root"):
        problems.append("must run as non-root")
    if kw.get("privileged"):
        problems.append("privileged containers are forbidden")
    if kw.get("cap_drop") != ["ALL"]:
        problems.append("all capabilities must be dropped")
    if not kw.get("read_only"):
        problems.append("root filesystem must be read-only")
    if "no-new-privileges:true" not in (kw.get("security_opt") or []):
        problems.append("no-new-privileges required")
    if kw.get("memswap_limit") != kw.get("mem_limit"):
        problems.append("swap must be disabled")
    for k in ("nano_cpus", "pids_limit"):
        if not isinstance(kw.get(k), int) or kw[k] <= 0:
            problems.append(f"{k} must be positive")
    if not re.fullmatch(r"[1-9][0-9]*[bkmg]?", str(kw.get("mem_limit")), re.I):
        problems.append("memory limit must be positive")
    for host_path in (kw.get("volumes") or {}):
        if "/" in host_path or "\\" in host_path or ":" in host_path:
            problems.append("host bind mounts are forbidden (named volumes only)")
    if any("docker.sock" in str(v) for v in (kw.get("volumes") or {})):
        problems.append("docker socket must not be mounted")
    if kw.get("environment") and any(("KEY" in k.upper() or "TOKEN" in k.upper() or "SECRET" in k.upper())
                                     for k in kw["environment"]):
        problems.append("credentials must not be passed to the sandbox")
    if problems:
        raise PermissionError("execution policy violation: " + "; ".join(problems))
