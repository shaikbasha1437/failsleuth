"""Render an investigation report as text, Markdown, a GitHub job summary or JSON."""

from __future__ import annotations

import json
from typing import Any

from .classify import CLASSES
from .util import fmt2, plural

DECIDED = {"approve": "approved", "edit": "edited", "reject": "rejected"}
STATUS = {
    "ready_to_file": "ready to file",
    "draft": "draft, waiting for review",
    "rejected": "rejected",
}


def _classes(by_class: dict[str, int]) -> str:
    parts = [f"{by_class[k]} {k}" for k in CLASSES if by_class.get(k)]
    return f" ({', '.join(parts)})" if parts else ""


def _list(items: list[str], n: int = 4) -> str:
    if len(items) <= n:
        return ", ".join(items)
    return ", ".join(items[:n]) + f" and {len(items) - n} more"


def status_line(report: dict[str, Any]) -> str:
    s = report["summary"]
    if s["status"] == "green":
        return f"GREEN: no failures in {plural(s['tests'], 'test')}"
    head = "FAIL" if s["fail"] else "OK"
    return (
        f"{head}: {plural(s['failing'], 'failing test')} in {plural(s['clusters'], 'cluster')}; "
        f"{plural(s['drafts'], 'draft')}, {s['ready']} ready to file, {s['rejected']} rejected "
        f"({s['pending']} waiting for review)"
    )


def run_line(run: dict[str, Any]) -> str:
    parts = [run.get("pipeline") or "CI run"]
    if run.get("branch"):
        parts.append(f"branch {run['branch']}")
    if run.get("commit"):
        parts.append(f"commit {run['commit']}")
    head = f"Run {run['id']}: " if run.get("id") else "Run: "
    return head + ", ".join(parts)


def tests_line(s: dict[str, Any]) -> str:
    return (
        f"Tests: {s['tests']} total, {s['passed']} passed, {s['failed']} failed, {s['errors']} errors, "
        f"{s['skipped']} skipped, {s['passed_on_retry']} passed on retry"
    )


def draft_status(d: dict[str, Any]) -> str:
    text = STATUS[d["status"]]
    if d["decided_by"] == "policy":
        return text + " (known flaky; no review needed)"
    if d["decision"] == "reject":
        return f"{text} by {d['decided_by']}"
    if d["decision"]:
        return f"{text} ({DECIDED[d['decision']]} by {d['decided_by']})"
    return text


def _changes(d: dict[str, Any]) -> str:
    return "; ".join(f"{k} {v[0]} -> {v[1]}" for k, v in d["changes"].items())


def suspect_text(c: dict[str, Any]) -> str:
    s = c["suspect"]
    team = f", {s['team']}" if s["team"] else ""
    return f'{s["sha"]} by {s["author"]} "{s["message"]}" (score {s["score"]}{team})'


def others(c: dict[str, Any]) -> list[dict[str, Any]]:
    sha = c["suspect"]["sha"] if c["suspect"] else None
    return [x for x in c["candidates"] if x["sha"] != sha]


def render_text(report: dict[str, Any]) -> str:
    s = report["summary"]
    run = report["run"]
    lines = [
        f"failsleuth {report['version']}",
        run_line(run),
        f"Reports: {', '.join(run['reports'])}; context bundle: {'yes' if run['context'] else 'no'}",
        tests_line(s),
    ]
    if s["clusters"]:
        lines.append(
            f"Clusters: {s['clusters']}{_classes(s['by_class'])} covering {plural(s['analyzed'], 'test')}"
        )
        lines += ["", "Clusters"]
        for c in report["clusters"]:
            where = f" at {c['where']}" if c["where"] else ""
            lines.append(
                f"  {c['id']} {c['classification']} {fmt2(c['confidence'])}, "
                f"{plural(len(c['tests']), 'test')}: {c['type']}{where}"
            )
            lines.append(f"      {c['message']}")
            lines.append(f"      fingerprint {c['fingerprint']}")
            if c["suspect"]:
                lines.append(f"      suspect: {suspect_text(c)}")
            rest = others(c)
            if rest:
                lines.append(
                    "      other candidates: "
                    + ", ".join(f"{x['sha']} by {x['author']} (score {x['score']})" for x in rest)
                )
            for e in c["evidence"]:
                lines.append(f"      - {e}")
            lines.append(f"      tests: {_list(c['tests'])}")
    if report["drafts"]:
        lines += ["", "Drafts (nothing is filed; these are drafts for a person to file)"]
        for d in report["drafts"]:
            lines.append(
                f"  {d['id']} {d['kind']} [{d['severity']}] owner {d['owner']}: {draft_status(d)}"
            )
            lines.append(f"      {d['title']}")
            lines.append(f"      {d['summary']}")
            lines.append(f"      next: {d['suggestion']}")
            lines.append(f"      repro: {'; '.join(d['repro'])}")
            if d["changes"]:
                lines.append(f"      changes: {_changes(d)}")
            if d["note"]:
                lines.append(f"      note: {d['note']}")
            if d["status"] == "draft" and d["review_reason"]:
                lines.append(f"      waiting: {d['review_reason']}")
    if report["notes"]:
        lines += ["", "Notes"] + [f"  - {n}" for n in report["notes"]]
    if report["warnings"]:
        lines += ["", "Warnings"] + [f"  - {w}" for w in report["warnings"]]
    lines += ["", status_line(report)]
    return "\n".join(lines) + "\n"


