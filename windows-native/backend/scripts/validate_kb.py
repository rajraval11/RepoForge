"""Run each KB algorithm's tests against its correct and faulty sources inside the sandbox."""
import sys
import xml.etree.ElementTree as ET

from app.agents.reference_kb import SPECS
from app.services.sandbox import DockerSandbox


def summarize(files):
    root = ET.fromstring(files["junit.xml"])
    out = []
    for tc in root.iter("testcase"):
        st = "passed"
        msg = ""
        for ch in tc:
            if ch.tag in ("failure", "error", "skipped"):
                st, msg = ch.tag, (ch.get("message") or "")[:120]
        out.append((tc.get("name"), st, msg))
    return out


sb = DockerSandbox()
only = sys.argv[1:] or list(SPECS)
for aid in only:
    spec = SPECS[aid]
    for label, src in (("correct", spec["sources_correct"]), ("faulty", spec["sources_faulty"])):
        files = {p: c.encode() for p, c in {**src, **spec["tests"]}.items()}
        r = sb.execute(files, "pytest", {"paths": ["tests"]}, timeout=90)
        if "junit.xml" not in r.files:
            print(aid, label, "NO JUNIT", r.stdout[-500:], r.stderr[-500:], r.infra_error)
            continue
        res = summarize(r.files)
        bad = [x for x in res if x[1] not in ("passed",)]
        print(f"{aid:12s} {label:8s} total={len(res)} not_passed={len(bad)} dur={r.duration_s}s")
        for n, s, m in bad:
            print("    ", s, n, m)
