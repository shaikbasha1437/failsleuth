"""JUnit reading, fingerprints, classification, attribution and drafts."""

from __future__ import annotations

import json

import pytest

from conftest import doc, fail, suite, tb, tc
from failsleuth import InputError, investigate
from failsleuth.classify import history_kind
from failsleuth.context import load_context, normalize_context, parse_context_text
from failsleuth.fingerprint import normalize_message
from failsleuth.inputs import as_inputs, load_inputs
from failsleuth.junit import norm_path, parse_frames, read_junit
from failsleuth.junit import test_identity as identity
from failsleuth.util import fnv1a, is_whole, trunc


def run(*cases, context=None, **kw):
    return investigate([doc(suite(*cases))], context, **kw)


def cls_of(report):
    return [c["classification"] for c in report["clusters"]]


# ---- reading JUnit ---------------------------------------------------------------------


def test_identity_and_paths():
    assert identity("t", "tests.api.test_x", "") == (
        "tests/api/test_x.py::t",
        "tests/api/test_x.py",
    )
    assert identity("t", "tests.api.test_x.TestCart", "") == (
        "tests/api/test_x.py::TestCart::t", "tests/api/test_x.py")  # fmt: skip
    assert identity("t", "tests.x.TestA", "./tests/x.py")[0] == "tests/x.py::TestA::t"
    assert identity("t", "", "") == ("t", "")
    assert identity("t", "Outer.Inner", "") == ("Outer.Inner::t", "")
    assert norm_path("C:\\work\\app\\src\\m.py") == ("src/m.py", False)
    assert norm_path("/usr/lib/python3.12/asyncio/tasks.py") == ("<stdlib>/asyncio/tasks.py", True)
    assert norm_path("/venv/lib/python3.12/site-packages/x/y.py") == ("<lib>/x/y.py", True)
    assert norm_path("<frozen runpy>") == ("<frozen runpy>", True)
    assert norm_path("/opt/app/m.py") == ("/opt/app/m.py", False)
    assert norm_path("././a.py") == ("a.py", False)


def test_frames_in_native_and_pytest_styles():
    text = "\n".join([
        '  File "/w/app/tests/test_a.py", line 3, in test_a',
        "tests/test_a.py:9: in test_b",
        "src/app/m.py:12: ValueError",
        "unrelated line",
    ])  # fmt: skip
    assert parse_frames(text) == [
        {"path": "tests/test_a.py", "func": "test_a", "lib": False},
        {"path": "tests/test_a.py", "func": "test_b", "lib": False},
        {"path": "src/app/m.py", "func": "", "lib": False},
    ]


def test_statuses_messages_and_types():
    xml = (
        '<testsuite name="s">'
        + tc("a")
        + tc("b", '<skipped message="later"/>')
        + tc("c", fail("", "E   ValueError: bad value\nmore"))
        + tc("d", fail("KeyError: 'sku'", "", "error", etype="builtins.KeyError"))
        + tc("e", '<flakyError message="boom"/>')
        + tc("f", fail("assert 1 == 2") + '<rerunFailure message="x"/><rerunFailure message="y"/>')
        + tc("g", fail("", "\n\n  first body line\n"))
        + tc("h", "<system-out>out</system-out><system-err>err</system-err>")
        + "</testsuite>"
    )
    tests, suites = read_junit("dir/one.xml", xml)
    by = {t["name"]: t for t in tests}
    assert suites == ["s"]
    assert [by[k]["status"] for k in "abcdefgh"] == [
        "passed", "skipped", "failed", "error", "passed_on_retry", "failed", "failed", "passed"]  # fmt: skip
    assert (by["c"]["type"], by["c"]["message"]) == ("ValueError", "bad value")
    assert (by["d"]["short_type"], by["d"]["message"]) == ("KeyError", "'sku'")
    assert by["e"]["type"] == "error" and by["e"]["retry_failures"] == 1
    assert by["f"]["type"] == "failure" and by["f"]["reruns"] == 2
    assert by["g"]["message"] == "first body line"
    assert by["h"]["output"] == "out\nerr"


