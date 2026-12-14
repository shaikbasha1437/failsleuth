"""The investigator as a LangGraph StateGraph."""

from __future__ import annotations

from typing import Any, Callable, Optional, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import __version__
from .classify import CLASSES, attribute_all, classify_all
from .drafts import apply_decisions, finalize, normalize_decisions, rule_draft
from .errors import InputError
from .fingerprint import cluster_failures
from .inputs import as_inputs, load_inputs
from .junit import HARD
from .util import is_whole
from .writer import RuleWriter, Writer

DEFAULT_OPTIONS: dict[str, Any] = {
    "fail_on": "any",
    "history_min": 3,
    "review": "none",
    "writer": "rules",
}
FAIL_ON = ("any", "regression", "never")


class InvestigationState(TypedDict, total=False):
    inputs: Any
    options: dict[str, Any]
    decisions: dict[str, Any]
    run: dict[str, Any]
    tests: list[dict[str, Any]]
    context: dict[str, Any]
    warnings: list[str]
    notes: list[str]
    clusters: list[dict[str, Any]]
    drafts: list[dict[str, Any]]
    review: list[dict[str, Any]]
    report: dict[str, Any]


def options_with_defaults(options: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    out = dict(DEFAULT_OPTIONS)
    for key, value in (options or {}).items():
        if value is not None:
            out[key] = value
    if out["fail_on"] not in FAIL_ON:
        raise InputError("fail_on must be any, regression or never")
    if not is_whole(out["history_min"]) or out["history_min"] < 1:
        raise InputError("history_min must be a whole number of at least 1")
    out["history_min"] = int(out["history_min"])
    if out["review"] not in ("none", "interrupt"):
        raise InputError("review must be none or interrupt")
    return out


# ---- nodes -------------------------------------------------------------------------------


def node_load_inputs(state: InvestigationState) -> dict[str, Any]:
    warnings: list[str] = []
    data = load_inputs(state["inputs"], warnings)
    return {
        "run": data["run"],
        "tests": data["tests"],
        "context": data["context"],
        "notes": data["notes"],
        "warnings": warnings,
    }


def node_fingerprint(state: InvestigationState) -> dict[str, Any]:
    return {"clusters": cluster_failures(state["tests"])}


def node_classify(state: InvestigationState) -> dict[str, Any]:
    return {
        "clusters": classify_all(
            state["clusters"], state["tests"], state["context"], state["options"]
        )
    }


def node_attribute(state: InvestigationState) -> dict[str, Any]:
    return {"clusters": attribute_all(state["clusters"], state["context"])}


def make_draft_reports(writer: Writer) -> Callable[[InvestigationState], dict[str, Any]]:
    def node_draft_reports(state: InvestigationState) -> dict[str, Any]:
        by_id = {t["id"]: t for t in state["tests"]}
        drafts = []
        for n, c in enumerate(state["clusters"], 1):
            d = rule_draft(n, c, by_id, state["context"])
            drafts.append(writer.word(c, d))
        return {"drafts": drafts}

    return node_draft_reports


def review_payload(state: InvestigationState, waiting: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "question": "Approve, reject or edit each draft before it is marked ready to file",
        "run": state["run"],
        "pending": [
            {
                "draft": d["id"],
                "kind": d["kind"],
                "cluster": d["cluster"],
                "classification": d["classification"],
                "title": d["title"],
                "severity": d["severity"],
                "owner": d["owner"],
                "tests": len(d["tests"]),
                "reason": d["review_reason"],
            }
            for d in waiting
        ],
    }


def node_human_review(state: InvestigationState) -> dict[str, Any]:
    warnings = list(state["warnings"])
    drafts, log = apply_decisions(
        state["drafts"], state.get("decisions") or {}, "decisions file", warnings
    )
    waiting = [d for d in drafts if d["status"] == "pending"]
    if waiting and state["options"]["review"] == "interrupt":
        answer = interrupt(review_payload(state, waiting))
        drafts, more = apply_decisions(drafts, normalize_decisions(answer), "reviewer", warnings)
        log += more
    return {"drafts": drafts, "review": log, "warnings": warnings}


def node_finalize(state: InvestigationState) -> dict[str, Any]:
    return {"drafts": finalize(state["drafts"])}


def node_report(state: InvestigationState) -> dict[str, Any]:
    return {"report": build_report(state)}


def route_after_fingerprint(state: InvestigationState) -> str:
    return "classify" if state["clusters"] else "report"


def route_after_classify(state: InvestigationState) -> str:
    wanted = any(c["classification"] in ("regression", "test_data") for c in state["clusters"])
    return "attribute" if wanted and state["context"]["commits"] else "draft_reports"


def route_after_drafts(state: InvestigationState) -> str:
    if state.get("decisions") or any(d["status"] == "pending" for d in state["drafts"]):
        return "human_review"
    return "finalize"


def build_graph(writer: Optional[Writer] = None, checkpointer: Any = None) -> Any:
    """Compile the investigation graph. Pass a checkpointer to pause for human review."""
    g = StateGraph(InvestigationState)
    g.add_node("load_inputs", node_load_inputs)
    g.add_node("fingerprint", node_fingerprint)
    g.add_node("classify", node_classify)
    g.add_node("attribute", node_attribute)
    g.add_node("draft_reports", make_draft_reports(writer or RuleWriter()))
    g.add_node("human_review", node_human_review)
    g.add_node("finalize", node_finalize)
    g.add_node("report", node_report)
    g.add_edge(START, "load_inputs")
    g.add_edge("load_inputs", "fingerprint")
    g.add_conditional_edges("fingerprint", route_after_fingerprint, ["classify", "report"])
    g.add_conditional_edges("classify", route_after_classify, ["attribute", "draft_reports"])
    g.add_edge("attribute", "draft_reports")
    g.add_conditional_edges("draft_reports", route_after_drafts, ["human_review", "finalize"])
    g.add_edge("human_review", "finalize")
    g.add_edge("finalize", "report")
    g.add_edge("report", END)
    return g.compile(checkpointer=checkpointer)


def mermaid() -> str:
    return build_graph().get_graph().draw_mermaid()


# ---- report ------------------------------------------------------------------------------


def build_report(state: InvestigationState) -> dict[str, Any]:
    opts = state["options"]
    tests = state["tests"]
    clusters = state.get("clusters") or []
    drafts = state.get("drafts") or []
    count = {s: 0 for s in ("passed", "failed", "error", "skipped", "passed_on_retry")}
    for t in tests:
        count[t["status"]] += 1
    by_class = {k: 0 for k in CLASSES}
    for c in clusters:
        by_class[c["classification"]] += 1
    in_cluster = {t: c["id"] for c in clusters for t in c["tests"]}
    failing = count["failed"] + count["error"]
    pending = sum(1 for d in drafts if d["status"] == "draft")
    if not clusters:
        status = "green"
    elif pending:
        status = "awaiting_review"
    else:
        status = "triaged"
    if opts["fail_on"] == "any":
        fail = failing > 0
    elif opts["fail_on"] == "regression":
        fail = by_class["regression"] > 0
    else:
        fail = False
    summary = {
        "tests": len(tests),
        "passed": count["passed"],
        "failed": count["failed"],
        "errors": count["error"],
        "skipped": count["skipped"],
        "passed_on_retry": count["passed_on_retry"],
        "failing": failing,
        "analyzed": len(in_cluster),
        "clusters": len(clusters),
        "by_class": by_class,
        "drafts": len(drafts),
        "needs_review": sum(1 for d in drafts if d["needs_review"]),
        "pending": pending,
        "ready": sum(1 for d in drafts if d["status"] == "ready_to_file"),
        "rejected": sum(1 for d in drafts if d["status"] == "rejected"),
        "status": status,
        "fail": fail,
    }
    failures = [
        {
            "id": t["id"],
            "status": t["status"],
            "hard": t["status"] in HARD,
            "cluster": in_cluster.get(t["id"]),
            "type": t["type"],
            "message": t["message"],
        }
        for t in tests
        if t["id"] in in_cluster
    ]
    return {
        "tool": "failsleuth",
        "version": __version__,
        "run": state["run"],
        "summary": summary,
        "options": {k: opts[k] for k in DEFAULT_OPTIONS if k != "review"},
        "clusters": clusters,
        "drafts": drafts,
        "review": state.get("review") or [],
        "failures": failures,
        "notes": state.get("notes") or [],
        "warnings": state.get("warnings") or [],
    }


# ---- running it --------------------------------------------------------------------------

Reviewer = Callable[[dict[str, Any]], Any]


def initial_state(
    inputs: Any, options: dict[str, Any], decisions: Any = None
) -> InvestigationState:
    return {"inputs": inputs, "options": options, "decisions": normalize_decisions(decisions)}


def investigate(
    junit: Any,
    context: Any = None,
    *,
    decisions: Any = None,
    reviewer: Optional[Reviewer] = None,
    writer: Optional[Writer] = None,
    checkpointer: Any = None,
    thread_id: str = "failsleuth",
    options: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Run the whole graph and return the report.

    junit is a path, a list of paths, (name, xml) pairs or {"name", "xml"} dicts; context is a
    path to a JSON or YAML bundle, the parsed bundle, or None. decisions settles drafts up
    front; reviewer is called with the interrupt payload for drafts still waiting and returns
    {draft id: "approve" | "reject" | {"decision": "edit", "severity": ..., "owner": ...,
    "title": ...}}. Without a reviewer those drafts stay drafts. Nothing is filed anywhere.
    """
    wr = writer or RuleWriter()
    opts = options_with_defaults(
        {
            **(options or {}),
            "writer": getattr(wr, "name", type(wr).__name__),
            "review": "interrupt" if reviewer else "none",
        }
    )
    state = initial_state(as_inputs(junit, context), opts, decisions)
    graph = build_graph(wr, checkpointer or (InMemorySaver() if reviewer else None))
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke(state, config)
    while "__interrupt__" in result:
        payload = result["__interrupt__"][0].value
        answer = reviewer(payload) if reviewer else {}
        # Wrapped, because LangGraph reads a bare dict as a map of interrupt ids.
        result = graph.invoke(Command(resume={"decisions": answer or {}}), config)
    return result["report"]


def pause(
    inputs: dict[str, Any],
    *,
    decisions: Any = None,
    options: Optional[dict[str, Any]] = None,
    thread_id: str = "failsleuth",
) -> tuple[Optional[dict[str, Any]], dict[str, Any]]:
    """Run until the review gate. Returns (interrupt payload or None, initial state or report)."""
    opts = options_with_defaults({**(options or {}), "review": "interrupt"})
    state = initial_state(inputs, opts, decisions)
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": thread_id}}
    result = graph.invoke(state, config)
    if "__interrupt__" in result:
        return result["__interrupt__"][0].value, dict(state)
    return None, result["report"]


def resume(saved: dict[str, Any], answer: Any) -> dict[str, Any]:
    """Re-run a paused investigation from its saved inputs and answer the interrupt.

    The engine is deterministic, so the graph stops at the same review gate; Command(resume=...)
    then hands the reviewer's decisions to the waiting human_review node.
    """
    opts = options_with_defaults({**saved.get("options", {}), "review": "interrupt"})
    state = initial_state(saved["inputs"], opts, saved.get("decisions"))
    graph = build_graph(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": saved.get("thread_id") or "failsleuth"}}
    result = graph.invoke(state, config)
    if "__interrupt__" in result:
        result = graph.invoke(Command(resume={"decisions": answer or {}}), config)
    return result["report"]
