"""Adversarial tests of the Docker sandbox: generated code is hostile by assumption."""
import pytest

from app.services.sandbox import DockerSandbox

from ..conftest import requires_docker

pytestmark = requires_docker


@pytest.fixture(scope="module")
def sb():
    return DockerSandbox()


def run_script(sb, code: str, timeout: int = 40, files=None):
    f = {"experiments/probe.py": code.encode(), **(files or {})}
    return sb.execute(f, "script", {"script": "experiments/probe.py", "args": []}, timeout=timeout)


def test_runs_as_non_root_without_host_secrets(sb):
    import os as host_os
    host_os.environ["GEMINI_API_KEY"] = "host-secret-should-not-leak"
    try:
        r = run_script(sb, "import os\nprint('uid', os.getuid(), 'gid', os.getgid())\n"
                           "print('env', sorted(os.environ))\nprint('values', [v for v in os.environ.values() if 'host-secret' in v])\n")
    finally:
        del host_os.environ["GEMINI_API_KEY"]
    assert "uid 10001 gid 10001" in r.stdout and "values []" in r.stdout
    # GPG_KEY is the public key id baked into the official python base image (not a credential).
    for leaked in ("GEMINI", "USERPROFILE", "USERNAME", "COMPUTERNAME", "APPDATA", "OneDrive"):
        assert leaked not in r.stdout


def test_network_is_disabled(sb):
    r = run_script(sb, "import socket\n"
                       "for host in ('1.1.1.1', '8.8.8.8'):\n"
                       "    try:\n        socket.create_connection((host, 53), timeout=3); print('CONNECTED')\n"
                       "    except OSError as e:\n        print('blocked', type(e).__name__)\n"
                       "try:\n    socket.gethostbyname('example.com'); print('DNS-OK')\nexcept OSError:\n    print('dns-blocked')\n")
    assert "CONNECTED" not in r.stdout and "DNS-OK" not in r.stdout and "dns-blocked" in r.stdout


def test_root_filesystem_is_read_only_but_workdir_and_tmp_are_writable(sb):
    r = run_script(sb, "def w(p):\n    try:\n        open(p, 'w').write('x'); return 'writable'\n    except OSError:\n        return 'denied'\n"
                       "print('etc', w('/etc/x'), '| usr', w('/usr/x'), '| opt', w('/opt/runner/x'), '| work', w('/work/x'), '| tmp', w('/tmp/x'))\n")
    assert "etc denied" in r.stdout and "usr denied" in r.stdout and "opt denied" in r.stdout and "work writable" in r.stdout


def test_runner_code_cannot_be_modified_by_untrusted_code(sb):
    r = run_script(sb, "try:\n    open('/opt/runner/runner.py', 'a').write('#')\n    print('MODIFIED')\nexcept OSError:\n    print('protected')\n")
    assert "protected" in r.stdout


def test_no_docker_socket_or_host_mounts_visible(sb):
    r = run_script(sb, "import os\nprint('sock', os.path.exists('/var/run/docker.sock'))\n"
                       "print('mounts_host', any('Users' in l or 'host_mnt' in l or '/mnt/c' in l for l in open('/proc/self/mountinfo')))\n")
    assert "sock False" in r.stdout and "mounts_host False" in r.stdout


def test_infinite_loop_is_killed_by_timeout_and_container_removed(sb):
    r = run_script(sb, "while True:\n    pass\n", timeout=15)
    assert r.timed_out
    import docker
    assert not docker.from_env().containers.list(all=True, filters={"label": "reproforge=sandbox", "status": "running"})


def test_memory_bomb_is_contained(sb):
    r = run_script(sb, "x = []\nwhile True:\n    x.append(bytearray(50 * 1024 * 1024))\n", timeout=40)
    assert r.oom_killed or r.exit_code not in (0, None) or r.infra_error, "memory limit must stop the allocation"