def test_suite_names_and_bad_documents():
    tests, suites = read_junit("x/nightly.xml", "<testsuite>" + tc("a") + "</testsuite>")
    assert suites == ["nightly"] and tests[0]["suite"] == "nightly"
    tests, suites = read_junit(
        "r.xml", '<testsuites name="top"><testsuite>' + tc("a") + "</testsuite></testsuites>"
    )
    assert suites == ["top"]
    with pytest.raises(InputError, match="root element is <html>"):
        read_junit("r.xml", "<html/>")
    with pytest.raises(InputError, match="test case 1 has no name"):
        read_junit("r.xml", "<testsuite><testcase/></testsuite>")


def test_inputs_from_paths_pairs_and_errors(tmp_path):
    p = tmp_path / "a.xml"
    p.write_text(suite(tc("a")), encoding="utf-8")
    assert as_inputs(str(p))["junit"][0]["name"] == "a.xml"
    assert as_inputs([("n.xml", "<x/>"), {"xml": "<y/>"}])["junit"][1]["name"] == "report.xml"
    with pytest.raises(InputError, match="cannot read JUnit report"):
        as_inputs([tmp_path / "missing.xml"])
    bad = tmp_path / "bad.xml"
    bad.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(InputError, match="not UTF-8"):
        as_inputs([bad])
    with pytest.raises(InputError, match="must be paths"):
        as_inputs([1])
    w: list[str] = []
    with pytest.raises(InputError, match="at least one"):
        load_inputs({"junit": []}, w)
    with pytest.raises(InputError, match="list of JUnit"):
        load_inputs([], w)
    with pytest.raises(InputError, match="has no XML text"):
        load_inputs({"junit": [{"name": "x"}]}, w)


def test_duplicates_empty_reports_and_stray_context():
    ctx = {
        "history": {"nope::t": "P"},
        "logs": {"nope": "x", "job:unit": "y", "job:other": "z"},
        "extra": 1,
    }
    w: list[str] = []
    data = load_inputs(
        {"junit": [doc(suite(tc("a")), ""), doc("<testsuites/>", "e.xml"), doc(suite(tc("a", fail("x"))))],
         "context": ctx}, w)  # fmt: skip
    assert data["run"]["reports"] == ["report-1.xml", "e.xml", "r.xml"]
    assert [t["status"] for t in data["tests"]] == ["failed"]
    assert w == [
        "e.xml: no test cases",
        "test tests/test_a.py::a appears more than once; kept the last result",
        "context: ignored unknown key extra",
    ]
    assert data["notes"] == [
        "history has 1 entries for tests that are not in the reports",
        "logs has 2 entries that match no test or suite",
    ]
    assert data["tests"][0]["job_log"] == "y"


# ---- context -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ctx, msg",
    [
        ([1], "the context bundle must be an object"),
        ({"run": 1}, "run must be an object"),
        ({"run": {"id": 4}}, "run.id must be a string"),
        ({"environment": []}, "environment must be an object"),
        (
            {"environment": {"services": {"redis": 1}}},
            "environment.services.redis must be a string",
        ),
        ({"environment": {"services": []}}, "environment.services must be an object"),
        ({"logs": []}, "logs must be an object"),
        ({"logs": {"a": [1]}}, "logs.a must be a string or a list of lines"),
        ({"commits": {}}, "commits must be a list"),
        ({"commits": [1]}, "commit 1 must be an object"),
        ({"commits": [{"sha": " "}]}, "commit 1 has no sha"),
        ({"commits": [{"sha": "a"}, {"sha": "a"}]}, "commit a is listed twice"),
        ({"commits": [{"sha": "a", "files": "x"}]}, "commit a: files must be a list of paths"),
        ({"commits": [{"sha": "a", "author": 3}]}, "commit a author must be a string"),
        ({"history": []}, "history must be an object"),
        ({"history": {"t": "PX"}}, "may only use P, F and S"),
        ({"history": {"t": ["pass", "maybe"]}}, "not pass, fail or skip"),
        ({"history": {"t": 3}}, "must be a string like PPFP"),
        ({"owners": {"src/": 1}}, "owners.src/ must be a string"),
    ],
)
def test_bad_context(ctx, msg):
    with pytest.raises(InputError, match=msg):
        normalize_context(ctx, [])


