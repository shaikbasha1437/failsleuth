"""The command line: every command, output format and exit code."""

from __future__ import annotations

import io
import json

import pytest

from conftest import fail, suite, tc
from failsleuth import __version__
from failsleuth.cli import main


def cli(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    code = main(list(argv), stdin=io.StringIO(stdin), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture()
def files(tmp_path):
    code, _, err = cli("sample", "-o", str(tmp_path / "s"))
    assert code == 0 and "wrote" in err
    s = tmp_path / "s"
    return s, [str(s / "junit" / f) for f in ("unit.xml", "integration.xml", "e2e.xml")]


def test_demo_and_formats(tmp_path):
    code, out, _ = cli("demo")
    assert code == 1 and out.startswith(f"failsleuth {__version__}")
    assert out.rstrip().endswith(
        "FAIL: 20 failing tests in 8 clusters; 8 drafts, 7 ready to file, 1 rejected (0 waiting for review)"
    )
    code, out, _ = cli("demo", "--no-decisions", "-f", "markdown", "--fail-on", "never")
    assert (
        code == 0
        and out.startswith("## failsleuth: OK")
        and "| C01 | regression | 0.90 | 4 |" in out
    )
    code, out, _ = cli("demo", "--approve-all", "-f", "json")
    assert json.loads(out)["summary"]["ready"] == 8
    code, out, _ = cli("demo", "--reject-all", "-f", "github")
    assert out.startswith("### failsleuth: FAIL") and "<details><summary>D01 bug (high)" in out
    gh = tmp_path / "summary.md"
    gh.write_text("before\n", encoding="utf-8")
    code, _, _ = cli("demo", "--json", str(tmp_path / "r.json"), "--markdown", str(tmp_path / "r.md"),
                     "--github-summary", str(gh), "--history-min", "2")  # fmt: skip
    assert json.loads((tmp_path / "r.json").read_text())["options"]["history_min"] == 2
    assert (tmp_path / "r.md").read_text().startswith("## failsleuth")
    assert gh.read_text().startswith("before\n### failsleuth")


def test_investigate_with_context_and_decisions(files, tmp_path):
    s, junit = files
    code, out, _ = cli("investigate", *junit, "-c", str(s / "context.json"),
                       "--decisions", str(s / "decisions.json"), "--save-decisions", str(tmp_path / "d.json"))  # fmt: skip
    assert code == 1 and "7 ready to file" in out
    saved = json.loads((tmp_path / "d.json").read_text())["decisions"]
    assert saved["D02"] == {
        "decision": "edit",
        "severity": "high",
        "note": "refund events feed the ledger",
    }
    assert saved["D01"] == "approve" and saved["D07"] == "reject"
    assert saved["D04"] == {
        "decision": "edit",
        "owner": "team-web",
        "note": "locale defaults belong to the web team",
    }
    code, out, _ = cli("investigate", *junit)
    assert "context bundle: no" in out and "No context bundle" in out


def test_yaml_context(files, tmp_path):
    import yaml

    s, junit = files
    ctx = json.loads((s / "context.json").read_text())
    (tmp_path / "c.yaml").write_text(yaml.safe_dump(ctx), encoding="utf-8")
    _, out_yaml, _ = cli("investigate", *junit, "-c", str(tmp_path / "c.yaml"), "-f", "json")
    _, out_json, _ = cli("investigate", *junit, "-c", str(s / "context.json"), "-f", "json")
    assert json.loads(out_yaml) == json.loads(out_json)


def test_pause_and_resume(files, tmp_path):
    s, junit = files
    state = tmp_path / "state.json"
    code, out, _ = cli(
        "investigate",
        *junit,
        "-c",
        str(s / "context.json"),
        "--review",
        "pause",
        "--state",
        str(state),
    )
    assert code == 3 and out.startswith("Paused at human_review: 7 draft(s) need review.")
    code, out, _ = cli("resume", str(state), "--approve-all", "--fail-on", "never")
    assert code == 0 and out.rstrip().endswith("(0 waiting for review)")
    code, out, _ = cli("resume", str(state), "--reject", "D01,D02", "--approve", "D04")
    assert (
        "3 waiting for review" not in out
        and "D01 bug [high] owner team-pricing: rejected by reviewer" in out
    )
    code, out, _ = cli(
        "resume", str(state), "--decisions", str(s / "decisions.json"), "--reject-all"
    )
    assert "0 waiting for review" in out
    code, out, _ = cli("investigate", *junit, "-c", str(s / "context.json"), "--review", "pause",
                       "--decisions", str(s / "decisions.json"), "--state", str(tmp_path / "none.json"))  # fmt: skip
    assert code == 1 and not (tmp_path / "none.json").exists()


def test_interactive_review(files):
    s, junit = files
    answers = "a\nx\nr\ne\nhigh\n\nNew title\ns\n"
    code, out, err = cli(
        "investigate",
        *junit,
        "-c",
        str(s / "context.json"),
        "--review",
        "interactive",
        stdin=answers,
    )
    assert "7 draft(s) need review" in err
    assert "D01 bug [high] owner team-pricing: ready to file (approved by reviewer)" in out
    assert "D02 bug [medium] owner team-payments: rejected by reviewer" in out
    assert "New title" in out and "severity low -> high" in out
    code, out, err = cli(
        "investigate", *junit, "-c", str(s / "context.json"), "--review", "interactive", stdin=""
    )
    assert "7 waiting for review" in out


def test_inspect(files):
    s, junit = files
    code, out, _ = cli("inspect")
    assert code == 0 and "Fingerprint clusters" in out and "C08" in out
    code, out, _ = cli("inspect", *junit, "-c", str(s / "context.json"), "-f", "json")
    assert len(json.loads(out)["clusters"]) == 8


def test_inspect_green(tmp_path):
    p = tmp_path / "g.xml"
    p.write_text(suite(tc("a")), encoding="utf-8")
    code, out, _ = cli("inspect", str(p))
    assert "No failing tests." in out and "note: No context bundle" in out


def test_graph_and_version():
    code, out, _ = cli("graph")
    assert code == 0 and "human_review" in out
    code, _, _ = cli("--version")
    assert code == 0


def test_errors_exit_2(tmp_path, files):
    s, junit = files
    bad = tmp_path / "bad.xml"
    bad.write_text("<testsuite>", encoding="utf-8")
    code, _, err = cli("investigate", str(bad))
    assert code == 2 and "not well-formed XML" in err
    code, _, err = cli("investigate", str(tmp_path / "missing.xml"))
    assert code == 2 and "cannot read JUnit report" in err
    (tmp_path / "d.json").write_text("{x", encoding="utf-8")
    code, _, err = cli("investigate", *junit, "--decisions", str(tmp_path / "d.json"))
    assert code == 2 and "not valid JSON" in err
    code, _, err = cli("investigate", *junit, "--decisions", str(tmp_path / "nope.json"))
    assert code == 2 and "cannot read decisions file" in err
    code, _, err = cli("investigate", *junit, "--review", "pause", "--model", "openai:x")
    assert code == 2 and "built-in rules only" in err
    code, _, err = cli("investigate", *junit, "--model", "openai")
    assert code == 2 and "provider:model" in err
    (tmp_path / "s.json").write_text('{"tool": "other"}', encoding="utf-8")
    code, _, err = cli("resume", str(tmp_path / "s.json"))
    assert code == 2 and "not a saved failsleuth review" in err
    code, _, _ = cli("investigate")
    assert code == 2


def test_model_flag_uses_the_writer(files, monkeypatch):
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    import failsleuth.cli as cli_mod

    s, junit = files
    monkeypatch.setattr(
        cli_mod,
        "load_chat_model",
        lambda spec: FakeListChatModel(responses=['{"summary": "S."}'] * 8),
    )
    code, out, _ = cli(
        "investigate", *junit, "-c", str(s / "context.json"), "--model", "fake:model", "-f", "json"
    )
    assert json.loads(out)["options"]["writer"] == "model:fake:model"


def test_github_summary_green(tmp_path):
    p = tmp_path / "g.xml"
    p.write_text(suite(tc("a"), tc("b", fail("TimeoutError: timed out"))), encoding="utf-8")
    code, out, _ = cli("investigate", str(p), "-f", "github")
    assert code == 1 and "| C01 | flaky 0.50 | 1 |" in out
    p.write_text(suite(tc("a")), encoding="utf-8")
    code, out, _ = cli("investigate", str(p), "-f", "github")
    assert code == 0 and out.startswith("### failsleuth: GREEN: no failures in 1 test")