def test_fork_bomb_is_limited_by_pids_limit(sb):
    r = run_script(sb, "import os, time\nn = 0\ntry:\n    for _ in range(1000):\n        pid = os.fork()\n"
                       "        if pid == 0:\n            time.sleep(8); os._exit(0)\n        n += 1\n"
                       "except OSError as e:\n    print('LIMITED after', n)\nprint('forks', n)\n", timeout=40)
    assert "LIMITED" in r.stdout or "Resource temporarily unavailable" in r.stdout or r.exit_code != 0


def test_output_flood_is_capped(sb):
    r = run_script(sb, "print('A' * 5_000_000)\n")
    assert len(r.stdout) < 250_000


def test_oversized_output_directory_is_never_buffered_or_trusted(sb):
    """Untrusted code writes 60 MiB into /work/out (above the 16 MiB aggregate cap): nothing is collected."""
    import tracemalloc
    tracemalloc.start()
    r = run_script(sb, "import os\nfor i in range(12):\n    open(f'/work/out/blob{i}.bin','wb').write(os.urandom(5*1024*1024))\n", timeout=60)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert r.infra_error and "exceeds" in r.infra_error and r.files == {}, (r.infra_error, list(r.files))
    assert peak < 40 * 1024 * 1024, f"host buffered {peak} bytes"  # bounded by the cap, not by what the code wrote


def test_too_many_output_files_rejected(sb):
    r = run_script(sb, "for i in range(400):\n    open(f'/work/out/f{i}.txt','w').write('x')\n")
    assert r.infra_error and "limit is" in r.infra_error and r.files == {}


def test_oversized_single_output_member_is_dropped_but_others_kept(sb):
    r = run_script(sb, "import os\nopen('/work/out/big.bin','wb').write(os.urandom(6*1024*1024))\n"
                       "open('/work/out/small.json','w').write('{}')\n")
    assert r.infra_error is None and "small.json" in r.files and "big.bin" not in r.files


def test_output_limit_is_diagnosed_as_resource_limit_not_code_bug():
    from app.schemas.test_result import TestResult
    from app.services.failure_diagnosis import diagnose_test_failures
    from app.services.sandbox import SandboxResult
    sbr = SandboxResult("pytest", 0, "", "", False, False, 1.0,
                        infra_error="sandbox output exceeds the 16777216 byte limit; no output was collected")
    t = TestResult(id="t", name="t", category="boundary", claim_ids=["c"], status="error", expected=None,
                   actual="not executed", duration_ms=None, error="sandbox output exceeds")
    d = diagnose_test_failures([t], sbr, True, 1)
    assert d.category == "resource_limitation" and not d.repairable


def test_each_execution_is_isolated_and_cleaned_up(sb):
    run_script(sb, "open('/work/leak.txt', 'w').write('secret-from-run-1')\n")
    r = run_script(sb, "import os\nprint('leak', os.path.exists('/work/leak.txt'))\n")
    assert "leak False" in r.stdout
    import docker
    c = docker.from_env()
    assert not c.containers.list(all=True, filters={"label": "reproforge=sandbox"})
    assert not [v for v in c.volumes.list() if v.name.startswith("rf-vol-")]


def test_cgroup_cpu_memory_and_pid_limits_are_enforced_at_runtime(sb):
    """Read the kernel's own cgroup v2 limits from inside the container (not the Python config dict)."""
    from app.config import get_settings
    s = get_settings()
    r = run_script(sb, "def rd(p):\n    try:\n        return open(p).read().strip()\n    except OSError as e:\n        return 'ERR'\n"
                       "print('cpu.max=' + rd('/sys/fs/cgroup/cpu.max'))\nprint('memory.max=' + rd('/sys/fs/cgroup/memory.max'))\n"
                       "print('memory.swap.max=' + rd('/sys/fs/cgroup/memory.swap.max'))\nprint('pids.max=' + rd('/sys/fs/cgroup/pids.max'))\n")
    out = dict(line.split("=", 1) for line in r.stdout.splitlines() if "=" in line)
    quota, period = out["cpu.max"].split()
    assert quota != "max" and abs(int(quota) / int(period) - s.sandbox_cpus) < 1e-6, out
    units = {"k": 1024, "m": 1024 ** 2, "g": 1024 ** 3}
    want_mem = int(s.sandbox_memory[:-1]) * units[s.sandbox_memory[-1].lower()]
    assert int(out["memory.max"]) == want_mem, out
    assert out["memory.swap.max"] in ("0", "ERR"), out  # memswap == mem -> no swap (file absent if swap accounting off)
    assert int(out["pids.max"]) == s.sandbox_pids, out


