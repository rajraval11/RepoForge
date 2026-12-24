"""P1 dataset validation: upload limits match what the sandbox accepts; content is structurally validated without pickle."""
import io
import json
import struct
import zipfile
from types import SimpleNamespace

import numpy as np
import pytest

from app.config import get_settings
from app.security.upload_validation import DatasetInvalid, dataset_sandbox_name, validate_dataset_bytes

from ..conftest import requires_docker

LIMIT, DECOMP = 1_000_000, 4_000_000


def npy(arr) -> bytes:
    b = io.BytesIO()
    np.save(b, arr, allow_pickle=False)
    return b.getvalue()


def npz(**arrays) -> bytes:
    b = io.BytesIO()
    np.savez(b, **arrays)
    return b.getvalue()


def check(data, ext):
    return validate_dataset_bytes(data, ext, limit=LIMIT, decompressed_limit=DECOMP)


# ---- limits are consistent with the sandbox ----------------------------------------------------------------------------
def test_enforced_dataset_limit_leaves_room_for_code_inside_the_sandbox_limit():
    s = get_settings()
    assert s.dataset_limit_bytes + s.sandbox_code_reserve_bytes <= s.sandbox_max_upload_bytes
    assert s.dataset_limit_bytes > 0 and s.sandbox_max_upload_bytes == 5 * 1024 * 1024  # sandbox limit NOT widened


def test_limit_never_exceeds_sandbox_capacity_even_if_configured_larger(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "max_dataset_bytes", 50 * 1024 * 1024)
    assert s.dataset_limit_bytes == s.sandbox_max_upload_bytes - s.sandbox_code_reserve_bytes


