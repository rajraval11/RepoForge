"""Assembles the reproduction package (ZIP) from persisted evidence."""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from ..database.repositories import RecordRepo
from ..database.session import session_scope
from ..security.path_validation import normalize_relative_path
from . import version_manager as vm
from .report_generator import build_report, render_html

PACKAGE_NAME = "reproduction_package.zip"


def package_path(run_id: str) -> Path:
    return vm.run_dir(run_id) / PACKAGE_NAME


def build_package(run_id: str, logs: str, *, final_state: tuple[str, dict | None] | None = None) -> Path:
    report = build_report(run_id, final_state=final_state)
    with session_scope() as db:
        rr = RecordRepo(db)
        data = {"claims.json": rr.list(run_id, "claim"), "tests.json": rr.list(run_id, "test"),
                "experiments.json": rr.list(run_id, "experiment"), "assumptions.json": rr.list(run_id, "assumption"),
                "diagnoses.json": rr.list(run_id, "diagnosis"), "test_runs.json": rr.list(run_id, "test_run"),
                "repairs.json": rr.list(run_id, "repair"), "llm_calls.json": rr.list(run_id, "llm_call"), "test_reviews.json": rr.list(run_id, "test_review"), "graph.json": rr.get(run_id, "graph", "graph"),
                "source_references.json": rr.get(run_id, "extraction", "extraction"),
                "mutation.json": rr.get(run_id, "mutation", "mutation"),
                "environment.json": rr.get(run_id, "environment", "environment")}
    files = vm.latest_files(run_id)
    versions = vm.all_versions(run_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, fv in files.items():
            z.writestr(normalize_relative_path(path), fv.content)
        for name, obj in data.items():
            z.writestr(f"results/{name}", json.dumps(obj, indent=2, default=str))
        z.writestr("results/file_versions.json", json.dumps(versions, indent=2))
        z.writestr("results/frozen_tests.json", json.dumps(vm.frozen_test_report(run_id), indent=2))
        z.writestr("logs/execution.log", logs)
        z.writestr("report/report.json", report.model_dump_json(indent=2))
        z.writestr("report/report.html", render_html(report))
        env = data["environment.json"] or {}
        pk = (env.get("sandbox") or {}).get("packages") or {}
        z.writestr("environment/requirements.lock.txt", "\n".join(f"{k}=={v}" for k, v in pk.items() if v) + "\n")
        z.writestr("REPRODUCE.md", "# Reproduce\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(report.reproduction_instructions, 1))
                   + "\n\n## Scientific limitations\n\n" + "\n".join(f"- {l}" for l in report.limitations) + "\n")
    path = package_path(run_id)
    tmp = path.with_suffix(".zip.tmp")
    tmp.write_bytes(buf.getvalue())
    tmp.replace(path)
    return path
