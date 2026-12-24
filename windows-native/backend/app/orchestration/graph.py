"""Native Python orchestrator: persistent, budgeted, cancellable, resumable reproduction workflow."""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial

from ..agents.experimentation import ExperimentationAgent
from ..agents.implementation import ImplementationAgent
from ..agents.reference_kb import UnsupportedPaper
from ..agents.understanding import UnderstandingAgent
from ..agents.verification import VerificationAgent
from ..config import Settings, get_settings
from ..database.repositories import RecordRepo, RunRepo, ProjectRepo
from ..database.session import session_scope, utcnow_iso
from ..schemas.agent_io import ImplementationPlan
from ..schemas.experiment import Experiment, ExperimentSpec
from ..schemas.test_result import TestSpec
from ..security.execution_policy import scan_source
from ..security.path_validation import normalize_relative_path
from ..services import assumption_registry as areg
from ..services import sandbox_env as senv
from ..services import code_generator as cg
from ..services import version_manager as vm
from ..services.artifact_manager import build_package
from ..services.claim_graph import build_graph
from ..services.event_manager import emit
from ..services.experiment_runner import run_experiment
from ..services.failure_diagnosis import APPROVED_PACKAGES, diagnose_discrepancy, diagnose_test_failures
from ..services.llm_client import BudgetExceeded, LLMClient, LLMError, QuotaExhausted, make_llm
from ..services.pdf_parser import parse_pdf
from ..services.sandbox import DockerSandbox, SandboxUnavailable
from ..services.test_runner import run_tests
from ..utils.storage import dataset_dir, paper_path
from . import transitions as T
from .budgets import Budget, BudgetExhausted, RunCancelled, add_usage, guard, load_usage, remaining_seconds, set_usage
from . import checkpoints
from .state import RunState

log = logging.getLogger(__name__)

# node -> (stage, progress after completion, check_budget)
NODE_META = {
    "extract_paper": ("extracting", 0.08, True), "construct_requirements": ("extracting", 0.18, True),
    "generate_tests": ("planning", 0.28, True), "plan_implementation": ("planning", 0.34, True),
    "generate_code": ("implementing", 0.44, True), "run_tests": ("testing", 0.55, True),
    "evaluate_tests": ("testing", 0.58, True), "investigate_env": ("debugging", 0.6, True),
    "diagnose_repair": ("debugging", 0.62, True), "amend_tests": ("debugging", 0.6, True), "review_tests": ("debugging", 0.61, True), "run_experiments": ("experimenting", 0.78, True),
    "assess_results": ("experimenting", 0.84, True), "verify": ("verifying", 0.92, False),
    "report": ("reporting", 1.0, False),
}


DEFAULT_CONFTEST = '''from hypothesis import settings, HealthCheck
settings.register_profile("repro", derandomize=True, max_examples=50, deadline=None,
                          suppress_health_check=list(HealthCheck))
settings.load_profile("repro")
'''


class RunFailure(Exception):
    def __init__(self, code: str, message: str, details: dict | None = None):
        super().__init__(message)
        self.code, self.message, self.details = code, message, details