def test_context_normalization():
    out = normalize_context(
        {"run": {"id": " 7 ", "branch": None}, "environment": {"services": {" Redis ": " DOWN ", " ": "x"}},
         "commits": [{"sha": "a", "files": ["./src/x.py", " ", "y.py"]}],
         "history": {"t": ["pass", "Fail", "s"], "u": " ppf "}, "owners": {"./src/": " team ", " ": "x"},
         "logs": {"t": ["a", "b"]}}, [])  # fmt: skip
    assert out["run"] == {"id": "7"}
    assert out["environment"]["services"] == {"redis": "down"}
    assert out["commits"] == [
        {"sha": "a", "message": "", "author": "unknown", "files": ["src/x.py", "y.py"]}
    ]
    assert out["history"] == {"t": "PFS", "u": "PPF"}
    assert out["owners"] == {"src/": "team"} and out["logs"] == {"t": "a\nb"}


def test_context_files(tmp_path):
    j = tmp_path / "c.json"
    j.write_text('{"run": {"id": "1"}}', encoding="utf-8")
    y = tmp_path / "c.yaml"
    y.write_text("run:\n  id: '2'\n", encoding="utf-8")
    other = tmp_path / "c.txt"
    other.write_text("run:\n  id: '3'\n", encoding="utf-8")
    assert load_context(j)["run"]["id"] == "1"
    assert load_context(y)["run"]["id"] == "2"
    assert load_context(other)["run"]["id"] == "3"
    for bad, msg in (("c.yml", "not valid YAML"), ("c.cfg", "not valid JSON or YAML")):
        (tmp_path / bad).write_text("a: [", encoding="utf-8")
        with pytest.raises(InputError, match=msg):
            load_context(tmp_path / bad)
    with pytest.raises(InputError, match="cannot read context"):
        load_context(tmp_path / "missing.json")
    assert parse_context_text("  ") is None
    with pytest.raises(InputError, match="context is not valid JSON"):
        parse_context_text("{x")


# ---- fingerprints ------------------------------------------------------------------------


def test_normalize_message_strips_volatile_parts():
    a = normalize_message(
        "at 2026-12-10T09:14:03.120Z id 3f2b8c1e-1a2b-4c3d-8e9f-0123456789ab in /tmp/pytest-of-runner/x.txt "
        "ptr 0xDEADBEEF host 10.1.2.3:5432 localhost:8089 sha deadbeefcafe 42 items at 12:00:01"
    )
    assert a == (
        "at <ts> id <uuid> in <tmp> ptr <hex> host <ip> localhost:<port> sha <hex> <n> items at <time>"
    )
    assert (
        normalize_message("C:\\Users\\ci\\AppData\\Local\\Temp\\abc\\f.txt on 2026-01-02")
        == "<tmp> on <date>"
    )
    assert normalize_message("a\t\t b  ") == "a b"
    assert len(normalize_message("x" * 300)) == 160


def test_util():
    assert fnv1a("") == "811c9dc5" and fnv1a("a") == "e40c292c"
    assert trunc("abcdef", 5) == "ab..." and trunc("abc", 5) == "abc"
    assert is_whole(3.0) and not is_whole(True) and not is_whole(2.5) and not is_whole("3")
    assert [history_kind(h, 3) for h in (None, "PPP", "PP", "PFP", "PPF", "PSFSP", "SSS")] == [
        "none", "green", "short", "intermittent", "broken", "intermittent", "short"]  # fmt: skip


def test_lookalike_failures_cluster_and_different_ones_do_not():
    msg = "TimeoutError: timed out after {}s waiting for '{}'"

    def body(t, s):
        return tb(("tests/test_a.py", t), ("src/bus.py", "wait_for"), final=msg.format(s, "x"))

    r = run(
        tc("a", fail(msg.format(1.5, "x"), body("a", 1.5))),
        tc("b", fail(msg.format(2.25, "x"), body("b", 2.25))),
        tc("c", fail(msg.format(2, "y"), body("c", 2))),
    )
    assert [c["tests"] for c in r["clusters"]] == [
        ["tests/test_a.py::a", "tests/test_a.py::b"], ["tests/test_a.py::c"]]  # fmt: skip


# ---- classification ----------------------------------------------------------------------


def env_case(name, message):
    return tc(name, fail(message, tb(("tests/test_a.py", name), final=message), "error"))


