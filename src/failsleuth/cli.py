"""Command line: failsleuth investigate | resume | demo | inspect | sample | graph."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Optional, TextIO

from . import __version__
from .drafts import EDITABLE, normalize_decisions
from .errors import InputError
from .fingerprint import cluster_failures
from .graph import investigate, mermaid, options_with_defaults, pause, resume
from .inputs import as_inputs, load_inputs
from .report import RENDERERS
from .sample import DECISIONS, write_sample
from .sample import inputs as sample_inputs
from .writer import ChatModelWriter, load_chat_model

EXIT_OK, EXIT_FAIL, EXIT_INPUT, EXIT_PAUSED = 0, 1, 2, 3


def _read_json(path: str, what: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise InputError(f"cannot read {what} {path}: {exc.strerror or exc}") from None
    except ValueError as exc:
        raise InputError(f"{what} {path} is not valid JSON: {exc}") from None


def _describe(item: dict[str, Any]) -> str:
    return (
        f"{item['draft']} {item['kind']} [{item['severity']}] owner {item['owner']}: {item['title']}\n"
        f"    {item['classification']}, {item['tests']} test(s); {item['reason']}"
    )


def interactive_reviewer(stdin: TextIO, stderr: TextIO) -> Callable[[dict[str, Any]], Any]:
    def ask(prompt: str) -> Optional[str]:
        stderr.write(prompt)
        stderr.flush()
        line = stdin.readline()
        return None if not line else line.strip()

    def review(payload: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        items = payload["pending"]
        stderr.write(f"\n{len(items)} draft(s) need review ({payload['question']}).\n")
        for item in items:
            stderr.write("\n" + _describe(item) + "\n")
            while True:
                answer = ask("  [a]pprove, [r]eject, [e]dit or [s]kip? ")
                if answer is None:
                    stderr.write("\n")
                    return out
                answer = answer.lower()[:1]
                if answer in ("a", "r", "e", "s"):
                    break
            if answer == "a":
                out[item["draft"]] = "approve"
            elif answer == "r":
                out[item["draft"]] = "reject"
            elif answer == "e":
                edit: dict[str, Any] = {"decision": "edit"}
                for field in EDITABLE:
                    value = ask(f"  new {field} (blank keeps {item[field]}): ")
                    if value:
                        edit[field] = value
                out[item["draft"]] = edit
        return out

    return review


def _options(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "fail_on": getattr(args, "fail_on", None),
        "history_min": getattr(args, "history_min", None),
    }


def _flags_answer(args: argparse.Namespace, pending: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    if args.approve_all:
        out.update({p: "approve" for p in pending})
    if args.reject_all:
        out.update({p: "reject" for p in pending})
    for flag, word in ((args.approve, "approve"), (args.reject, "reject")):
        for key in (flag or "").split(","):
            if key.strip():
                out[key.strip()] = word
    return out


def _emit(report: dict[str, Any], args: argparse.Namespace, stdout: TextIO) -> int:
    stdout.write(RENDERERS[args.format](report))
    for fmt in ("json", "markdown", "github"):
        path = getattr(args, f"{fmt}_out", None)
        if path:
            mode = "a" if fmt == "github" else "w"
            with open(path, mode, encoding="utf-8") as fh:
                fh.write(RENDERERS[fmt](report))
    if getattr(args, "save_decisions", None):
        saved: dict[str, Any] = {}
        for entry in report["review"]:
            if entry["decision"] == "edit":
                saved[entry["draft"]] = {
                    "decision": "edit",
                    **{k: v[1] for k, v in entry["changes"].items()},
                }
                if entry["note"]:
                    saved[entry["draft"]]["note"] = entry["note"]
            else:
                saved[entry["draft"]] = entry["decision"]
        Path(args.save_decisions).write_text(
            json.dumps({"decisions": saved}, indent=2) + "\n", encoding="utf-8"
        )
    return EXIT_FAIL if report["summary"]["fail"] else EXIT_OK


def cmd_investigate(args: argparse.Namespace, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    data = as_inputs(args.junit, args.context)
    decisions = _read_json(args.decisions, "decisions file") if args.decisions else None
    opts = _options(args)
    if args.review == "pause":
        if args.model:
            raise InputError("--review pause works with the built-in rules only")
        payload, out = pause(data, decisions=decisions, options=opts, thread_id=args.thread_id)
        if payload is None:
            return _emit(out, args, stdout)
        saved = {
            "tool": "failsleuth",
            "version": __version__,
            "thread_id": args.thread_id,
            "options": {k: v for k, v in options_with_defaults(opts).items() if k != "review"},
            "decisions": out["decisions"],
            "inputs": out["inputs"],
            "pending": payload["pending"],
        }
        Path(args.state).write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
        stdout.write(f"Paused at human_review: {len(payload['pending'])} draft(s) need review.\n")
        for item in payload["pending"]:
            stdout.write(_describe(item) + "\n")
        stdout.write(
            f"\nSaved {args.state}. Resume with: failsleuth resume {args.state} "
            "--decisions answers.json (or --approve-all, --reject-all, --approve D01,D02)\n"
        )
        return EXIT_PAUSED
    writer = None
    if args.model:
        try:
            writer = ChatModelWriter(load_chat_model(args.model), name=f"model:{args.model}")
        except ValueError as exc:
            raise InputError(str(exc)) from None
    reviewer = interactive_reviewer(stdin, stderr) if args.review == "interactive" else None
    report = investigate(
        data["junit"],
        data["context"],
        decisions=decisions,
        reviewer=reviewer,
        writer=writer,
        thread_id=args.thread_id,
        options=opts,
    )
    return _emit(report, args, stdout)


def cmd_resume(args: argparse.Namespace, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    saved = _read_json(args.state, "saved review")
    if not isinstance(saved, dict) or saved.get("tool") != "failsleuth" or "inputs" not in saved:
        raise InputError(f"{args.state} is not a saved failsleuth review")
    pending = [p["draft"] for p in saved.get("pending") or []]
    answer: dict[str, Any] = {}
    if args.decisions:
        answer.update(normalize_decisions(_read_json(args.decisions, "decisions file")))
    answer.update(_flags_answer(args, pending))
    if args.fail_on:
        saved = {**saved, "options": {**saved.get("options", {}), "fail_on": args.fail_on}}
    return _emit(resume(saved, answer), args, stdout)


def cmd_demo(args: argparse.Namespace, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    data = sample_inputs()
    decisions = None if (args.no_decisions or args.approve_all or args.reject_all) else DECISIONS
    reviewer = None
    if args.approve_all or args.reject_all:
        word = "approve" if args.approve_all else "reject"

        def reviewer(payload: dict[str, Any]) -> dict[str, str]:
            return {p["draft"]: word for p in payload["pending"]}

    report = investigate(
        data["junit"],
        data["context"],
        decisions=decisions,
        reviewer=reviewer,
        options=_options(args),
    )
    return _emit(report, args, stdout)


def cmd_inspect(args: argparse.Namespace, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    data = sample_inputs() if not args.junit else as_inputs(args.junit, args.context)
    warnings: list[str] = []
    loaded = load_inputs(data, warnings)
    clusters = cluster_failures(loaded["tests"])
    if args.format == "json":
        stdout.write(
            json.dumps({"run": loaded["run"], "tests": loaded["tests"], "clusters": clusters,
                        "notes": loaded["notes"], "warnings": warnings}, indent=2) + "\n"
        )  # fmt: skip
        return EXIT_OK
    tests = loaded["tests"]
    counts: dict[str, int] = {}
    for t in tests:
        counts[t["status"]] = counts.get(t["status"], 0) + 1
    out = [
        f"{len(tests)} tests from {', '.join(loaded['run']['reports'])}: "
        + ", ".join(f"{v} {k}" for k, v in counts.items()),
    ]
    if clusters:
        out += ["", "Fingerprint clusters"]
        for c in clusters:
            where = f" at {c['where']}" if c["where"] else ""
            out.append(
                f"  {c['id']} {c['fingerprint']} {len(c['tests'])} test(s): {c['type']}{where}"
            )
            out.append(f"      {c['message']}")
            for t in c["tests"]:
                out.append(f"      - {t}")
    else:
        out += ["", "No failing tests."]
    for w in loaded["notes"] + warnings:
        out.append(f"note: {w}")
    stdout.write("\n".join(out) + "\n")
    return EXIT_OK


def cmd_sample(args: argparse.Namespace, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    for p in write_sample(args.output):
        stderr.write(f"wrote {p}\n")
    return EXIT_OK


def cmd_graph(args: argparse.Namespace, stdin: TextIO, stdout: TextIO, stderr: TextIO) -> int:
    stdout.write(mermaid())
    return EXIT_OK


def _outputs(p: argparse.ArgumentParser) -> None:
    p.add_argument("-f", "--format", choices=sorted(RENDERERS), default="text")
    p.add_argument("--json", dest="json_out", metavar="PATH", help="also write the JSON report")
    p.add_argument("--markdown", dest="markdown_out", metavar="PATH", help="also write Markdown")
    p.add_argument("--github-summary", dest="github_out", metavar="PATH",
                   help='append a compact Markdown summary, e.g. "$GITHUB_STEP_SUMMARY"')  # fmt: skip
    p.add_argument("--fail-on", choices=["any", "regression", "never"],
                   help="exit 1 on any failing test (default), only on regressions, or never")  # fmt: skip


def _history(p: argparse.ArgumentParser) -> None:
    p.add_argument("--history-min", type=int,
                   help="earlier green runs needed to call a test's history green (default 3)")  # fmt: skip


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="failsleuth",
        description="Investigate a failed CI test run: cluster failures, classify them, find the suspect commit and draft reviewed bug reports.",
    )
    ap.add_argument("--version", action="version", version=f"failsleuth {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    t = sub.add_parser("investigate", help="investigate JUnit XML reports")
    t.add_argument("junit", nargs="+", help="one or more JUnit XML files")
    t.add_argument("-c", "--context", metavar="PATH", help="context bundle (JSON or YAML)")
    t.add_argument("--decisions", metavar="PATH", help="approve/reject/edit drafts up front")
    t.add_argument("--review", choices=["none", "interactive", "pause"], default="none",
                   help="ask on the terminal, or save the paused run for 'failsleuth resume'")  # fmt: skip
    t.add_argument(
        "--state", default="failsleuth-review.json", help="where --review pause saves the run"
    )
    t.add_argument("--save-decisions", metavar="PATH", help="write this run's decisions")
    t.add_argument(
        "--model", metavar="PROVIDER:MODEL", help="let a chat model reword the draft summaries"
    )
    t.add_argument("--thread-id", default="failsleuth", help=argparse.SUPPRESS)
    _history(t)
    _outputs(t)
    t.set_defaults(func=cmd_investigate)

    r = sub.add_parser("resume", help="answer a run saved with --review pause")
    r.add_argument("state", help="the file written by --review pause")
    r.add_argument("--decisions", metavar="PATH")
    r.add_argument("--approve-all", action="store_true")
    r.add_argument("--reject-all", action="store_true")
    r.add_argument("--approve", metavar="IDS", help="comma-separated draft ids")
    r.add_argument("--reject", metavar="IDS", help="comma-separated draft ids")
    r.add_argument("--save-decisions", metavar="PATH")
    _outputs(r)
    r.set_defaults(func=cmd_resume)

    d = sub.add_parser("demo", help="investigate the bundled sample CI run")
    g = d.add_mutually_exclusive_group()
    g.add_argument(
        "--no-decisions", action="store_true", help="leave the drafts waiting for review"
    )
    g.add_argument("--approve-all", action="store_true")
    g.add_argument("--reject-all", action="store_true")
    _history(d)
    _outputs(d)
    d.set_defaults(func=cmd_demo)

    i = sub.add_parser(
        "inspect", help="show parsed tests and fingerprint clusters, no classification"
    )
    i.add_argument("junit", nargs="*", help="JUnit XML files (default: the bundled sample)")
    i.add_argument("-c", "--context", metavar="PATH")
    i.add_argument("-f", "--format", choices=["text", "json"], default="text")
    i.set_defaults(func=cmd_inspect)

    s = sub.add_parser(
        "sample", help="write the sample reports, context, decisions and expected results"
    )
    s.add_argument("-o", "--output", default="failsleuth-sample")
    s.set_defaults(func=cmd_sample)

    gr = sub.add_parser("graph", help="print the LangGraph workflow as Mermaid")
    gr.set_defaults(func=cmd_graph)
    return ap


def main(
    argv: Optional[list[str]] = None,
    stdin: Optional[TextIO] = None,
    stdout: Optional[TextIO] = None,
    stderr: Optional[TextIO] = None,
) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    try:
        args = parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    try:
        return args.func(args, stdin, stdout, stderr)
    except InputError as exc:
        stderr.write(f"failsleuth: error: {exc}\n")
        return EXIT_INPUT