class RunExecutor:
    def __init__(self, run_id: str, settings: Settings | None = None, llm: LLMClient | None = None,
                 sandbox: DockerSandbox | None = None):
        self.run_id = run_id
        self.s = settings or get_settings()
        with session_scope() as db:
            run = RunRepo(db).get(run_id)
            self.project_id = run.project_id
            self.budget = Budget.from_config(run.config)
            self.objective = run.config.get("objective")
            used = (run.usage or {}).get("tokens", 0) or 0
        self._last_tokens = 0
        self.llm = llm or make_llm(self.s, on_usage=self._on_usage)
        if llm is not None:
            self.llm.on_usage = self._on_usage
        # tokens already consumed by earlier executions of this run (resume) count against the same budget
        self.llm.token_budget = max(0, self.budget.max_tokens - used)
        self.llm.on_call = self._on_call
        self._call_n = 0
        self.sandbox = sandbox or DockerSandbox(self.s)
        self.und_agent, self.impl_agent = UnderstandingAgent(self.llm), ImplementationAgent(self.llm)
        self.ver_agent, self.exp_agent = VerificationAgent(self.llm, self.s.llm_explanations), ExperimentationAgent(self.llm)
        self._stage: str | None = None
        self._paper = None

    # ------------------------------------------------------------------ plumbing
    def _on_usage(self, u) -> None:
        delta = u.total - self._last_tokens
        self._last_tokens = u.total
        add_usage(self.run_id, tokens=delta, llm_calls=1)

    def _on_call(self, rec: dict) -> None:
        """Persist per-attempt LLM telemetry (task, latency, tokens, errors). Keys are scrubbed upstream."""
        with session_scope() as db:
            n = len(RecordRepo(db).list(self.run_id, "llm_call")) + 1
            RecordRepo(db).put(self.run_id, "llm_call", f"call-{n:04d}", {**rec, "stage": self._stage, "timestamp": utcnow_iso()})
        if not rec.get("ok"):
            self.log(f"LLM call '{rec.get('task')}' attempt {rec.get('attempt')} failed: {rec.get('error')}")
        toks = (rec.get("prompt_tokens") or 0) + (rec.get("output_tokens") or 0)
        add_usage(self.run_id, llm_latency_seconds=rec.get("latency_s") or 0.0, llm_errors=0 if rec.get("ok") else 1,
                  **{f"tokens_{rec.get('agent')}": toks}, cache_hits=1 if rec.get("cache_hit") else 0,
                  tokens_saved_by_cache=(rec.get("saved_prompt_tokens") or 0) + (rec.get("saved_output_tokens") or 0))

    def log(self, msg: str, payload: dict | None = None, stage: str | None = None) -> None:
        line = f"{datetime.now(timezone.utc).isoformat(timespec='seconds')} [{stage or self._stage}] {msg}\n"
        p = vm.run_dir(self.run_id) / "execution.log"
        with p.open("a", encoding="utf-8") as f:
            f.write(line)
        emit(self.run_id, "log", msg, stage=stage or self._stage, payload=payload)

    def _set_stage(self, stage: str) -> None:
        if stage != self._stage:
            self._stage = stage
            with session_scope() as db:
                r = RunRepo(db)
                r.update(r.get(self.run_id), stage=stage)
            emit(self.run_id, "stage_changed", f"Stage: {stage}", stage=stage)

    def _progress(self, p: float) -> None:
        with session_scope() as db:
            r = RunRepo(db)
            run = r.get(self.run_id)
            r.update(run, progress=max(run.progress or 0, p))

    def _rr(self):
        return session_scope()

    def _put(self, kind: str, key: str, data: dict) -> None:
        with session_scope() as db:
            RecordRepo(db).put(self.run_id, kind, key, data)

    def _list(self, kind: str) -> list[dict]:
        with session_scope() as db:
            return RecordRepo(db).list(self.run_id, kind)

    def _get(self, kind: str, key: str) -> dict | None:
        with session_scope() as db:
            return RecordRepo(db).get(self.run_id, kind, key)

    def _replace(self, kind: str, items: list[tuple[str, dict]]) -> None:
        with session_scope() as db:
            rr = RecordRepo(db)
            rr.clear(self.run_id, kind)
            for k, d in items:
                rr.put(self.run_id, kind, k, d)

    def _understanding(self) -> dict:
        u = self._get("extraction", "extraction")
        if not u:
            raise RunFailure("NO_EXTRACTION", "requirements were not extracted")
        u = dict(u)
        u["claims"] = self._list("claim") or u["claims"]
        return u

    def _paper_parsed(self):
        if self._paper is None:
            self._paper = parse_pdf(paper_path(self.project_id).read_bytes())
        return self._paper

    def _dataset_files(self) -> dict[str, bytes]:
        d = dataset_dir(self.project_id)
        out = {}
        for f in d.iterdir():
            if f.is_file():
                out[f"data/{f.name}"] = f.read_bytes()
        return out

    def _timeout(self, cap: int | None = None) -> int:
        rem = remaining_seconds(self.run_id, self.budget)
        if rem < 8:
            raise BudgetExhausted(f"runtime budget of {self.budget.max_runtime_seconds}s exhausted")
        return int(min(cap or self.s.sandbox_exec_timeout, self.s.sandbox_exec_timeout, rem))

    def _step(self, name, fn):
        stage, prog, check_budget = NODE_META[name]

        def inner(state: RunState) -> dict:
            try:
                guard(self.run_id, self.budget, check_budget=check_budget)
            except BudgetExhausted as e:
                self.log(f"Stopping early: {e.what}")
                return {"terminate_reason": e.what} if not state.get("terminate_reason") else {}
            self._set_stage(stage)
            t0 = time.time()
            try:
                out = fn(state) or {}
            except (BudgetExhausted, BudgetExceeded) as e:
                what = getattr(e, "what", str(e))
                self.log(f"Budget exhausted: {what}")
                out = {"terminate_reason": what}
            except UnsupportedPaper as e:
                self.log(f"Unsupported by the offline provider: {e}")
                out = {"terminate_reason": f"unsupported: {e}"}
            finally:
                add_usage(self.run_id, elapsed_seconds=round(time.time() - t0, 3))
            self._progress(prog)
            return out

        return inner

    # ------------------------------------------------------------------ nodes
    def n_extract_paper(self, state: RunState) -> dict:
        paper = self._paper_parsed()
        self._put("paper", "paper", {"sha256": paper.sha256, "page_count": paper.page_count, "title": paper.title,
                                     "pages": [{"page": p.number, "text": p.text, "tables": p.tables} for p in paper.pages],
                                     "injection_warnings": paper.injection_warnings})
        self.log(f"Parsed PDF: {paper.page_count} pages, sha256={paper.sha256[:12]}")
        if paper.injection_warnings:
            self.log(f"{len(paper.injection_warnings)} embedded-instruction warning(s) recorded; paper text treated as data only")
        return {}

    def n_construct_requirements(self, state: RunState) -> dict:
        paper = self._paper_parsed()
        u = self.und_agent.run(paper, paper_path(self.project_id).read_bytes(), self.objective)
        d = u.model_dump(mode="json")
        self._put("extraction", "extraction", d)
        self._replace("claim", [(c["id"], c) for c in d["claims"]])
        assumptions = areg.register(d["missing_details"])
        self._replace("assumption", [(a.id, a.model_dump()) for a in assumptions])
        set_usage(self.run_id, model=self.llm.model, provider=self.llm.provider)
        cs = self.und_agent.last_context
        if cs:
            self.log(f"Paper context sent to the understanding agent: {cs.chars_selected} of {cs.chars_full} characters "
                     f"({cs.ratio:.0%}); pages {cs.pages_kept}")
            set_usage(self.run_id, paper_chars_full=cs.chars_full, paper_chars_sent=cs.chars_selected)
        self.log(f"Extracted {len(d['claims'])} grounded claims, {len(d['equations'])} equations, "
                 f"{len(d['missing_details'])} missing details (algorithm: {d['algorithm_id']})")
        emit(self.run_id, "artifact_created", "Structured requirements extracted", stage="extracting",
             payload={"kind": "extraction", "claims": len(d["claims"])})
        if not d["algorithm_id"] and not d["components"]:
            return {"terminate_reason": "unsupported: no implementable component could be identified in this paper"}
        if not d["claims"]:
            return {"terminate_reason": "no source-grounded claims could be extracted"}
        return {}

    def _sandbox_libraries(self) -> tuple[dict[str, str], set[str]]:
        """Exact libraries in the sandbox image (probed once per process), shared verbatim with the verification agent."""
        if getattr(self, "_libs", None) is None:
            manifest, err = None, None
            try:
                manifest = self.sandbox.environment_manifest()
            except Exception as e:  # Docker down or a test double without the probe: fall back to the pinned image list
                err = type(e).__name__
            installed, py, source = senv.libraries(manifest)
            self._libs = (installed, senv.importable(installed))
            self.ver_agent.sandbox_note = senv.prompt_block(installed, py)
            if manifest:
                self._put("environment", "environment", {"sandbox": manifest})
            self._sandbox_lib_info = {"installed": installed, "python": py, "source": source, "probe_error": err}
        return self._libs

    def n_generate_tests(self, state: RunState) -> dict:
        u = self._understanding()
        installed, allowed = self._sandbox_libraries()
        self.log(f"Sandbox libraries given to the verification agent ({self._sandbox_lib_info['source']}): "
                 f"{', '.join(f'{k} {v}' for k, v in installed.items())}")
        bundle, warns = self.ver_agent.generate_tests(u)
        for w in warns:
            self.log(w)
        # tests/conftest.py is framework-owned: two live runs (aeb167f79d92, be5b978478a1) lost every test to a model-written
        # profile with a non-existent Hypothesis keyword. No model conftest ever defined fixtures, so nothing is lost.
        files = [f for f in bundle.files if f.path.replace("\\", "/").lstrip("./") != "tests/conftest.py"]
        if len(files) != len(bundle.files):
            self.log("Model-supplied tests/conftest.py discarded; the framework's deterministic Hypothesis profile is used")
        # Pre-freeze checks: unparseable files, and imports of libraries absent from the sandbox (live runs 526e52919cbc,
        # 1e0a5a17e6a2, 15b45e5f2772, 1a272ac21a1f: torch tests in a torch-free image, so no assertion ran).
        problems: dict[str, str] = {}
        for f in files:
            if not f.path.endswith(".py"):
                continue
            syn = [x.message for x in scan_source(f.content, filename=f.path) if x.message.startswith("syntax error")]
            if syn:
                problems[f.path] = f"static policy scan: {syn[0]}"
                continue
            missing = senv.unavailable_imports(f.content, allowed)
            if missing:
                problems[f.path] = (f"imports {missing}, which are NOT installed in the sandbox (installed: "
                                    f"{', '.join(installed)}); rewrite those checks with NumPy/SciPy")
        correction = None
        if problems:  # ONE bounded correction, before anything is frozen or any implementation exists
            originals = {f.path: f.content for f in files if f.path in problems}
            names = [s.name for s in bundle.specs if s.file in problems]
            fixed, why = self.ver_agent.fix_tests(originals, [f"{p}: {m}" for p, m in problems.items()], names)
            files = [cg.SourceFile(path=f.path, content=fixed[f.path], rationale=f"pre-freeze correction: {why[:200]}")
                     if f.path in fixed else f for f in files]
            correction = {"files": sorted(problems), "errors": problems, "note": why[:300],
                          "original_sha256": {p: hashlib.sha256(c.encode()).hexdigest() for p, c in originals.items()},
                          "corrected": sorted(fixed)}
        rep = cg.save_bundle(self.run_id, files, author="verification", reason="independent tests derived from paper",
                             allowed_roles={"test"}, freeze_tests=True)
        for r in rep.rejected:
            self.log(f"test file rejected: {r['path']}: {r['reason']}")
        saved = {s["path"] for s in rep.saved}
        if correction is not None:
            latest = vm.latest_files(self.run_id)
            residual = {p: senv.unavailable_imports(latest[p].content, allowed) for p in correction["files"] if p in latest}
            correction.update({"fixed": sorted(p for p in correction["corrected"] if p in saved),
                               "still_rejected": [r for r in rep.rejected if r["path"] in problems],
                               "still_unavailable_imports": {p: m for p, m in residual.items() if m}})
            key = "syntax" if any(m.startswith("static policy scan") for m in problems.values()) else "dependency"
            self._put("test_generation_fix", key, correction)
            self.log(f"Pre-freeze test correction ({key}): fixed {correction['fixed']}; still rejected "
                     f"{[r['path'] for r in correction['still_rejected']] or 'none'}; still importing unavailable libraries "
                     f"{correction['still_unavailable_imports'] or 'none'}")
        if "tests/conftest.py" not in vm.latest_files(self.run_id):
            vm.save_file(self.run_id, "tests/conftest.py", DEFAULT_CONFTEST, role="test", author="system",
                         reason="framework-owned deterministic Hypothesis profile", frozen=True)
        specs = [s for s in bundle.specs if s.file in saved]
        if not specs:
            return {"terminate_reason": "no valid independent tests could be generated"}
        self._replace("test_spec", [(s.id, s.model_dump()) for s in specs])
        frozen = vm.frozen_test_report(self.run_id)["frozen_files"]
        self.log(f"Generated and FROZE {len(specs)} independent tests in {len(frozen)} file(s) before any implementation exists")
        emit(self.run_id, "artifact_created", "Independent tests generated and frozen", stage="planning",
             payload={"kind": "tests", "count": len(specs), "frozen_sha256": frozen})
        return {}

    def n_plan_implementation(self, state: RunState) -> dict:
        u = self._understanding()
        plan = self.impl_agent.plan(u)
        self._put("plan", "plan", plan.model_dump())
        self.log(f"Implementation plan: {plan.summary}")
        return {}

    def n_generate_code(self, state: RunState) -> dict:
        u = self._understanding()
        plan = ImplementationPlan(**self._get("plan", "plan"))
        bundle = self.impl_agent.generate(u, plan)
        if bundle.notes:
            self.log(bundle.notes)
            set_usage(self.run_id, fault_injection=("fault injection" in bundle.notes))
        rep = cg.save_bundle(self.run_id, bundle.files, author="implementation", reason="initial implementation",
                             allowed_roles={"source", "doc"})
        for r in rep.rejected:
            self.log(f"generated file rejected: {r['path']}: {r['reason']}")
        saved = {s["path"] for s in rep.saved}
        if "reproduction/__init__.py" not in vm.latest_files(self.run_id):
            vm.save_file(self.run_id, "reproduction/__init__.py", "", role="source", author="system", reason="package marker")
        missing = [c["file"] for c in u["components"] if c["file"] not in saved]
        if missing:
            return {"terminate_reason": f"implementation did not produce required files: {missing}"}
        for s in rep.saved:
            emit(self.run_id, "artifact_created", f"Generated {s['path']} v{s['version']}", stage="implementing",
                 payload={"kind": "source", "path": s["path"], "version": s["version"]})
        self.log(f"Generated {len(rep.saved)} source file(s)")
        self._link_claims()
        return {}

    def _link_claims(self) -> None:
        u = self._understanding()
        files = set(vm.latest_files(self.run_id))
        for c in u["claims"]:
            paths = sorted({comp["file"] for comp in u["components"]
                            if set(comp["equation_ids"]) & set(c["equation_ids"]) and comp["file"] in files})
            if not paths and len(u["components"]) == 1 and u["components"][0]["file"] in files:
                paths = [u["components"][0]["file"]]
            c["implementation_paths"] = paths
            self._put("claim", c["id"], c)

    def n_run_tests(self, state: RunState) -> dict:
        specs = [TestSpec(**s) for s in self._list("test_spec")]
        self.log(f"Executing {len(specs)} independent tests in the isolated sandbox")
        out = run_tests(self.run_id, specs, self.sandbox, self._timeout())
        self._replace("test", [(t.id, t.model_dump()) for t in out.results])
        with open(vm.run_dir(self.run_id) / "execution.log", "a", encoding="utf-8") as f:
            f.write(f"--- pytest output (attempt {state.get('repair_iter', 0) + 1}) ---\n{out.log}\n")
        for t in out.results:
            emit(self.run_id, "test_completed", f"{t.name}: {t.status}", stage="testing",
                 payload={"id": t.id, "name": t.name, "status": t.status, "category": t.category})
        # Keep all diagnosis inputs durable across cancellation between testing and evaluation.
        sb = out.sandbox
        self._put("test_context", "latest", {
            "collection_error": out.collection_error,
            "stdout": sb.stdout[-20000:], "stderr": sb.stderr[-4000:], "exit_code": sb.exit_code,
            "timed_out": sb.timed_out, "oom_killed": sb.oom_killed, "duration_s": sb.duration_s,
            "infra_error": sb.infra_error})
        self._last_test_outcome = out
        passed = sum(t.status == "passed" for t in out.results)
        failed = sum(t.status in ("failed", "error") for t in out.results)
        attempt = len(self._list("test_run")) + 1
        versions = {p: v.version for p, v in vm.latest_files(self.run_id).items() if v.role == "source"}
        self._put("test_run", f"run-{attempt:02d}", {
            "attempt": attempt, "timestamp": utcnow_iso(), "passed": passed, "failed": failed,
            "skipped": len(out.results) - passed - failed, "failing_tests": [t.name for t in out.results if t.status in ("failed", "error")],
            "source_versions": versions, "duration_s": out.sandbox.duration_s})
        self.log(f"Tests finished: {passed} passed, {failed} failed/error, {len(out.results) - passed - failed} skipped")
        green = failed == 0 and passed > 0 and not out.collection_error
        return {"tests_green": green, "module_skips": out.module_skips or []}

    def n_evaluate_tests(self, state: RunState) -> dict:
        if state.get("tests_green"):
            return {"diagnosis": None}
        out = getattr(self, "_last_test_outcome", None)
        from ..schemas.test_result import TestResult
        tests = [TestResult(**t) for t in self._list("test")]
        if out is None:  # resumed process: rebuild a minimal sandbox result from the persisted log
            from ..services.sandbox import SandboxResult
            context = self._get("test_context", "latest") or {}
            coll = context.pop("collection_error", any(t.actual and "not executed" in t.actual for t in tests))
            out_sb = SandboxResult("pytest", **context) if context else SandboxResult("pytest", 1, "", "", False, False, 0.0)
        else:
            out_sb, coll = out.sandbox, out.collection_error
        d = diagnose_test_failures(tests, out_sb, coll, attempt=max(1, len(self._list("test_run"))),
                                   module_skips=state.get("module_skips") or getattr(out, "module_skips", None))
        self._put("diagnosis", d.id, d.to_dict())
        self.log(f"Diagnosis [{d.category}]: {d.summary}")
        dd = d.to_dict()
        runs = self._list("test_run")
        reviewed = set(state.get("reviewed_tests") or [])
        persists = (len(runs) >= 2 and runs[-1]["failing_tests"] and runs[-1]["failing_tests"] == runs[-2]["failing_tests"]
                    and not set(runs[-1]["failing_tests"]) <= reviewed)
        if persists and d.category == "incorrect_implementation" and state.get("repair_iter", 0) >= 1 \
                and state.get("amendments_done", 0) < T.MAX_TEST_AMENDMENTS:
            dd["recommendation"] = "review_tests"  # same tests still fail after a code repair: ask the verifier whether the test is valid
            self.log("The same tests still fail after a repair; requesting independent review of the tests")
        upd: dict = {"diagnosis": dd}
        if dd["recommendation"] == "review_tests":
            return upd
        if d.category in ("resource_limitation", "dependency_or_environment_failure") and not d.repairable:
            upd["blocked_by_environment"] = True
        can_repair = d.repairable and state.get("repair_iter", 0) < self.budget.max_repair_iterations
        if d.category == "test_defect":
            if state.get("amendments_done", 0) >= T.MAX_TEST_AMENDMENTS:
                upd["terminate_reason"] = f"test defect unresolved after {T.MAX_TEST_AMENDMENTS} recorded amendment(s)"
                upd["blocked_by_environment"] = True  # claims become 'inconclusive', never 'contradicted'
        elif d.recommendation == "investigate_environment" and not state.get("env_checked"):
            pass
        elif not can_repair:
            upd["terminate_reason"] = (f"repair budget of {self.budget.max_repair_iterations} iteration(s) exhausted"
                                       if d.repairable else f"unrepairable failure: {d.category}")
        return upd

    def n_investigate_env(self, state: RunState) -> dict:
        manifest = self.sandbox.environment_manifest()
        self._put("environment", "environment", {"sandbox": manifest})
        d = state.get("diagnosis") or {}
        mods = (d.get("extra") or {}).get("unapproved_modules", [])
        self.log(f"Environment investigation: sandbox image has {sorted(k for k, v in manifest['packages'].items() if v)}; "
                 f"generated code requested unapproved module(s) {mods}. Packages cannot be installed at run time.")
        return {"env_checked": True}

    def n_diagnose_repair(self, state: RunState) -> dict:
        n = state.get("repair_iter", 0) + 1
        u = self._understanding()
        current = {p: v.content for p, v in vm.latest_files(self.run_id).items() if v.role == "source"}
        failures = [t for t in self._list("test") if t["status"] in ("failed", "error")]
        d = state.get("diagnosis") or {"category": "incorrect_implementation", "summary": "tests failed"}
        decision = self.impl_agent.repair(u, current, failures, d, n)
        names = [f["name"] for f in failures]
        if decision.test_suspect and not set(names) <= set(state.get("reviewed_tests") or []) \
                and state.get("amendments_done", 0) < T.MAX_TEST_AMENDMENTS:
            add_usage(self.run_id, repair_iterations=1)
            self._put("repair", f"repair-{n}", {"iteration": n, "root_cause": decision.root_cause, "diagnosis": d.get("category"),
                                                "files": [], "notes": f"implementation agent suspects the test, not the code: {decision.test_suspect_reason[:300]}"})
            self.log(f"Repair {n}: implementation agent believes the failing test over-specifies the claim; requesting independent review")
            return {"repair_iter": n, "test_review_pending": True, "suspect_reason": decision.test_suspect_reason[:500]}
        drift = [f"{f.path}: {p}" for f in decision.files if f.path in current
                 for p in cg.interface_drift(current[f.path], f.content)]
        if drift:  # test-tuning guard: a repair may fix behaviour, never move defaults/interfaces to satisfy a test
            add_usage(self.run_id, repair_iterations=1)
            self._put("repair", f"repair-{n}", {"iteration": n, "root_cause": decision.root_cause, "diagnosis": d.get("category"),
                                                "files": [], "rejected": True,
                                                "notes": "REJECTED by the test-tuning guard: " + "; ".join(drift)[:600]})
            self.log(f"Repair {n} rejected: it would change the public interface/defaults to satisfy a test ({'; '.join(drift)[:200]})")
            reason = "the repair tried to change defaults/interface to satisfy this test: " + "; ".join(drift)[:400]
            if not set(names) <= set(state.get("reviewed_tests") or []) and state.get("amendments_done", 0) < T.MAX_TEST_AMENDMENTS:
                return {"repair_iter": n, "test_review_pending": True, "suspect_reason": reason}
            return {"repair_iter": n, "terminate_reason": f"repair {n} rejected by the test-tuning guard"}
        rep = cg.save_bundle(self.run_id, decision.files, author="implementation", reason=f"repair {n}: {decision.root_cause}",
                             allowed_roles={"source"})
        for r in rep.rejected:
            self.log(f"repair file rejected: {r['path']}: {r['reason']}")
        add_usage(self.run_id, repair_iterations=1)
        changed = [s for s in rep.saved if s["changed"]]
        self._put("repair", f"repair-{n}", {"iteration": n, "root_cause": decision.root_cause, "diagnosis": d.get("category"),
                                            "files": changed, "notes": decision.notes})
        for s in changed:
            emit(self.run_id, "artifact_created", f"Repaired {s['path']} -> v{s['version']}", stage="debugging",
                 payload={"kind": "source", "path": s["path"], "version": s["version"], "repair_iteration": n})
        self.log(f"Repair {n}/{self.budget.max_repair_iterations}: {decision.root_cause}")
        upd: dict = {"repair_iter": n}
        if not changed:
            # The implementation agent returned the code unchanged: it judges the implementation correct. Let the
            # independent verifier adjudicate the failing test once before giving up (regression: live bench run
            # run-...adam C ended partial on a test that failed reference-correct code).
            if not set(names) <= set(state.get("reviewed_tests") or []) and state.get("amendments_done", 0) < T.MAX_TEST_AMENDMENTS:
                self.log(f"Repair {n} left the code unchanged; requesting independent review of the failing test(s)")
                return {**upd, "test_review_pending": True,
                        "suspect_reason": "the implementation agent returned the code unchanged, judging that it already "
                                          f"meets the requirements: {decision.root_cause[:300]}"}
            upd["terminate_reason"] = f"repair {n} produced no code change"
        return upd

    def n_amend_tests(self, state: RunState) -> dict:
        """Repair a defect in the frozen test files. Allowed only with a recorded, substantive justification."""
        d = state.get("diagnosis") or {}
        files = (d.get("extra") or {}).get("test_files") or []
        latest = vm.latest_files(self.run_id)
        if files == "__all__":  # whole-suite defect (e.g. every test gated on an unavailable library)
            files = [p for p, v in latest.items() if v.role == "test" and p != "tests/conftest.py"]
        self._sandbox_libraries()  # the fixer must know the exact installed libraries (also after a resume)
        n = state.get("amendments_done", 0) + 1
        if "tests/conftest.py" in files:  # harness defect: restore the framework profile deterministically (no LLM)
            cur = latest.get("tests/conftest.py")
            if cur is None or cur.content != DEFAULT_CONFTEST:
                just = (f"Test harness defect (diagnosis {d.get('id')}): {'; '.join(d.get('evidence', [])[:2])}. "
                        "Restored the framework-owned deterministic Hypothesis profile; no test assertion changed.")
                vm.amend_test(self.run_id, "tests/conftest.py", DEFAULT_CONFTEST, justification=just[:900], author="system")
                self.log("Restored the framework-owned tests/conftest.py (recorded amendment)")
                return {"amendments_done": n}
            files = [p for p in files if p != "tests/conftest.py"]
        current = {p: latest[p].content for p in files if p in latest}
        required = [s["name"] for s in self._list("test_spec") if s["file"] in current]
        changed, justification = (self.ver_agent.fix_tests(current, d.get("evidence", []), required) if current
                                  else ({}, "the framework conftest is already in place; the harness failure is unexplained"))
        if not changed:
            self.log(f"Test amendment {n} produced no valid change: {justification}")
            return {"amendments_done": n, "blocked_by_environment": True,
                    "terminate_reason": f"test defect could not be repaired: {justification[:150]}"}
        for path, content in changed.items():
            just = f"Test defect (diagnosis {d.get('id')}): {'; '.join(d.get('evidence', [])[:2])}. {justification}"
            info = vm.amend_test(self.run_id, path, content, justification=just[:900], author="verification")
            emit(self.run_id, "artifact_created", f"Amended frozen test {path} -> v{info['version']} (recorded)", stage="debugging",
                 payload={"kind": "test_amendment", "path": path, "version": info["version"]})
        self.log(f"Amended {len(changed)} frozen test file(s) with recorded justification (amendment {n}/{T.MAX_TEST_AMENDMENTS})")
        return {"amendments_done": n}

    def n_review_tests(self, state: RunState) -> dict:
        """Independent adjudication of a persistently failing / suspect test by the verification agent (sees no implementation)."""
        tests = self._list("test")
        failing = [t for t in tests if t["status"] in ("failed", "error")]
        latest = vm.latest_files(self.run_id)
        names = [t["name"] for t in failing]
        files = {p: v.content for p, v in latest.items() if v.role == "test" and p != "tests/conftest.py"}
        required = [s["name"] for s in self._list("test_spec")]
        self._sandbox_libraries()
        valid, reason, changed = self.ver_agent.review_failing_test(files, failing, self._understanding()["claims"],
                                                                    state.get("suspect_reason", ""), required)
        reviewed = list(dict.fromkeys((state.get("reviewed_tests") or []) + names))
        self._put("test_review", f"review-{len(self._list('test_review')) + 1}",
                  {"tests": names, "test_valid": valid, "reason": reason, "amended": bool(changed) and not valid,
                   "timestamp": utcnow_iso()})
        upd: dict = {"test_review_pending": False, "reviewed_tests": reviewed, "review_amended": False, "suspect_reason": ""}
        if valid:
            self.log(f"Independent review: failing test(s) {names} faithfully encode the claim; the implementation must change. {reason[:200]}")
            return upd
        if not changed:
            self.log(reason)
            return {**upd, "terminate_reason": reason, "blocked_by_environment": True}
        for path, content in changed.items():
            just = f"REVIEWED after implementation failure ({', '.join(names)}): {reason}"
            info = vm.amend_test(self.run_id, path, content, justification=just[:900], author="verification")
            emit(self.run_id, "artifact_created", f"Amended frozen test {path} -> v{info['version']} after independent review", stage="debugging",
                 payload={"kind": "test_amendment", "path": path, "version": info["version"], "reviewed": True})
        self.log(f"Independent review: test(s) {names} over-specify the claim; amended with recorded justification: {reason[:200]}")
        upd.update({"amendments_done": state.get("amendments_done", 0) + 1, "review_amended": True})
        return upd

    def n_run_experiments(self, state: RunState) -> dict:
        u = self._understanding()
        if not state.get("experiments_designed"):
            manifest = self.sandbox.environment_manifest()
            self._put("environment", "environment", {"sandbox": manifest})
            if self.budget.max_experiments == 0:
                self.log("Experiments disabled by budget (max_experiments=0)")
                return {"experiments_designed": True, "pending_experiments": []}
            assumptions = [areg.Assumption(**a) for a in self._list("assumption")]
            plan = self.exp_agent.design(u, assumptions, bool(self._dataset_files()))
            rep = cg.save_bundle(self.run_id, plan.scripts, author="experimentation", reason="pre-registered experiment harness",
                                 allowed_roles={"experiment"})
            for r in rep.rejected:
                self.log(f"experiment script rejected: {r['path']}: {r['reason']}")
            have = set(vm.latest_files(self.run_id))
            specs = [s for s in plan.specs if s.script in have]
            specs = self.exp_agent.prioritise(specs, assumptions)
            self._replace("experiment_spec", [(s.id, s.model_dump()) for s in specs])
            self.log("Pre-registered %d experiment design(s) before running any: %s" % (len(specs), [s.id for s in specs]))
            return {"experiments_designed": True, "pending_experiments": [s.id for s in specs]}
        pending = list(state.get("pending_experiments") or [])
        sid = pending.pop(0)
        spec = ExperimentSpec(**self._get("experiment_spec", sid))
        self.log(f"Running experiment {spec.id}: {spec.hypothesis}")
        exp = run_experiment(self.run_id, spec, self.sandbox, self._timeout(), self._dataset_files())
        if exp.status == "failed" and "timeout" not in (exp.conclusion or ""):
            # Agent 4 diagnosis: a crashed script gets exactly one evidence-driven repair attempt (recorded as a new file version)
            cur = vm.get_content(self.run_id, spec.script)
            new, cause = self.exp_agent.repair_script(spec.script, cur or "", exp.logs or "", spec)
            if new:
                cgr = cg.save_bundle(self.run_id, [cg.SourceFile(path=spec.script, content=new, rationale=f"experiment repair: {cause}")],
                                     author="experimentation", reason="experiment script repair", allowed_roles={"experiment"})
                if cgr.saved:
                    self._put("repair", f"exp-repair-{spec.id}", {"iteration": 1, "root_cause": cause, "diagnosis": "experiment_script_error",
                                                                 "files": cgr.saved, "notes": f"experiment {spec.id} crashed; one repair attempt"})
                    self.log(f"Experiment {spec.id} crashed; repaired script ({cause[:120]}); re-running once")
                    exp = run_experiment(self.run_id, spec, self.sandbox, self._timeout(), self._dataset_files())
        self._put("experiment", exp.id, exp.model_dump())
        add_usage(self.run_id, experiments_run=1)
        emit(self.run_id, "experiment_completed", f"{exp.id}: {exp.status}", stage="experimenting",
             payload={"id": exp.id, "status": exp.status, "conclusion": exp.conclusion})
        self.log(f"Experiment {exp.id} {exp.status}: {exp.conclusion}")
        return {"experiments_done": state.get("experiments_done", 0) + 1, "pending_experiments": pending}

    def n_assess_results(self, state: RunState) -> dict:
        exps = self._list("experiment")
        done_ids = {e["id"] for e in exps}
        skipped_budget = False
        for sid in state.get("pending_experiments") or []:  # honest record of designs that did not run
            spec = ExperimentSpec(**self._get("experiment_spec", sid))
            if sid not in done_ids:
                skipped_budget = True
                e = Experiment(id=spec.id, hypothesis=spec.hypothesis,
                               configuration={"varied": spec.varied, "controlled": spec.controlled, "seeds": spec.seeds,
                                              "assumption_id": spec.assumption_id, "claim_ids": spec.claim_ids,
                                              "primary_metric": spec.primary_metric},
                               dataset=spec.dataset, seed=None, status="skipped", metrics=None,
                               reported_metrics=spec.reported_metrics, comparison_valid=spec.comparison_valid,
                               runtime_seconds=None, logs=None,
                               conclusion=f"not run: experiment budget ({self.budget.max_experiments}) exhausted before this design")
                self._put("experiment", e.id, e.model_dump())
        u = self._understanding()
        covered = {m for e in exps for m in (e.get("reported_metrics") or {})}
        for rr_ in u["reported_results"]:  # reported results with no comparable protocol are reported, not hidden
            if rr_["metric"] in covered:
                continue
            eid = f"exp-reported-{rr_['id']}"
            e = Experiment(id=eid, hypothesis=f"Reproduce the reported {rr_['metric']} = {rr_['value']} ({rr_['context']})",
                           configuration={"claim_ids": [], "seeds": [], "reason": "protocol not reproducible"},
                           dataset=", ".join(u["datasets"]) or None, seed=None, status="skipped", metrics=None,
                           reported_metrics={rr_["metric"]: rr_["value"]}, comparison_valid=False, runtime_seconds=None,
                           logs=None, conclusion="not compared: the paper's dataset/training protocol is unavailable or out of scope "
                                                 "for this CPU-bound component-level reproduction")
            self._put("experiment", e.id, e.model_dump())
        exps = self._list("experiment")
        material = {(e.get("configuration") or {}).get("assumption_id") for e in exps
                    if (e.get("metrics") or {}).get("sensitivity") == "material"}
        for e in exps:
            d = diagnose_discrepancy(e, bool(material - {None}))
            if d:
                self._put("diagnosis", d.id, d.to_dict())
                self.log(f"Diagnosis [{d.category}]: {d.summary}")
        set_usage(self.run_id, experiments_skipped_for_budget=skipped_budget)
        return {}

    def n_verify(self, state: RunState) -> dict:
        ext = self._get("extraction", "extraction")
        if not ext:
            self.log("No extracted requirements; nothing to verify")
            return {}
        tests = self._list("test")
        if state.get("tests_green") and remaining_seconds(self.run_id, self.budget) > 40 and not state.get("terminate_reason"):
            try:
                self.log("Mutation testing the frozen test-suite (sample of code mutants)")
                res = self.sandbox.execute(vm.sandbox_payload(self.run_id, {"source", "test"}), "mutation",
                                           {"source_dir": "reproduction", "tests": ["tests"], "max_mutants": 12,
                                            "per_mutant_timeout": 25, "seed": 0}, timeout=self._timeout(120))
                if res.extra.get("mutants") is not None:
                    self._put("mutation", "mutation", {"mutants": res.extra["mutants"], "mutation_score": res.extra.get("mutation_score"),
                                                       "total_candidates": res.extra.get("total_candidates")})
                    sc = res.extra.get("mutation_score")
                    self.log(f"Mutation score: {sc:.0%} ({sum(m['status'] == 'killed' for m in res.extra['mutants'])}/{len(res.extra['mutants'])} killed)")
            except (SandboxUnavailable, BudgetExhausted) as e:
                self.log(f"Mutation testing skipped: {e}")
        mutation = self._get("mutation", "mutation")
        if any(v.role == "source" for v in vm.latest_files(self.run_id).values()):
            self._link_claims()
        claims = self._list("claim")
        exps = self._list("experiment")
        invalid = VerificationAgent.invalidated_tests(self._list("test_review"), self._list("test_amendment"), tests)
        if invalid:
            self.log(f"Excluded from verdicts as invalid tests (judged defective by independent review and not replaced by a "
                     f"confirmed-valid version; their claims become inconclusive): {sorted(invalid)}")
        claims = VerificationAgent.compute_verdicts(claims, tests, exps, bool(state.get("blocked_by_environment")), invalid)
        weak = VerificationAgent.weak_test_notes(mutation, tests)
        expl = self.ver_agent.explain(claims, weak, tests, exps)
        out_claims = []
        for c in claims:
            c["explanation"] = expl.get(c["id"])
            out_claims.append(c)
            self._put("claim", c["id"], c)
        a = areg.apply_experiments([areg.Assumption(**x) for x in self._list("assumption")], exps,
                                   bool((load_usage(self.run_id)).get("experiments_skipped_for_budget")))
        self._replace("assumption", [(x.id, x.model_dump()) for x in a])
        g = build_graph(ext, out_claims, tests, exps, [x.model_dump() for x in a], list(vm.latest_files(self.run_id)))
        self._put("graph", "graph", g.model_dump())
        counts = {}
        for c in out_claims:
            counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
        self.log(f"Verdicts from executed evidence: {counts}")
        return {}

    def n_report(self, state: RunState) -> dict:
        tests = self._list("test")
        exps = self._list("experiment")
        green = bool(state.get("tests_green"))
        completed_exps = [e for e in exps if e["status"] == "completed"]
        reason = state.get("terminate_reason")
        if reason or not green:
            status = "partial"
            msg = reason or "independent tests did not all pass"
            error = {"code": "PARTIAL", "message": msg, "details": {"diagnosis": (state.get("diagnosis") or {}).get("category")}}
        elif not completed_exps and self.budget.max_experiments > 0:
            status, msg = "partial", "no experiment completed successfully"
            error = {"code": "PARTIAL", "message": msg, "details": None}
        else:
            status, error = "completed", None
        usage = load_usage(self.run_id)
        summary = {"tests_passed": sum(t["status"] == "passed" for t in tests), "tests_total": len(tests),
                   "experiments_completed": len(completed_exps), "repair_iterations": usage.get("repair_iterations", 0)}
        logs = (vm.run_dir(self.run_id) / "execution.log").read_text(encoding="utf-8") if (vm.run_dir(self.run_id) / "execution.log").exists() else ""
        path = build_package(self.run_id, logs, final_state=(status, error))
        with session_scope() as db:
            r = RunRepo(db)
            run = r.get(self.run_id)
            r.update(run, status=status, error=error, summary=summary, finished_at=utcnow_iso(), progress=1.0)
            # Commit the terminal cursor and status together. A crash before commit can retry report.
            if getattr(self, "_cursor", None) is not None:
                self._cursor.next_node = None
                self._cursor.steps += 1
                self._cursor.save(db)
            ProjectRepo(db).touch(ProjectRepo(db).get(run.project_id), status=status)
        emit(self.run_id, "artifact_created", "Reproduction package built", stage="reporting",
             payload={"kind": "package", "bytes": path.stat().st_size})
        self.log(f"Run finished with status '{status}'" + (f": {error['message']}" if error else ""))
        emit(self.run_id, "run_completed", f"Run {status}", stage="reporting", payload={"status": status, "summary": summary})
        return {}

    # ------------------------------------------------------------------ native state machine
    def _routes(self):
        mr = self.budget.max_repair_iterations
        return {
            "extract_paper": T.after_extract,
            "construct_requirements": T.after_requirements,
            "generate_tests": T.after_tests_generated,
            "plan_implementation": T.after_plan,
            "generate_code": T.after_code,
            "run_tests": lambda _: "evaluate_tests",
            "evaluate_tests": partial(T.after_evaluate, max_repairs=mr),
            "investigate_env": partial(T.after_env, max_repairs=mr),
            "diagnose_repair": T.after_repair,
            "amend_tests": T.after_amend,
            "review_tests": partial(T.after_review, max_repairs=mr),
            "run_experiments": partial(T.after_experiment, max_experiments=self.budget.max_experiments),
            "assess_results": lambda _: "verify",
            "verify": lambda _: "report",
            "report": lambda _: None,
        }

    def _drive(self, cursor: checkpoints.Cursor) -> None:
        routes = self._routes()
        if routes.keys() != NODE_META.keys():
            raise RunFailure("WORKFLOW_INVALID", "Workflow stages and routes disagree")
        while cursor.next_node is not None:
            if cursor.steps >= checkpoints.STEP_LIMIT:
                raise RunFailure("STEP_LIMIT", "Workflow transition limit reached")
            name = cursor.next_node
            # name is always validated against NODE_META before any attribute lookup.
            step = self._step(name, getattr(self, "n_" + name))
            delta = step(cursor.state)
            if name == "report":
                return  # n_report published the final cursor with the terminal status
            cursor.state.update(delta)
            if cursor.state.get("terminate_reason") and name != "verify":
                target = "verify"
            else:
                target = routes[name](cursor.state)
            if target not in NODE_META:
                raise RunFailure("WORKFLOW_INVALID", f"Invalid transition from {name}")
            cursor.next_node = target
            cursor.steps += 1
            with session_scope() as db:
                cursor.save(db)

    def execute(self, resume: bool = False) -> str:
        try:
            with session_scope() as db:
                repo = RunRepo(db)
                run = repo.get(self.run_id)
                cursor = checkpoints.Cursor.load(db, self.run_id, self.llm.provider, self.llm.model, NODE_META)
                if cursor is None:
                    if run.started_at:
                        raise checkpoints.CheckpointError("Previously started run has no native checkpoint")
                    state = RunState(run_id=self.run_id, repair_iter=0, experiments_done=0,
                                     tests_green=False, env_checked=False, experiments_designed=False,
                                     pending_experiments=[])
                    cursor = checkpoints.Cursor(state, "extract_paper", self.llm.provider, self.llm.model)
                    cursor.save(db)
                elif not resume:
                    raise checkpoints.CheckpointError("Existing workflow requires resume")
                self._cursor = cursor
                # Never clear a queued cancellation here. Only the resume endpoint clears it.
                repo.update(run, status="running", error=None,
                            started_at=run.started_at or utcnow_iso(), provider=self.llm.provider)
                ProjectRepo(db).touch(ProjectRepo(db).get(run.project_id), status="running")
            emit(self.run_id, "log", f"Run {'resumed' if resume else 'started'} (provider: {self.llm.provider})",
                 stage=self._stage, payload={"next_node": cursor.next_node})
            self._drive(cursor)
            with session_scope() as db:
                return RunRepo(db).get(self.run_id).status
        except checkpoints.CheckpointError as e:
            return self._fail("CHECKPOINT_ERROR", str(e))
        except RunCancelled:
            self._finish("cancelled", None)
            emit(self.run_id, "run_cancelled", "Run cancelled; progress persisted and resumable", stage=self._stage)
            return "cancelled"
        except SandboxUnavailable as e:
            return self._fail("SANDBOX_UNAVAILABLE", str(e))
        except QuotaExhausted as e:
            return self._fail("LLM_QUOTA_EXHAUSTED", str(e)[:300])
        except LLMError as e:
            return self._fail("LLM_ERROR", str(e)[:300])
        except RunFailure as e:
            return self._fail(e.code, e.message, e.details)
        except Exception as e:  # unexpected defect: record it, never hide it
            log.exception("run %s failed", self.run_id)
            return self._fail("INTERNAL_ERROR", f"{type(e).__name__}: {str(e)[:400]}")

    def _finish(self, status: str, error: dict | None) -> None:
        with session_scope() as db:
            r = RunRepo(db)
            run = r.get(self.run_id)
            r.update(run, status=status, error=error, finished_at=utcnow_iso())
            ProjectRepo(db).touch(ProjectRepo(db).get(run.project_id), status=status)

    def _fail(self, code: str, message: str, details: dict | None = None) -> str:
        self._finish("failed", {"code": code, "message": message, "details": details})
        emit(self.run_id, "run_failed", message, stage=self._stage, payload={"code": code})
        return "failed"