def test_oversized_dataset_rejected_at_upload_with_clear_error(client, project):
    s = get_settings()
    big = b"a,b\n" + b"1,2\n" * (s.dataset_limit_bytes // 4 + 1)
    assert len(big) > s.dataset_limit_bytes
    r = client.post(f"/api/v1/projects/{project['id']}/dataset", files={"file": ("big.csv", big, "text/csv")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "DATASET_TOO_LARGE"
    d = r.json()["error"]["details"]
    assert d["limit_bytes"] == s.dataset_limit_bytes and d["sandbox_input_limit_bytes"] == s.sandbox_max_upload_bytes


def test_the_previously_accepted_5_6_mb_csv_is_now_rejected_early(client, project):
    data = b"x,y\n" + (b"1.0,2.0\n" * 700_000)  # ~5.6 MB: used to return 201 and then fail inside the sandbox
    r = client.post(f"/api/v1/projects/{project['id']}/dataset", files={"file": ("d.csv", data, "text/csv")})
    assert r.status_code == 413 and r.json()["error"]["code"] == "DATASET_TOO_LARGE"


def test_dataset_exactly_at_the_limit_is_accepted(client, project):
    s = get_settings()
    header = b"v\n"
    body = b"1\n" * ((s.dataset_limit_bytes - len(header)) // 2)
    data = header + body
    assert len(data) <= s.dataset_limit_bytes
    r = client.post(f"/api/v1/projects/{project['id']}/dataset", files={"file": ("edge.csv", data, "text/csv")})
    assert r.status_code == 201, r.text


# ---- NPY -----------------------------------------------------------------------------------------------------------
def test_valid_npy_accepted():
    assert check(npy(np.arange(12.0).reshape(3, 4)), ".npy") == {"format": "npy", "shape": [3, 4], "dtype": "float64"}


@pytest.mark.parametrize("data,why", [
    (b"\x93NUMPY", "magic only (the confirmed bug)"),
    (b"\x93NUMPY\x01\x00", "magic + version, no header"),
    (npy(np.arange(10.0))[:-8], "truncated payload"),
    (npy(np.arange(10.0)) + b"\x00" * 8, "trailing bytes"),
    (b"NOTNUMPY" + b"\x00" * 64, "wrong magic"),
    (npy(np.zeros((0, 3))), "empty array"),
])
def test_malformed_npy_rejected(data, why):
    with pytest.raises(DatasetInvalid):
        check(data, ".npy")


def test_object_npy_rejected_without_unpickling(monkeypatch):
    import pickle
    called = []
    monkeypatch.setattr(pickle, "loads", lambda *a, **k: called.append(1))
    b = io.BytesIO()
    np.save(b, np.array([{"a": 1}], dtype=object), allow_pickle=True)
    with pytest.raises(DatasetInvalid, match="object"):
        check(b.getvalue(), ".npy")
    assert not called


def test_npy_header_lying_about_shape_rejected():
    good = npy(np.arange(4.0))
    forged = good.replace(b"(4,)", b"(9,)")  # header claims 9 elements, payload holds 4
    with pytest.raises(DatasetInvalid, match="requires"):
        check(forged, ".npy")


# ---- NPZ -----------------------------------------------------------------------------------------------------------
def test_valid_npz_accepted():
    out = check(npz(x=np.arange(4), y=np.ones((2, 2))), ".npz")
    assert out["format"] == "npz" and set(out["arrays"]) == {"x", "y"}


def _zip(members: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in members.items():
            z.writestr(n, d)
    return b.getvalue()


@pytest.mark.parametrize("members", [
    {"evil.py": b"import os"},
    {"../x.npy": npy(np.arange(3))},
    {"sub/x.npy": npy(np.arange(3))},
    {"x.npy": b"\x93NUMPY"},            # magic-only member
    {},                                  # empty archive
])
def test_malformed_npz_rejected(members):
    with pytest.raises(DatasetInvalid):
        check(_zip(members), ".npz")


def test_npz_zip_bomb_rejected():
    bomb = _zip({"x.npy": npy(np.zeros(DECOMP // 8 + 1024))})  # compresses to a few KB
    assert len(bomb) < LIMIT
    with pytest.raises(DatasetInvalid, match="decompress"):
        check(bomb, ".npz")


def test_npz_with_object_member_rejected():
    b = io.BytesIO()
    np.savez(b, x=np.array([None, 1], dtype=object))
    with pytest.raises(DatasetInvalid, match="object"):
        check(b.getvalue(), ".npz")


def test_corrupt_npz_rejected():
    with pytest.raises(DatasetInvalid):
        check(b"PK\x03\x04garbage", ".npz")


# ---- CSV / JSON ----------------------------------------------------------------------------------------------------
def test_valid_csv_and_json_accepted():
    assert check(b"\xef\xbb\xbfa,b\n1,2\n3,4\n", ".csv") == {"format": "csv", "columns": 2, "rows": 2}
    assert check(b'{"x":[1,2,3]}', ".json")["top_level"] == "dict"
    assert check(b"[1,2]", ".json")["length"] == 2


@pytest.mark.parametrize("data", [b"a,b\n", b"a,b\n1,2\n3\n", b",b\n1,2\n", b"\xff\xfe\x00a", b"a,b\n1,\x002\n",
                                  b'a,"b\n1,2\n'])
def test_malformed_csv_rejected(data):
    with pytest.raises(DatasetInvalid):
        check(data, ".csv")


@pytest.mark.parametrize("data", [b"{bad", b"{}", b"[]", b"42", b'"s"', b'{"x": NaN}', b"[Infinity]", b"[" * 100000 + b"]" * 100000])
def test_malformed_json_rejected(data):
    with pytest.raises(DatasetInvalid):
        check(data, ".json")


@pytest.mark.parametrize("raw,ext", [(b"\x93NUMPY", "d.npy"), (b"a,b\n1\n", "d.csv"), (b'{"x": NaN}', "d.json")])
def test_api_returns_structured_invalid_dataset_errors(client, project, raw, ext):
    mime = {"npy": "application/octet-stream", "csv": "text/csv", "json": "application/json"}[ext.split(".")[1]]
    r = client.post(f"/api/v1/projects/{project['id']}/dataset", files={"file": (ext, raw, mime)})
    assert r.status_code == 415
    err = r.json()["error"]
    assert err["code"] == "INVALID_DATASET" and err["details"]["format"] == ext.split(".")[1] and err["details"]["reason"]


def test_sandbox_name_always_satisfies_the_sandbox_path_policy():
    from app.security.path_validation import normalize_relative_path
    for n in ("data.csv", "-x.csv", "a" * 250 + ".csv", "weird__name.npz"):
        normalize_relative_path("data/" + dataset_sandbox_name(n))


# ---- the dataset actually reaches the sandbox (real Docker) -----------------------------------------------------------
@requires_docker
def test_uploaded_dataset_reaches_the_sandbox_and_is_read_by_an_experiment(client, project):
    from app.database.repositories import RunRepo
    from app.database.session import session_scope
    from app.orchestration.graph import RunExecutor
    from app.schemas.experiment import ExperimentSpec
    from app.services import version_manager as vm
    from app.services.experiment_runner import run_experiment
    from app.services.sandbox import DockerSandbox

    pid = project["id"]
    csv_bytes = b"x\n" + b"".join(f"{v}\n".encode() for v in (1.0, 2.0, 3.0, 6.0))
    r = client.post(f"/api/v1/projects/{pid}/dataset", files={"file": ("measurements.csv", csv_bytes, "text/csv")})
    assert r.status_code == 201
    with session_scope() as db:
        rid = RunRepo(db).create(pid, {"max_runtime_seconds": 60, "max_repair_iterations": 0, "max_experiments": 1,
                                       "max_tokens": 1000}).id
    script = ("import csv, json, sys\n"
              "vals = [float(r['x']) for r in csv.DictReader(open('data/measurements.csv'))]\n"
              "json.dump({'rows': [{'value': 1, 'seed': 0, 'metrics': {'mean_x': sum(vals) / len(vals), 'n': len(vals)}}]},"
              " open(sys.argv[2], 'w'))\n")
    vm.save_file(rid, "experiments/read_data.py", script, role="experiment", author="test", reason="dataset probe")
    files = RunExecutor._dataset_files(SimpleNamespace(project_id=pid))  # the exact production loader
    assert list(files) == ["data/measurements.csv"]
    spec = ExperimentSpec(id="exp-data", hypothesis="dataset is visible", script="experiments/read_data.py", varied={"p": [1]},
                          primary_metric="mean_x", seeds=[0], reported_metrics={"mean_x": 3.0}, comparison_valid=True,
                          tolerance=0.01)
    e = run_experiment(rid, spec, DockerSandbox(), 60, files)
    assert e.status == "completed", e.conclusion
    assert e.metrics["overall_mean"] == 3.0 and e.metrics["comparison"]["status"] == "consistent"
