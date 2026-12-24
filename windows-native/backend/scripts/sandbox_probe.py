"""Smoke-test the sandbox isolation guarantees (requires Docker + built image)."""
from app.services.sandbox import DockerSandbox

PROBE = b'''
import os, socket, pytest
def test_nonroot(): assert os.getuid() == 10001
def test_no_network():
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 53), timeout=2)
def test_rootfs_readonly():
    with pytest.raises(OSError):
        open("/etc/pwn", "w")
def test_no_host_env(): assert "GEMINI_API_KEY" not in os.environ
def test_math(): assert 1 + 1 == 2
'''

if __name__ == "__main__":
    sb = DockerSandbox()
    print("check:", sb.check())
    r = sb.execute({"tests/test_probe.py": PROBE}, "pytest", {"paths": ["tests"]}, timeout=60)
    print("exit", r.exit_code, "timed_out", r.timed_out, "infra", r.infra_error, "dur", r.duration_s, list(r.files))
    print(r.stdout[-800:])
    print(sb.environment_manifest())
