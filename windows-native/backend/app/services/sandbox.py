"""Docker sandbox for untrusted generated code.

Files are copied into a fresh named volume (no host bind mounts), a locked-down container runs the
trusted in-image runner, results are copied back out, and container + volume are destroyed.
"""
from __future__ import annotations

import io
import json
import tarfile
import time
import uuid
from dataclasses import dataclass, field

from ..config import Settings, get_settings
from ..security.execution_policy import assert_policy, container_kwargs
from ..security.path_validation import UnsafePathError, normalize_relative_path


class SandboxUnavailable(RuntimeError):
    """Docker daemon or image is not available. Generated code is never run on the host instead."""


@dataclass
class SandboxResult:
    mode: str
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    oom_killed: bool
    duration_s: float
    files: dict[str, bytes] = field(default_factory=dict)  # files under /work/out
    extra: dict = field(default_factory=dict)  # mode-specific runner output (e.g. mutants)
    infra_error: str | None = None


class DockerSandbox:
    def __init__(self, settings: Settings | None = None):
        self.s = settings or get_settings()
        self._client = None

    @property
    def client(self):
        if self._client is None:
            try:
                import docker

                c = docker.from_env(timeout=60)
                c.ping()
                self._client = c
            except Exception as e:
                raise SandboxUnavailable(f"Docker daemon unavailable: {type(e).__name__}: {e}") from e
        return self._client

    def check(self) -> dict:
        """Report sandbox readiness (used by /health)."""
        try:
            self.client.images.get(self.s.sandbox_image)
            return {"available": True, "image": self.s.sandbox_image}
        except SandboxUnavailable as e:
            return {"available": False, "reason": str(e)}
        except Exception as e:
            return {"available": False, "reason": f"image {self.s.sandbox_image} missing: {type(e).__name__}"}

    # ------------------------------------------------------------------ public API
    def execute(self, files: dict[str, bytes], mode: str, args: dict | None = None, timeout: int = 60) -> SandboxResult:
        import docker

        args = dict(args or {})
        timeout = max(5, min(int(timeout), self.s.sandbox_exec_timeout))
        args.setdefault("timeout", max(3, timeout - 10))
        self._validate_files(files)
        client = self.client
        try:
            client.images.get(self.s.sandbox_image)
        except Exception as e:
            raise SandboxUnavailable(f"Sandbox image {self.s.sandbox_image!r} not found; build it first") from e

        uid = uuid.uuid4().hex[:12]
        volume = f"rf-vol-{uid}"
        name = f"rf-run-{uid}"
        client.volumes.create(name=volume, labels={"reproforge": "sandbox"})
        container = None
        t0 = time.time()
        try:
            kw = container_kwargs(self.s, volume=volume, command=[mode, json.dumps(args)], name=name)
            assert_policy(kw)
            container = client.containers.create(**{k: v for k, v in kw.items() if k != "detach"})
            container.put_archive("/work", self._tar(files))
            container.start()
            timed_out = False
            try:
                container.wait(timeout=timeout)
            except Exception:
                timed_out = True
                try:
                    container.kill()
                except Exception:
                    pass
            container.reload()
            state = container.attrs.get("State", {})
            logs = self._read_logs(container)
            out_files, limit_error = self._fetch_out(container)
            res = SandboxResult(mode=mode, exit_code=state.get("ExitCode"), stdout="", stderr=logs[-4000:],
                                timed_out=timed_out, oom_killed=bool(state.get("OOMKilled")),
                                duration_s=round(time.time() - t0, 3), files=out_files)
            if limit_error:
                res.infra_error = limit_error
                return res
            raw = out_files.pop("result.json", None)
            if raw:
                try:
                    r = json.loads(raw)
                    res.stdout, res.stderr = r.pop("stdout", ""), r.pop("stderr", "")
                    res.timed_out = res.timed_out or bool(r.pop("timed_out", False))
                    res.exit_code = r.pop("returncode", res.exit_code)
                    r.pop("duration_s", None)
                    r.pop("mode", None)
                    res.extra = r
                except json.JSONDecodeError:
                    res.infra_error = "runner result was not valid JSON"
            elif not timed_out:
                res.infra_error = "runner produced no result (container crashed or was OOM-killed)"
            return res
        except SandboxUnavailable:
            raise
        except docker.errors.DockerException as e:
            raise SandboxUnavailable(f"Docker error: {type(e).__name__}: {e}") from e
        finally:
            try:
                if container is not None:
                    container.remove(force=True)
            except Exception:
                pass
            try:
                client.volumes.get(volume).remove(force=True)
            except Exception:
                pass

    def reap_orphans(self, min_volume_age_s: int = 300) -> dict:
        """Remove sandbox leftovers from a crashed server (its finally-block never ran).

        Conservative on purpose: only containers labelled reproforge=sandbox that already EXITED/died, and rf-vol-* volumes
        labelled reproforge=sandbox that no container references and that are older than min_volume_age_s. A container that
        is created or running (possibly another server's in-flight job) is never touched. Never raises.
        """
        removed = {"containers": [], "volumes": []}
        try:
            client = self.client
            freed: set[str] = set()  # volumes that belonged to an exited sandbox container removed just now
            for c in client.containers.list(all=True, filters={"label": "reproforge=sandbox"}):
                if c.status in ("exited", "dead"):
                    freed |= {m.get("Name") for m in (c.attrs.get("Mounts") or []) if m.get("Name")}
                    c.remove(force=True)
                    removed["containers"].append(c.name)
            in_use = {m.get("Name") for c in client.containers.list(all=True) for m in (c.attrs.get("Mounts") or [])}
            now = time.time()
            for v in client.volumes.list(filters={"label": "reproforge=sandbox"}):
                if not v.name.startswith("rf-vol-") or v.name in in_use:
                    continue
                if v.name in freed:
                    v.remove(force=True)
                    removed["volumes"].append(v.name)
                    continue
                created = v.attrs.get("CreatedAt", "")
                try:
                    from datetime import datetime
                    age = now - datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
                except ValueError:
                    age = 0
                if age >= min_volume_age_s:
                    v.remove(force=True)
                    removed["volumes"].append(v.name)
        except Exception as e:  # Docker unavailable or racing removal: cleanup is best-effort and must not block startup
            removed["error"] = type(e).__name__
        return removed

    def environment_manifest(self) -> dict:
        r = self.execute({}, "manifest", {}, timeout=30)
        return {"image": self.s.sandbox_image, "python": r.extra.get("python"),
                "platform": r.extra.get("platform"), "packages": r.extra.get("packages", {})}

    # ------------------------------------------------------------------ helpers
    def _validate_files(self, files: dict[str, bytes]) -> None:
        total = 0
        for p, b in files.items():
            try:
                normalize_relative_path(p)
            except UnsafePathError as e:
                raise ValueError(f"unsafe sandbox path {p!r}: {e}") from e
            total += len(b)
        if total > self.s.sandbox_max_upload_bytes:
            raise ValueError("sandbox input exceeds size limit")

    @staticmethod
    def _tar(files: dict[str, bytes]) -> bytes:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            dirs: set[str] = set()
            for path in files:
                parts = path.split("/")[:-1]
                for i in range(1, len(parts) + 1):
                    dirs.add("/".join(parts[:i]))
            for d in sorted(dirs):
                ti = tarfile.TarInfo(d)
                ti.type, ti.mode, ti.uid, ti.gid = tarfile.DIRTYPE, 0o755, 10001, 10001
                tar.addfile(ti)
            for path, data in files.items():
                ti = tarfile.TarInfo(path)
                ti.size, ti.mode, ti.uid, ti.gid = len(data), 0o644, 10001, 10001
                tar.addfile(ti, io.BytesIO(data))
        return buf.getvalue()

    def _read_logs(self, container) -> str:
        """Bounded log read: never buffer more than sandbox_max_log_bytes from untrusted output."""
        cap, buf = self.s.sandbox_max_log_bytes, bytearray()
        try:
            for chunk in container.logs(stdout=True, stderr=True, tail=200, stream=True):
                buf.extend(chunk[: cap - len(buf) + 1])
                if len(buf) > cap:
                    return buf[:cap].decode("utf-8", "replace") + "\n...[container log truncated]..."
        except Exception:
            pass
        return buf.decode("utf-8", "replace")

    def _fetch_out(self, container) -> tuple[dict[str, bytes], str | None]:
        """Read /work/out with hard caps on the aggregate archive, member size and member count.

        Returns (files, limit_error). On an aggregate overflow nothing is kept: partial output is never treated as evidence.
        """
        cap = self.s.sandbox_max_output_bytes
        member_cap, max_members = self.s.sandbox_max_output_member_bytes, self.s.sandbox_max_output_members
        out: dict[str, bytes] = {}
        try:
            stream, _ = container.get_archive("/work/out")
            raw = bytearray()
            for chunk in stream:  # streamed: memory use is bounded by the cap, not by what the code wrote
                raw.extend(chunk)
                if len(raw) > cap + 1024 * 1024:  # tar headers/padding allowance
                    close = getattr(stream, "close", None)
                    if close:
                        close()
                    return {}, f"sandbox output exceeds the {cap} byte limit; no output was collected"
        except Exception:
            return out, None
        with tarfile.open(fileobj=io.BytesIO(bytes(raw))) as tar:
            members = [m for m in tar.getmembers() if m.isfile()]
            if len(members) > max_members:
                return {}, f"sandbox output has {len(members)} files; the limit is {max_members}"
            for m in members:
                if m.size > member_cap:
                    continue
                rel = m.name.split("/", 1)[1] if "/" in m.name else m.name
                try:
                    normalize_relative_path(rel, allowed_ext=None)
                except UnsafePathError:
                    continue
                f = tar.extractfile(m)
                if f:
                    out[rel] = f.read()
        return out, None
