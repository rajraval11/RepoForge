from benchmarks.common import evaluate_with_reference
from benchmarks.seeded_bugs import BUGS, apply_bug, correct_sources
from app.services.sandbox import DockerSandbox

sb = DockerSandbox()
for algo in BUGS:
    ok = evaluate_with_reference(sb, algo, correct_sources(algo))
    print(f"{algo}: correct impl -> {ok['passed']}/{ok['total']} executable={ok['executable']} failed={ok['failed_tests']}")
    for bid, desc, _ in BUGS[algo][1]:
        r = evaluate_with_reference(sb, algo, apply_bug(algo, bid))
        print(f"   bug {bid:28s} ref {r['passed']}/{r['total']} failed={r['failed_tests']}")