@pytest.mark.parametrize(
    "message, label",
    [
        ("socket.gaierror: [Errno -2] Name or service not known", "DNS failure"),
        ("MemoryError: Cannot allocate memory", "out of memory"),
        ("OSError: [Errno 28] No space left on device", "disk full"),
        ("RuntimeError: chromedriver not reachable", "missing browser"),
        ("HTTPError: 503 Service Unavailable", "unavailable service"),
    ],
)
def test_environment_signatures(message, label):
    r = run(env_case("t1", message), env_case("t2", message))
    c = r["clusters"][0]
    assert (c["classification"], c["signal"], c["confidence"]) == ("environment", label, 0.75)
    d = r["drafts"][0]
    assert d["owner"] == "ci-infra" and d["kind"] == "infra_ticket" and d["severity"] == "medium"
    assert "on the CI runner, not a product bug" in d["summary"]
    assert d["title"] == f"CI environment: {label}"


def test_environment_from_logs_and_job_timeouts():
    ctx = {"logs": {"tests/test_a.py::a": "ERROR: connect ECONNREFUSED", "job:unit": "x"}}
    r = run(tc("a", fail("assert False")), context=ctx)
    assert (
        r["clusters"][0]["evidence"][0] == "matches the connection refused signature in the CI log"
    )
    ctx = {"logs": {"job:unit": "The job has exceeded the maximum execution time of 30m"}}
    r = run(tc("a", fail("KeyboardInterrupt")), context=ctx)
    assert r["clusters"][0]["signal"] == "job timeout"
    ctx = {"logs": {"job:unit": "connection refused"}}
    assert cls_of(run(tc("a", fail("assert False")), context=ctx)) == ["unknown"]


def test_test_data_signatures():
    r = run(tc("a", fail("fixture 'customer' not found")))
    assert r["clusters"][0]["signal"] == "missing fixture"
    r = run(
        tc("a", fail("assert x")),
        context={"logs": {"tests/test_a.py::a": "seed data was not loaded"}},
    )
    assert r["clusters"][0]["signal"] == "seed data"
    assert r["drafts"][0]["owner"] == "unowned" and r["drafts"][0]["suspect"] is None


def regression_case(history=None, commits=None, timing=False):
    final = "TimeoutError: timed out" if timing else "ValueError: bad"
    body = tb(("tests/test_a.py", "a"), ("src/app/m.py", "f"), final=final)
    ctx = {
        "commits": commits
        or [{"sha": "c1", "author": "dev-x", "message": "m", "files": ["src/app/m.py"]}]
    }
    if history is not None:
        ctx["history"] = {"tests/test_a.py::a": history}
    return run(tc("a", fail(final, body)), context=ctx)


def test_regression_confidence_by_history():
    assert regression_case("PPPP")["clusters"][0]["confidence"] == 0.9
    r = regression_case("PPFF")
    assert (
        r["clusters"][0]["confidence"] == 0.7
        and "already failing" in r["clusters"][0]["evidence"][0]
    )
    assert regression_case(None)["clusters"][0]["confidence"] == 0.65
    assert regression_case("PP")["clusters"][0]["confidence"] == 0.65
    r = regression_case("PPPP", timing=True)
    assert r["clusters"][0]["classification"] == "regression"
    assert r["clusters"][0]["evidence"][-1].startswith("also matches the timeout signature")
    d = r["drafts"][0]
    assert (
        d["severity"] == "medium"
        and d["owner"] == "unowned"
        and d["title"] == "TimeoutError in f after c1"
    )


def test_flaky_paths():
    timing = run(tc("a", fail("TimeoutError: timed out")))
    c = timing["clusters"][0]
    assert (c["classification"], c["confidence"], c["signal"]) == ("flaky", 0.5, "timeout")
    assert (
        timing["drafts"][0]["needs_review"] and "timing signature" in timing["drafts"][0]["summary"]
    )
    both = run(
        tc("a", '<flakyFailure message="assert x"/>'),
        context={"history": {"tests/test_a.py::a": "PFPP"}},
    )
    assert both["clusters"][0]["confidence"] == 0.9
    d = both["drafts"][0]
    assert d["status"] == "ready_to_file" and d["decided_by"] == "policy" and not d["needs_review"]
    assert both["summary"]["fail"] is False and both["summary"]["status"] == "triaged"


