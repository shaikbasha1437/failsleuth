"""The LangGraph workflow: routing, the interrupt and resuming it, decisions and edits."""

from __future__ import annotations

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from conftest import doc, fail, suite, tc
from failsleuth import InputError, build_graph, investigate, mermaid
from failsleuth.graph import initial_state, options_with_defaults, pause, resume
from failsleuth.sample import DECISIONS


def nodes_run(inputs, **opts):
    graph = build_graph()
    state = initial_state(inputs, options_with_defaults(opts))
    return [list(u)[0] for u in graph.stream(state, stream_mode="updates")]


def test_mermaid_lists_every_node():
    m = mermaid()
    for node in ("load_inputs", "fingerprint", "classify", "attribute", "draft_reports",
                 "human_review", "finalize", "report"):  # fmt: skip
        assert node in m


def test_green_run_goes_straight_to_report():
    inputs = {"junit": [doc(suite(tc("a"), tc("b")))], "context": None}
    assert nodes_run(inputs) == ["load_inputs", "fingerprint", "report"]
    r = investigate(inputs["junit"])
    assert r["summary"]["status"] == "green" and r["summary"]["fail"] is False
    assert r["notes"] == [
        "No context bundle: no commit attribution, run history or environment checks."
    ]


def test_known_flaky_only_skips_review_and_attribution():
    inputs = {
        "junit": [doc(suite(tc("a", fail("x"))))],
        "context": {"history": {"tests/test_a.py::a": "PFP"}},
    }
    assert nodes_run(inputs) == [
        "load_inputs",
        "fingerprint",
        "classify",
        "draft_reports",
        "finalize",
        "report",
    ]


def test_sample_without_decisions_holds_drafts(sample):
    r = investigate(sample["junit"], sample["context"])
    s = r["summary"]
    assert (s["drafts"], s["pending"], s["ready"], s["status"]) == (8, 7, 1, "awaiting_review")
    assert [d["status"] for d in r["drafts"]].count("draft") == 7


def test_interrupt_payload_and_resume(sample):
    seen = {}

    def reviewer(payload):
        seen.update(payload)
        return {"D01": "approve", "D02": {"severity": "critical", "owner": "team-x", "title": "T"},
                "D05": "no", "D99": "yes", "D06": {"decision": "edit"}, "D07": 3}  # fmt: skip

    r = investigate(sample["junit"], sample["context"], reviewer=reviewer)
    assert [p["draft"] for p in seen["pending"]] == [
        "D01",
        "D02",
        "D04",
        "D05",
        "D06",
        "D07",
        "D08",
    ]
    assert seen["question"].startswith("Approve, reject or edit")
    d = {x["id"]: x for x in r["drafts"]}
    assert d["D02"]["changes"] == {"severity": ["medium", "critical"], "owner": ["team-payments", "team-x"],
                                   "title": ["TimeoutError in wait_for after 7d2b5f0", "T"]}  # fmt: skip
    assert (d["D02"]["status"], d["D02"]["decision"]) == ("ready_to_file", "edit")
    assert d["D05"]["status"] == "rejected" and d["D06"]["decision"] == "approve"
    assert d["D07"]["status"] == "draft" and d["D04"]["status"] == "draft"
    assert r["warnings"] == [
        "reviewer: edit for D06 changes nothing; treated as approve",
        "reviewer: unknown decision for D07; use approve, reject or edit",
        "reviewer: no draft D99; ignored",
    ]
    assert r["summary"]["status"] == "awaiting_review"


def test_decisions_file_validation(sample):
    bad = {"D01": {"decision": "edit", "severity": "urgent"}, "D02": {"decision": "edit", "owner": " "},
           "D04": [1], "D05": {"decision": "modify", "title": "New title", "note": " n "}}  # fmt: skip
    r = investigate(sample["junit"], sample["context"], decisions=bad)
    assert r["warnings"] == [
        "decisions file: severity for D01 must be low, medium, high or critical",
        "decisions file: owner for D02 must be a non-empty string",
        "decisions file: unknown decision for D04; use approve, reject or edit",
    ]
    d5 = next(x for x in r["drafts"] if x["id"] == "D05")
    assert d5["title"] == "New title" and d5["note"] == "n"
    lst = [{"draft": "D01", "decision": "reject"}, {"id": "D02", "decision": "approve"}]
    r = investigate(sample["junit"], sample["context"], decisions={"decisions": lst})
    assert [x["status"] for x in r["drafts"]][:2] == ["rejected", "ready_to_file"]
    assert (
        investigate(sample["junit"], sample["context"], decisions={"decisions": None})["summary"][
            "pending"
        ]
        == 7
    )
    for raw, msg in (("approve", "must be an object or a list"), ([1], "must be an object with a draft id"),
                     ([{"decision": "approve"}], "needs a draft id")):  # fmt: skip
        with pytest.raises(InputError, match=msg):
            investigate(sample["junit"], sample["context"], decisions=raw)


def test_options_are_validated(sample):
    for opts, msg in (({"fail_on": "x"}, "fail_on"), ({"history_min": 0}, "history_min"),
                      ({"history_min": 1.5}, "history_min"), ({"review": "x"}, "review must be")):  # fmt: skip
        with pytest.raises(InputError, match=msg):
            options_with_defaults(opts)
    assert options_with_defaults({"history_min": 4.0, "fail_on": None})["history_min"] == 4
    r = investigate(
        sample["junit"], sample["context"], decisions=DECISIONS, options={"fail_on": "never"}
    )
    assert r["summary"]["fail"] is False
    r = investigate(
        sample["junit"], sample["context"], options={"fail_on": "regression", "history_min": 11}
    )
    assert r["summary"]["fail"] is True
    assert {c["confidence"] for c in r["clusters"] if c["classification"] == "regression"} == {0.65}


def test_pause_and_resume(sample):
    payload, state = pause(sample, options={"fail_on": "any"})
    assert len(payload["pending"]) == 7
    r = resume({"inputs": state["inputs"], "options": {}, "decisions": {}}, {"D01": "approve"})
    assert r["review"] == [
        {"draft": "D01", "decision": "approve", "by": "reviewer", "note": "", "changes": {}}
    ]
    payload, report = pause(sample, decisions=DECISIONS)
    assert payload is None and report["summary"]["status"] == "triaged"
    r = resume({"inputs": sample, "decisions": DECISIONS, "thread_id": "x"}, {})
    assert r["summary"]["pending"] == 0


def test_custom_checkpointer_and_thread(sample):
    r = investigate(sample["junit"], sample["context"], reviewer=lambda p: {},
                    checkpointer=InMemorySaver(), thread_id="t1")  # fmt: skip
    assert r["summary"]["pending"] == 7