def code(s: str) -> str:
    return "`" + s.replace("`", "'") + "`"


def cell(s: str) -> str:
    return s.replace("|", "\\|")


def _md_clusters(report: dict[str, Any]) -> list[str]:
    out = [
        "| Cluster | Class | Confidence | Tests | Signature | Suspect |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for c in report["clusters"]:
        sig = code(c["type"]) + (" at " + code(c["where"]) if c["where"] else "")
        sus = f"{code(c['suspect']['sha'])} {c['suspect']['author']}" if c["suspect"] else ""
        out.append(
            f"| {c['id']} | {c['classification']} | {fmt2(c['confidence'])} | {len(c['tests'])} "
            f"| {cell(sig)} | {cell(sus)} |"
        )
    return out


def render_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    run = report["run"]
    lines = [
        f"## failsleuth: {status_line(report)}",
        "",
        f"{run_line(run)}. Reports: {', '.join(code(r) for r in run['reports'])}. {tests_line(s)}.",
    ]
    if s["clusters"]:
        lines += ["", f"### Clusters{_classes(s['by_class'])}", ""] + _md_clusters(report)
        for c in report["clusters"]:
            lines += ["", f"#### {c['id']} {c['classification']}: {code(c['message'])}", ""]
            if c["suspect"]:
                lines.append(f"- **Suspect commit:** {suspect_text(c)}")
            rest = others(c)
            if rest:
                lines.append(
                    "- **Other candidates:** "
                    + ", ".join(f"{code(x['sha'])} (score {x['score']})" for x in rest)
                )
            lines.append(f"- **Evidence:** {'; '.join(c['evidence'])}")
            lines.append(f"- **Tests:** {', '.join(code(t) for t in c['tests'])}")
    if report["drafts"]:
        lines += ["", "### Drafts", "", "Nothing is filed; these are drafts for a person to file."]
        for d in report["drafts"]:
            lines += [
                "",
                f"#### {d['id']} {d['kind']} ({d['severity']}, {d['owner']}): {d['title']}",
                "",
                f"*Status: {draft_status(d)}*",
                "",
                d["summary"],
                "",
                f"- **Next step:** {d['suggestion']}",
                f"- **Repro:** {'; '.join(code(r) for r in d['repro'])}",
            ]
            if d["changes"]:
                lines.append(f"- **Changes:** {_changes(d)}")
            if d["note"]:
                lines.append(f"- **Note:** {d['note']}")
    if report["notes"]:
        lines += ["", "### Notes", ""] + [f"- {n}" for n in report["notes"]]
    if report["warnings"]:
        lines += ["", "### Warnings", ""] + [f"- {w}" for w in report["warnings"]]
    return "\n".join(lines) + "\n"


def render_github(report: dict[str, Any]) -> str:
    """A compact Markdown summary for $GITHUB_STEP_SUMMARY."""
    s = report["summary"]
    lines = [f"### failsleuth: {status_line(report)}", "", tests_line(s) + "."]
    if s["clusters"]:
        lines += [
            "",
            "| Cluster | Class | Tests | Suspect | Draft |",
            "| --- | --- | --- | --- | --- |",
        ]
        drafts = {d["cluster"]: d for d in report["drafts"]}
        for c in report["clusters"]:
            d = drafts.get(c["id"])
            sus = code(c["suspect"]["sha"]) if c["suspect"] else ""
            dr = f"{d['id']} {d['kind']}, {STATUS[d['status']]}" if d else ""
            lines.append(
                f"| {c['id']} | {c['classification']} {fmt2(c['confidence'])} | {len(c['tests'])} "
                f"| {sus} | {cell(dr)} |"
            )
        for d in report["drafts"]:
            lines += [
                "",
                f"<details><summary>{d['id']} {d['kind']} ({d['severity']}): {cell(d['title'])}</summary>",
                "",
                d["summary"],
                "",
                f"- Owner: {d['owner']}",
                f"- Next step: {d['suggestion']}",
                f"- Tests: {', '.join(code(t) for t in d['tests'])}",
                "",
                "</details>",
            ]
    return "\n".join(lines) + "\n"


def render_json(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


RENDERERS = {
    "text": render_text,
    "markdown": render_markdown,
    "github": render_github,
    "json": render_json,
}
