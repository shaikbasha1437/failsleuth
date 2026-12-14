"""The browser demo must produce exactly what the Python package produces."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from conftest import ROOT, doc, fail, suite, tb, tc
from failsleuth import __version__
from failsleuth.classify import history_kind
from failsleuth.context import parse_context_text
from failsleuth.errors import InputError
from failsleuth.fingerprint import normalize_message
from failsleuth.graph import build_graph, initial_state, options_with_defaults
from failsleuth.junit import norm_path, parse_frames
from failsleuth.junit import test_identity as identity
from failsleuth.report import render_github, render_markdown, render_text
from failsleuth.sample import DECISIONS, expected_json, sample_files
from failsleuth.util import fnv1a, trunc
from failsleuth.xmlparse import parse_xml

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")

SAMPLE = sample_files()
JUNIT = [
    {"name": n, "xml": SAMPLE["junit/" + n]} for n in ("unit.xml", "integration.xml", "e2e.xml")
]
CTX = SAMPLE["context.json"]
J = json.dumps


def one(*cases, ctx=None, **kw):
    run = {"junit": [doc(suite(*cases))], "context": J(ctx) if ctx is not None else None}
    run.update(kw)
    return run


def TB(name, final, *more):
    return tb(("tests/test_a.py", name), *more, final=final)


COMMIT = {"sha": "c1", "author": "dev-x", "message": "m", "files": ["src/app/m.py"]}
VE = "ValueError: bad"
MFRAME = ("src/app/m.py", "f")

EDGE = [
    one(tc("a"), tc("b", '<skipped message="s"/>')),
    one(tc("a", fail("TimeoutError: timed out after 2s", TB("a", "TimeoutError: timed out after 2s", ("src/app/bus.py", "wait_for"))))),
    one(tc("a", fail(VE, TB("a", VE, MFRAME))),
        ctx={"commits": [COMMIT], "history": {"tests/test_a.py::a": "PPPP"}, "owners": {"src/app/": "team-app"}}),
    one(tc("a", fail(VE, TB("a", VE, MFRAME))), ctx={"commits": [COMMIT], "history": {"tests/test_a.py::a": "PPFF"}}),
    one(tc("a", fail(VE, TB("a", VE, MFRAME))), ctx={"commits": [COMMIT]}),
    one(tc("a", fail(VE, TB("a", VE, MFRAME))),
        ctx={"commits": [{"sha": "n", "files": ["src/app/x.py"]}], "history": {"tests/test_a.py::a": "PPPPP"}}),
    one(tc("a", fail("socket.gaierror: Name or service not known", "", "error")),
        tc("b", fail("MemoryError: Cannot allocate memory")), tc("c", fail("OSError: No space left on device")),
        tc("d", fail("RuntimeError: chromedriver missing")), tc("e", fail("HTTPError: 503 Service Unavailable")),
        ctx={"environment": {"services": {"chromedriver": "missing", "dns": "up"}, "runner": "r1"}}),
    one(tc("a", fail("assert x")), ctx={"logs": {"tests/test_a.py::a": "connect ECONNREFUSED"}}),
    one(tc("a", fail("KeyboardInterrupt")), ctx={"logs": {"job:unit": "exceeded the maximum execution time"}}),
    one(tc("a", fail("fixture 'customer' not found")), tc("b", fail("Customer.DoesNotExist: matching query does not exist"))),
    one(tc("a", fail("assert y")), ctx={"logs": {"tests/test_a.py::a": "seed data missing"}}),
    one(tc("a", '<flakyFailure message="assert x"/>'), tc("b", '<flakyError message="E"><stackTrace>trace</stackTrace></flakyError>'),
        ctx={"history": {"tests/test_a.py::a": "PFPP", "tests/test_a.py::b": ["pass", "fail", "pass"]}}),
    one(tc("a", fail("assert flag") + '<rerunFailure message="m"/>'), tc("b", fail("assert flag")),
        ctx={"history": {"tests/test_a.py::a": "FPF", "tests/test_a.py::b": "PPP"}}),
    one(tc("a", fail("", "E   ValueError: from e line\nmore")), tc("b", fail("", "\n\n  only body\n")),
        tc("c", fail("KeyError: 'k'", "", "error", "builtins.KeyError"))),
    one(tc("a", fail("x"), file="tests/sub/test_b.py"), tc("b", fail("y")),
        ctx={"extra": 1, "history": {"z": "P"}, "logs": {"zz": "x", "job:nope": "y"}, "run": {"id": "9"}}),
    one(tc("a", fail("e at 2026-12-10T09:14:03Z id 3f2b8c1e-1a2b-4c3d-8e9f-0123456789ab /tmp/x/y 0xFF 10.0.0.1:80 h:8080 deadbeefcafe 7 12:00:01")),
        tc("b", fail("e at 2025-01-01T00:00:00+05:30 id 00000000-0000-0000-0000-000000000000 /var/folders/q 0x1 10.9.9.9 h:9 cafebabe00 8 1:02:03"))),
    one(tc("a", fail("x", 'src/m.py:3: in f\nsrc/m.py:9: ValueError\n  File "C:\\work\\src\\w.py", line 1, in g\n  File "<frozen os>", line 2, in h'))),
    one(tc("a", fail("ConnectionError: Connection refused", '  File "<frozen socket>", line 1, in connect'))),
    one(tc("a", fail("ConnectionError: Connection refused", TB("a", "x")))),
    one(tc("a", fail(VE, TB("a", VE, MFRAME)), file="tests/test_a.py"),
        tc("b", fail(VE, tb(("tests/test_b.py", "b"), MFRAME, final=VE)), file="tests/test_b.py"),
        tc("c", fail(VE, tb(("tests/test_c.py", "c"), MFRAME, final=VE)), file="tests/test_c.py"),
        ctx={"commits": [{"sha": "z", "author": "dev-z", "message": "m",
                          "files": ["src/app/m.py", "tests/test_a.py", "tests/test_b.py", "tests/test_c.py"]},
                         {"sha": "y", "files": ["src/app/q.py"]}, {"sha": "w", "files": ["tests/test_a.py"]}],
             "owners": {"src/app/m.py": "team-m"}}),
    one(tc("a", fail("caf\u00e9 \u2603 \U0001f600 " + "long " * 60))),
    {"junit": [doc('<testsuite name="top">' + tc("a", fail("x")) + "</testsuite>", "d/top.xml"),
               doc('<testsuites name="T"><testsuite>' + tc("b") + '<testsuite name="inner">' + tc("c", fail("y"))
                   + "</testsuite></testsuite></testsuites>", "")], "context": None},
    {"junit": [doc(suite('<testcase classname="tests.api.test_x.TestCart" name="t"><failure message="m"/></testcase>',
                         '<testcase classname="" name="bare"><error message="m2"/></testcase>',
                         '<testcase name="t2" classname="Outer.Inner"><failure>body</failure></testcase>')),
               doc("<testsuites/>", "empty.xml"), doc(suite(tc("a", fail("dup"))), "again.xml"),
               doc(suite(tc("a", fail("dup2"))), "x.xml")],
     "context": J({"environment": {"owner": "team-infra"}})},
    {"junit": JUNIT, "context": None},
]  # fmt: skip

BAD = [
    one(tc("a"), ctx=[1]), one(tc("a"), ctx={"run": 1}), one(tc("a"), ctx={"run": {"id": 4}}),
    one(tc("a"), ctx={"environment": []}), one(tc("a"), ctx={"environment": {"services": {"r": 1}}}),
    one(tc("a"), ctx={"logs": []}), one(tc("a"), ctx={"logs": {"a": [1]}}), one(tc("a"), ctx={"commits": {}}),
    one(tc("a"), ctx={"commits": [1]}), one(tc("a"), ctx={"commits": [{"sha": ""}]}),
    one(tc("a"), ctx={"commits": [{"sha": "a"}, {"sha": "a"}]}), one(tc("a"), ctx={"commits": [{"sha": "a", "files": None}]}),
    one(tc("a"), ctx={"history": []}), one(tc("a"), ctx={"history": {"t": "PX"}}), one(tc("a"), ctx={"history": {"t": [1]}}),
    one(tc("a"), ctx={"history": {"t": 3}}), one(tc("a"), ctx={"owners": {"a/": 1}}), one(tc("a"), ctx={"owners": []}),
    {"junit": [doc(suite(tc("a")))], "context": "{bad"},
    {"junit": [], "context": None}, {"junit": [{"name": "x"}], "context": None},
    {"junit": [doc("<html/>")], "context": None}, {"junit": [doc("<testsuite><testcase/></testsuite>")], "context": None},
    {"junit": [doc("<testsuite><testcase name='a'></testsuite>")], "context": None},
    {"junit": [doc("<!DOCTYPE x><testsuite/>")], "context": None},
]  # fmt: skip

REVIEWERS = [
    {"D01": "approve", "D02": {"severity": "critical", "owner": "team-x", "title": "T"}, "D05": "no", "D99": "yes",
     "D06": {"decision": "edit"}, "D07": 3, "D04": {"decision": "edit", "severity": "bad"},
     "D08": {"decision": "edit", "owner": 5}},
    {"decisions": {"D01": "reject"}},
    {"decisions": {"decisions": {"D01": "reject"}}},
    [{"draft": "D01", "decision": "approve", "note": " ok "}, {"id": "D02", "decision": "Modify", "title": "x | y *z*"}],
    [],
    "",
]  # fmt: skip

RUNS = (
    [{"junit": JUNIT, "context": CTX}, {"junit": JUNIT, "context": CTX, "decisions": DECISIONS}]
    + [{"junit": JUNIT, "context": CTX, "reviewer": r} for r in REVIEWERS]
    + [{"junit": JUNIT, "context": CTX, "decisions": {"D01": "approve", "Z9": "x", "A0": "y"}, "reviewer": {"D02": "approve"}},
       {"junit": JUNIT, "context": CTX, "decisions": [{"draft": "D03", "decision": "reject"}]},
       {"junit": JUNIT, "context": CTX, "decisions": {"decisions": None}},
       {"junit": JUNIT, "context": CTX, "decisions": "approve"},
       {"junit": JUNIT, "context": CTX, "decisions": [1]},
       {"junit": JUNIT, "context": CTX, "decisions": [{"decision": "x"}]},
       {"junit": JUNIT, "context": CTX, "options": {"fail_on": "regression", "history_min": 11}},
       {"junit": JUNIT, "context": CTX, "options": {"fail_on": "never"}, "decisions": DECISIONS},
       {"junit": JUNIT, "context": CTX, "options": {"history_min": 0}},
       {"junit": JUNIT, "context": CTX, "options": {"history_min": 2.5}},
       {"junit": JUNIT, "context": CTX, "options": {"fail_on": "sometimes"}}]
    + EDGE
    + [dict(r, reviewer={"D01": "approve", "D02": "reject"}) for r in EDGE]
    + BAD
)  # fmt: skip

HELPERS = {
    "messages": ["Error 111 connecting to 127.0.0.1:6379.", "took 12.5s at 09:14:03,120", "id=deadbeef01 x=facade",
                 "/private/var/folders/ab/T/x.txt", "pytest-of-ci/pytest-3/test0", "a\t \tb", "  pad  ", "x" * 170],
    "paths": ["/w/app/src/m.py", "/w/app/test/m.py", "/w/tests/src/x.py", "D:\\w\\a.py", "./x.py", " <string> ",
              "/usr/lib/python3/dist-packages/a/b.py", "/x/lib/python3.12/json/__init__.py"],
    "frames": ['  File "/a/tests/t.py", line 1, in test_x\n  File "/a/src/m.py", line 2, in <module>',
               "tests/t.py:4: in test_y\ntests/t.py:5: AssertionError", "no frames here"],
    "ids": [["t", "tests.a.test_b", ""], ["t", "tests.a.test_b.TestC.TestD", ""], ["t", "", "x/y.py"],
            ["t", "A.B", ""], ["t", "..a..b", ""], ["t", "", ""]],
    "hashes": ["", "a", "shop|msg|x.py:f", "caf\u00e9 \U0001f600"],
    "truncs": [["abcdef", 5], ["ab   cdef", 6], ["\U0001f600" * 5, 4], ["abc", 3]],
    "history": [[None, 3], ["PPP", 3], ["PP", 3], ["PFP", 3], ["PPF", 3], ["SFS", 1], ["", 1]],
    "xml": ["<a x='1'>t<![CDATA[c]]><b/></a>", "<a>&#x1F600;&amp;</a>", "<a><b></a>", "<a x=1/>", "", "<a>&bogus;</a>"],
}  # fmt: skip


def run_python(run):
    try:
        context = parse_context_text(run["context"]) if run.get("context") is not None else None
        opts = options_with_defaults({**run.get("options", {}), "review": "interrupt"})
        state = initial_state(
            {"junit": run["junit"], "context": context}, opts, run.get("decisions")
        )
        graph = build_graph(checkpointer=InMemorySaver())
        config = {"configurable": {"thread_id": "parity"}}
        trace, waiting, payload = [], [], None
        stream = graph.stream(state, config, stream_mode="updates")
        for _ in range(2):
            for chunk in stream:
                for node, value in chunk.items():
                    if node == "__interrupt__":
                        payload = value[0].value
                        waiting = [p["draft"] for p in payload["pending"]]
                    else:
                        trace.append(node)
            if not graph.get_state(config).next:
                break
            answer = {"decisions": run.get("reviewer") or {}}
            stream = graph.stream(Command(resume=answer), config, stream_mode="updates")
        report = graph.get_state(config).values["report"]
        return {"waiting": waiting, "payload": payload, "trace": trace, "report": report}
    except InputError as exc:
        return {"error": str(exc)}


@pytest.fixture(scope="module")
def js_results(tmp_path_factory):
    if NODE is None:
        pytest.skip("node is not installed")
    job = tmp_path_factory.mktemp("parity") / "job.json"
    job.write_text(json.dumps({"runs": RUNS, "helpers": HELPERS}), encoding="utf-8")
    proc = subprocess.run(
        [NODE, str(ROOT / "tests" / "parity_driver.js"), str(job)],
        capture_output=True, text=True, check=True, encoding="utf-8",
    )  # fmt: skip
    return json.loads(proc.stdout)


@needs_node
@pytest.mark.parametrize("n", range(len(RUNS)))
def test_demo_matches_python(js_results, n):
    py = run_python(RUNS[n])
    got = js_results["runs"][n]
    if "error" in py:
        if py["error"].startswith("context is not valid JSON"):
            assert got["error"].startswith("context is not valid JSON")
        else:
            assert got == py
        return
    assert "error" not in got, got
    assert got["waiting"] == py["waiting"]
    assert got["payload"] == py["payload"]
    assert got["trace"] == py["trace"]
    assert got["report"] == py["report"]
    assert got["text"] == render_text(py["report"])
    assert got["markdown"] == render_markdown(py["report"])
    assert got["github"] == render_github(py["report"])
    assert json.loads(got["json"]) == py["report"]


def _xml(text):
    try:
        return parse_xml(text, "doc.xml")
    except InputError as exc:
        return {"error": str(exc)}


@needs_node
def test_demo_helpers_and_sample_match(js_results):
    assert js_results["version"] == __version__
    assert js_results["sample"] == {k: v for k, v in SAMPLE.items() if k != "expected.json"}
    assert js_results["expected"] == expected_json()
    h = js_results["helpers"]
    assert h["messages"] == [normalize_message(m) for m in HELPERS["messages"]]
    assert h["paths"] == [list(norm_path(p)) for p in HELPERS["paths"]]
    assert h["frames"] == [parse_frames(t) for t in HELPERS["frames"]]
    assert h["ids"] == [list(identity(*x)) for x in HELPERS["ids"]]
    assert h["hashes"] == [fnv1a(s) for s in HELPERS["hashes"]]
    assert h["truncs"] == [trunc(s, n) for s, n in HELPERS["truncs"]]
    assert h["history"] == [history_kind(x, n) for x, n in HELPERS["history"]]
    assert h["xml"] == [_xml(x) for x in HELPERS["xml"]]


def test_parity_runs_cover_every_path():
    results = [run_python(r) for r in RUNS]
    traces = {tuple(r.get("trace", ())) for r in results}
    head = ("load_inputs", "fingerprint")
    assert head + ("report",) in traces
    assert (
        head + ("classify", "attribute", "draft_reports", "human_review", "finalize", "report")
        in traces
    )
    assert head + ("classify", "draft_reports", "human_review", "finalize", "report") in traces
    assert head + ("classify", "draft_reports", "finalize", "report") in traces
    assert sum(1 for r in results if "error" in r) >= len(BAD)
    assert sum(1 for r in results if r.get("waiting")) > 10
    classes = {
        c["classification"] for r in results for c in r.get("report", {}).get("clusters", [])
    }
    assert classes == {"regression", "flaky", "environment", "test_data", "unknown"}


def test_demo_page_references_its_scripts():
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    for name in ("data.js", "failsleuth.js", "demo.js", "styles.css"):
        assert name in html
        assert (ROOT / "docs" / name).exists()
    for name in ("index.html", "demo.js", "failsleuth.js"):
        assert "<\\/" not in (ROOT / "docs" / name).read_text(encoding="utf-8"), name


def test_data_js_is_current():
    import importlib.util

    spec = importlib.util.spec_from_file_location("bs", ROOT / "scripts" / "build_samples.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (ROOT / "docs" / "data.js").read_text(encoding="utf-8") == mod.data_js()