class RunManager:
    """Runs orchestrations in background threads inside the API process."""

    def __init__(self, workers: int = 2):
        self.pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="reproforge-run")
        self.active: dict[str, threading.Event] = {}
        self.lock = threading.Lock()

    @staticmethod
    def available() -> bool:
        return checkpoints.available()

    def submit(self, run_id: str, resume: bool = False, **kw) -> None:
        with self.lock:
            if run_id in self.active:
                raise RuntimeError("run already active")
            self.active[run_id] = threading.Event()

        def job():
            try:
                RunExecutor(run_id, **kw).execute(resume=resume)
            except Exception as e:  # e.g. LLM misconfiguration before the graph even starts
                log.exception("run %s could not start", run_id)
                with session_scope() as db:
                    r = RunRepo(db)
                    run = r.get(run_id)
                    r.update(run, status="failed", finished_at=utcnow_iso(),
                             error={"code": "START_FAILED", "message": f"{type(e).__name__}: {str(e)[:300]}", "details": None})
                emit(run_id, "run_failed", f"Run could not start: {type(e).__name__}", payload={"code": "START_FAILED"})
            finally:
                with self.lock:
                    self.active.pop(run_id, None)

        self.pool.submit(job)

    def is_active(self, run_id: str) -> bool:
        with self.lock:
            return run_id in self.active

    def recover_orphans(self) -> int:
        """Runs left 'running' by a crashed process become resumable 'failed' (INTERRUPTED)."""
        n = 0
        with session_scope() as db:
            from sqlalchemy import select
            from ..models import Run
            for r in db.scalars(select(Run).where(Run.status.in_(["running", "queued"]))):
                r.status = "failed"
                ProjectRepo(db).touch(ProjectRepo(db).get(r.project_id), status="failed")
                r.error = {"code": "INTERRUPTED", "message": "server restarted during execution; resume to continue from the last checkpoint", "details": None}
                n += 1
        return n


run_manager = RunManager()