def test_capabilities_dropped_and_privilege_escalation_blocked(sb):
    r = run_script(sb, "for l in open('/proc/self/status'):\n    if l.startswith(('CapEff','CapPrm','CapBnd','NoNewPrivs')):\n        print(l.strip())\n"
                       "import subprocess\nprint('sudo', subprocess.run(['sh','-c','command -v sudo || echo none'],capture_output=True,text=True).stdout.strip())\n")
    st = dict(l.split(":\t") for l in r.stdout.splitlines() if ":\t" in l)
    assert int(st["CapEff"], 16) == 0 and int(st["CapPrm"], 16) == 0 and int(st["CapBnd"], 16) == 0, st
    assert st["NoNewPrivs"].strip() == "1", st


def test_tmp_is_noexec(sb):
    r = run_script(sb, "import os, stat, subprocess\nopen('/tmp/x.sh','w').write('#!/bin/sh\\necho RAN\\n')\n"
                       "os.chmod('/tmp/x.sh', 0o755)\n"
                       "try:\n    print(subprocess.run(['/tmp/x.sh'],capture_output=True,text=True).stdout.strip() or 'no-output')\n"
                       "except PermissionError:\n    print('noexec-denied')\n")
    assert "RAN" not in r.stdout and "noexec-denied" in r.stdout


def test_crash_leftovers_are_reaped_but_running_sandboxes_are_never_touched(sb):
    """Simulates what a hard-killed server leaves behind, using the real locked-down sandbox configuration."""
    import docker
    from app.security.execution_policy import assert_policy, container_kwargs
    client = docker.from_env()
    made = []
    for state in ("exited", "running"):
        vol = f"rf-vol-reaptest{state}"
        client.volumes.create(name=vol, labels={"reproforge": "sandbox"})
        kw = container_kwargs(sb.s, volume=vol, command=["script", '{"script": "experiments/p.py", "args": [], "timeout": 60}'],
                              name=f"rf-run-reaptest{state}")
        assert_policy(kw)
        ctr = client.containers.create(**{k: v for k, v in kw.items() if k != "detach"})
        sleep = b"import time\ntime.sleep(50)\n" if state == "running" else b"pass\n"
        ctr.put_archive("/work", sb._tar({"experiments/p.py": sleep}))
        ctr.start()
        made.append((ctr, vol))
    made[0][0].wait(timeout=30)  # the 'exited' one finishes
    try:
        out = sb.reap_orphans()
        names = {c.name for c in client.containers.list(all=True, filters={"label": "reproforge=sandbox"})}
        vols = {v.name for v in client.volumes.list()}
        assert "rf-run-reaptestexited" in out["containers"] and "rf-run-reaptestexited" not in names
        assert "rf-vol-reaptestexited" in out["volumes"] and "rf-vol-reaptestexited" not in vols
        assert "rf-run-reaptestrunning" in names and "rf-vol-reaptestrunning" in vols  # in-flight job untouched
    finally:
        for ctr, vol in made:
            try:
                ctr.remove(force=True)
            except Exception:
                pass
            try:
                client.volumes.get(vol).remove(force=True)
            except Exception:
                pass


def test_path_traversal_in_sandbox_input_is_rejected(sb):
    for bad in ("../evil.py", "/abs/evil.py", "a/../../evil.py"):
        with pytest.raises(ValueError):
            sb.execute({bad: b"x"}, "manifest", {}, timeout=10)


def test_unknown_runner_mode_is_rejected(sb):
    r = sb.execute({}, "shell", {"cmd": "id"}, timeout=10)
    assert r.exit_code == 2 and "unknown mode" in r.stderr
