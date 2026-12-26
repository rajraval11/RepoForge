import pytest

from app.config import get_settings
from app.security.execution_policy import assert_policy, container_kwargs, scan_source
from app.security.path_validation import UnsafePathError, normalize_relative_path, safe_join, sanitize_filename
from app.services.equation_parser import parse_equation


@pytest.mark.parametrize("bad", ["../x.py", "/etc/passwd", "a/../../b.py", "C:\\win\\x.py", "a\\b.py", "a/./b.py", "",
                                 "x\x00.py", "a b.py", "reproduction/.hidden.py", "evil.exe", "a" * 300 + ".py", "~/x.py"])
def test_unsafe_paths_rejected(bad):
    with pytest.raises(UnsafePathError):
        normalize_relative_path(bad)


def test_safe_paths_accepted(tmp_path):
    assert normalize_relative_path("reproduction/adam.py") == "reproduction/adam.py"
    assert safe_join(tmp_path, "tests/test_a.py").is_relative_to(tmp_path.resolve())


def test_safe_join_blocks_symlink_escape(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    base = tmp_path / "base"
    base.mkdir()
    try:
        (base / "link").symlink_to(outside, target_is_directory=True)
    except OSError:
        # Windows without the symlink privilege: a directory junction is the same escape and needs no privilege.
        import os
        import subprocess
        if os.name != "nt":
            pytest.skip("symlinks not permitted on this system")
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(base / "link"), str(outside)], capture_output=True)
        if made.returncode != 0:
            pytest.skip("neither symlinks nor directory junctions could be created")
    assert (base / "link").resolve() == outside.resolve()  # the link really points outside the base directory
    with pytest.raises(UnsafePathError):
        safe_join(base, "link/secret.txt")


def test_sanitize_filename():
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("my paper (v2).pdf") == "my_paper__v2_.pdf"


def test_container_policy_accepts_default_and_rejects_weakened():
    kw = container_kwargs(get_settings(), volume="rf-vol-x", command=["pytest", "{}"], name="n")
    assert_policy(kw)
    for key, bad in [("network_mode", "bridge"), ("user", "root"), ("privileged", True), ("cap_drop", []), ("read_only", False),
                     ("mem_limit", None), ("pids_limit", 0), ("pids_limit", -1), ("nano_cpus", -1),
                     ("memswap_limit", -1), ("security_opt", []), ("volumes", {"/var/run/docker.sock": {"bind": "/x"}}),
                     ("volumes", {"C:\\Users\\me": {"bind": "/work"}}), ("environment", {"GEMINI_API_KEY": "x"})]:
        with pytest.raises(PermissionError):
            assert_policy({**kw, key: bad})


def test_policy_has_all_required_hardening():
    kw = container_kwargs(get_settings(), volume="v", command=[], name="n")
    assert kw["network_mode"] == "none" and kw["read_only"] and kw["cap_drop"] == ["ALL"]
    assert kw["user"] == "10001:10001" and kw["pids_limit"] and kw["mem_limit"] and kw["nano_cpus"]
    assert "no-new-privileges:true" in kw["security_opt"] and kw["memswap_limit"] == kw["mem_limit"]
    assert "docker.sock" not in str(kw["volumes"])


def test_static_scan_flags_dangerous_code():
    src = "import socket, subprocess\nimport numpy as np\nos.system('x')\neval('1')\nre.compile('a')\n"
    msgs = " ".join(f.message for f in scan_source(src))
    assert "socket" in msgs and "subprocess" in msgs and "system" in msgs and "eval" in msgs
    assert "compile" not in msgs  # re.compile is fine


def test_equation_parser_rejects_code_injection():
    assert parse_equation("x = __import__('os').system('id')") is None
    assert parse_equation("y = open(z)") is None
    assert parse_equation("a = exec(1)") is None
    assert parse_equation("m_t = beta1 * m_{t-1} + (1 - beta1) * g_t") is not None