def test_multi_test_flaky_title_and_reruns():
    r = run(
        tc("a", fail("assert flag") + '<rerunFailure message="assert flag"/>'),
        tc("b", fail("assert flag")),
        context={"history": {"tests/test_a.py::a": "FPF", "tests/test_a.py::b": "PPP"}},
    )
    d = r["drafts"][0]
    assert d["title"] == "Quarantine 2 flaky tests (a and 1 more)" and d["needs_review"]
    assert r["clusters"][0]["evidence"][-1] == "tests/test_a.py::a failed again on 1 rerun"


def test_unknown_and_proximity_only_commit():
    body = tb(("tests/test_a.py", "a"), ("src/app/m.py", "f"), final="ValueError: bad")
    ctx = {"commits": [{"sha": "c1", "files": ["src/app/other.py", "docs/x.md"]}],
           "owners": {"src/app/": "team-app"}}  # fmt: skip
    r = run(tc("a", fail("ValueError: bad", body)), context=ctx)
    c = r["clusters"][0]
    assert c["classification"] == "unknown" and c["suspect"] is None
    assert (
        r["drafts"][0]["owner"] == "team-app"
        and r["drafts"][0]["title"] == "Investigate ValueError in f"
    )


def test_attribution_ranking_and_owner_fallbacks():
    body = tb(("tests/test_a.py", "a"), ("src/app/m.py", "f"), final="ValueError: bad")
    ctx = {
        "commits": [
            {"sha": "near", "author": "dev-n", "files": ["src/app/n.py", "src/app/o.py"]},
            {"sha": "hit", "author": "dev-h", "files": ["tests/test_a.py"]},
            {"sha": "hit2", "author": "dev-i", "files": ["src/app/m.py"]},
        ],
        "owners": {"src/": "team-src"},
        "history": {"tests/test_a.py::a": "PPP"},
    }
    r = run(tc("a", fail("ValueError: bad", body)), context=ctx)
    c = r["clusters"][0]
    assert [(x["sha"], x["score"]) for x in c["candidates"]] == [
        ("hit2", 3),
        ("near", 2),
        ("hit", 2),
    ]
    assert c["suspect"]["sha"] == "hit2" and c["suspect"]["team"] == "team-src"
    ctx["owners"] = {}
    ctx["commits"] = [{"sha": "t", "files": ["tests/test_a.py"]}]
    r = run(tc("a", fail("ValueError: bad", body)), context=ctx)
    assert r["clusters"][0]["suspect"]["team"] is None and r["drafts"][0]["owner"] == "unowned"
    ctx["owners"] = {"src/app/m.py": "team-m"}
    r = run(tc("a", fail("ValueError: bad", body)), context=ctx)
    assert r["clusters"][0]["suspect"]["team"] == "team-m"
    big = [
        {
            "sha": "z",
            "author": "dev-z",
            "message": "m",
            "files": ["src/app/m.py", "tests/test_a.py", "tests/test_b.py", "tests/test_c.py"],
        }
    ]
    r = run(*[tc(n, fail("ValueError: bad", tb((f"tests/test_{n}.py", n), ("src/app/m.py", "f"), final="ValueError: bad")),
                 file=f"tests/test_{n}.py") for n in "abc"],
            context={"commits": big})  # fmt: skip
    assert "and 1 more, which are in the failing stack" in r["drafts"][0]["summary"]
    assert r["drafts"][0]["severity"] == "high"


def test_environment_subject_from_frames():
    msg = "ConnectionError: Connection refused"
    body = (
        tb(("tests/test_a.py", "a"), final=msg) + '\n  File "<frozen socket>", line 1, in connect'
    )
    r = run(tc("a", fail(msg, body)), context={"environment": {"runner": "r1"}})
    assert r["drafts"][0]["title"] == "CI environment: connection refused (<frozen socket>)"
    body = tb(("tests/test_a.py", "a"), final=msg)
    r = run(tc("a", fail(msg, body)))
    assert r["drafts"][0]["suggestion"].startswith("Restore the environment")


def test_json_roundtrip_of_report(sample):
    r = investigate(sample["junit"], sample["context"])
    assert json.loads(json.dumps(r)) == r
