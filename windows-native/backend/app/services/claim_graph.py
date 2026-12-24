"""Scientific claim graph: claim -> source page / equation -> component -> file -> test -> experiment -> verdict."""
from __future__ import annotations

from ..schemas.claim import Graph, GraphEdge, GraphNode


def build_graph(understanding: dict, claims: list[dict], tests: list[dict], experiments: list[dict],
                assumptions: list[dict], files: list[str]) -> Graph:
    nodes: dict[str, GraphNode] = {}
    edges: dict[str, GraphEdge] = {}

    def node(id_: str, type_: str, label: str, **data):
        nodes.setdefault(id_, GraphNode(id=id_, type=type_, label=label[:120], data=data))

    def edge(s: str, t: str, rel: str):
        if s in nodes and t in nodes:
            eid = f"{s}--{rel}-->{t}"
            edges.setdefault(eid, GraphEdge(id=eid, source=s, target=t, relationship=rel))

    for eq in understanding.get("equations", []):
        node(eq["id"], "equation", eq["text"], page=eq["source_page"], description=eq.get("description"), sympy=eq.get("sympy_repr"))
        node(f"page-{eq['source_page']}", "source", f"Page {eq['source_page']}")
        edge(eq["id"], f"page-{eq['source_page']}", "appears_on")
    for comp in understanding.get("components", []):
        node(comp["id"], "component", comp["name"], file=comp["file"], signature=comp["signature"])
        for eid in comp.get("equation_ids", []):
            edge(eid, comp["id"], "implemented_by")
        if comp["file"] in files:
            node(f"file:{comp['file']}", "file", comp["file"])
            edge(comp["id"], f"file:{comp['file']}", "realized_in")
    for c in claims:
        node(c["id"], "claim", c["statement"], page=c["source_page"], excerpt=c["source_excerpt"])
        node(f"page-{c['source_page']}", "source", f"Page {c['source_page']}")
        edge(c["id"], f"page-{c['source_page']}", "quoted_from")
        for eid in c.get("equation_ids", []):
            edge(c["id"], eid, "formalized_by")
        for p in c.get("implementation_paths", []):
            node(f"file:{p}", "file", p)
            edge(c["id"], f"file:{p}", "implemented_in")
        vid = f"verdict:{c['id']}"
        node(vid, "verdict", c["verdict"], verdict=c["verdict"], explanation=c.get("explanation"))
        edge(c["id"], vid, "concluded_as")
    for t in tests:
        node(t["id"], "test", t["name"], status=t["status"], category=t["category"])
        for cid in t["claim_ids"]:
            edge(cid, t["id"], "verified_by")
            edge(t["id"], f"verdict:{cid}", "evidence_for")
    for e in experiments:
        node(e["id"], "experiment", e["hypothesis"], status=e["status"], comparison_valid=e.get("comparison_valid"))
        for cid in (e.get("configuration") or {}).get("claim_ids", []):
            edge(cid, e["id"], "investigated_by")
            edge(e["id"], f"verdict:{cid}", "evidence_for")
    for a in assumptions:
        node(a["id"], "assumption", a["description"], risk=a["risk_level"], status=a["status"])
        for xid in a.get("experiment_ids", []):
            edge(a["id"], xid, "investigated_by")
    return Graph(nodes=list(nodes.values()), edges=list(edges.values()))
