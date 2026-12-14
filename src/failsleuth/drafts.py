"""Draft bug reports, infra tickets and quarantine requests, and apply review decisions."""

from __future__ import annotations

from typing import Any

from .errors import InputError
from .util import basename, owner_for, plural, trunc

KIND = {
    "regression": "bug",
    "test_data": "bug",
    "environment": "infra_ticket",
    "flaky": "quarantine",
    "unknown": "investigate",
}
KIND_LABEL = {
    "bug": "Bug report",
    "infra_ticket": "Infra ticket",
    "quarantine": "Quarantine",
    "investigate": "Investigation",
}
SEVERITIES = ("low", "medium", "high", "critical")
WORDS = {
    "approve": "approve", "approved": "approve", "yes": "approve", "y": "approve", "ok": "approve",
    "reject": "reject", "rejected": "reject", "no": "reject", "n": "reject",
    "edit": "edit", "edited": "edit", "modify": "edit",
}  # fmt: skip
EDITABLE = ("severity", "owner", "title")
DEFAULT_INFRA_OWNER = "ci-infra"


def _spot(cluster: dict[str, Any], first_test: str) -> str:
    if cluster["app_func"]:
        return cluster["app_func"]
    if cluster["app_path"]:
        return basename(cluster["app_path"])
    return first_test


def _repro_test(tid: str, file: str) -> str:
    if "::" in tid and file.endswith(".py"):
        return f'pytest "{tid}"'
    return f"rerun {tid}"


def _files(files: list[str]) -> str:
    if len(files) <= 3:
        return ", ".join(files)
    return ", ".join(files[:3]) + f" and {len(files) - 3} more"


def rule_draft(
    n: int, cluster: dict[str, Any], by_id: dict[str, Any], ctx: dict[str, Any]
) -> dict[str, Any]:
    cls = cluster["classification"]
    kind = KIND[cls]
    tests = cluster["tests"]
    recs = [by_id[t] for t in tests]
    count = len(tests)
    first = recs[0]
    ctype = cluster["type"]
    example = trunc(cluster["example"], 120).rstrip(".")
    verb = "fails" if count == 1 else "fail"
    owners = ctx["owners"]
    env = ctx["environment"]
    sus = cluster["suspect"]
    spot = _spot(cluster, first["name"])
    test_owner = owner_for(first["file"], owners) if first["file"] else None
    app_owner = owner_for(cluster["app_path"], owners) if cluster["app_path"] else None
    repro = [_repro_test(r["id"], r["file"]) for r in recs[:3]]
    if cls == "regression":
        title = f"{ctype} in {spot}" + (f" after {sus['sha']}" if sus else "")
        summary = f"{plural(count, 'test')} started failing with {ctype}: {example}."
        if cluster["app_frame"]:
            summary += f" The stack ends in {cluster['app_frame']}."
        if sus:
            summary += (
                f' Commit {sus["sha"]} by {sus["author"]} ("{sus["message"]}") changed '
                f"{_files(sus['files'])}, which {'is' if len(sus['files']) == 1 else 'are'} in the failing stack or test files."
            )
            suggestion = f"Fix or revert {sus['sha']}, then rerun the affected tests."
            repro.append(
                f"git checkout {sus['sha']}~1 and rerun: the tests should pass before {sus['sha']}"
            )
        else:
            suggestion = f"Find the change that broke {spot}."
        owner = (sus and sus["team"]) or app_owner or test_owner or "unowned"
        severity = "high" if count >= 3 else "medium"
    elif cls == "test_data":
        title = f"Test data collision: {cluster['signal']} in {spot}"
        summary = (
            f"{plural(count, 'test')} {verb} with {ctype}: {example}. The {cluster['signal']} "
            "points at shared or colliding test data, not product code."
        )
        if sus:
            summary += f' Commit {sus["sha"]} by {sus["author"]} ("{sus["message"]}") changed {_files(sus["files"])}.'
        suggestion = "Give each test its own data (unique values per test, or a rollback per test), then rerun them together."
        repro.append(
            "run these tests in one session to reproduce the collision; alone each one may pass"
        )
        owner = (sus and sus["team"]) or test_owner or app_owner or "unowned"
        severity = "medium"
    elif cls == "environment":
        subject = None
        if cluster["services"]:
            subject = cluster["services"][0].split(":")[0]
        elif cluster["lib_frame"]:
            parts = cluster["lib_frame"].split("/")
            subject = parts[1] if len(parts) > 1 else parts[0]
        title = f"CI environment: {cluster['signal']}" + (f" ({subject})" if subject else "")
        runner = env["runner"]
        summary = (
            f"{plural(count, 'test')} in {plural(len(cluster['test_files']), 'file')} {verb} with {ctype}: {example}. "
            f"This is a {cluster['signal']} on the CI runner{' ' + runner if runner else ''}, not a product bug."
        )
        if cluster["services"]:
            summary += f" The environment reports {', '.join(cluster['services'])}."
        suggestion = f"Restore {subject or 'the environment'} on the runner and rerun the job; no code change is needed."
        repro.append(
            f"check {subject or 'the environment'} on {runner or 'the runner'} before rerunning"
        )
        owner = env["owner"] or DEFAULT_INFRA_OWNER
        severity = "high" if count >= 5 else "medium"
    elif cls == "flaky":
        title = (
            f"Quarantine flaky test {first['name']}"
            if count == 1
            else (f"Quarantine {count} flaky tests ({first['name']} and {count - 1} more)")
        )
        if any(k == "intermittent" for k in cluster["history"]):
            why = "failed intermittently in earlier runs"
        elif any(r["status"] == "passed_on_retry" for r in recs):
            why = "passed on retry"
        else:
            why = "failed with a timing signature"
        summary = (
            f"{plural(count, 'test')} {why} ({ctype}: {example}). Quarantine keeps the pipeline "
            "green while the owner fixes it; do not delete the test."
        )
        owner = test_owner or app_owner or "unowned"
        suggestion = (
            f"Mark it flaky or move it to the quarantine job, and open a fix ticket for {owner}."
        )
        repro.append("rerun it 20 times in a loop to measure the flake rate")
        severity = "low"
    else:
        title = f"Investigate {ctype} in {spot}"
        summary = f"{plural(count, 'test')} {verb} with {ctype}: {example}. No rule matched, so this needs a person to look at it."
        suggestion = "Read the failure and assign an owner."
        owner = app_owner or test_owner or "unowned"
        severity = "low"
    known_flaky = kind == "quarantine" and all(k == "intermittent" for k in cluster["history"])
    if known_flaky:
        reason = None
    elif kind == "quarantine":
        reason = "quarantining a test that was stable before this run"
    else:
        reason = f"{KIND_LABEL[kind]} drafts are reviewed before they are marked ready to file"
    return {
        "id": f"D{n:02d}",
        "cluster": cluster["id"],
        "kind": kind,
        "classification": cls,
        "title": title,
        "summary": summary,
        "severity": severity,
        "owner": owner,
        "tests": list(tests),
        "evidence": list(cluster["evidence"]),
        "suspect": {k: sus[k] for k in ("sha", "author", "message")} if sus else None,
        "suggestion": suggestion,
        "repro": repro,
        "needs_review": not known_flaky,
        "review_reason": reason,
        "status": "auto" if known_flaky else "pending",
        "decision": None,
        "decided_by": "policy" if known_flaky else None,
        "note": "",
        "changes": {},
        "writer": "rules",
    }


def normalize_decisions(raw: Any) -> dict[str, Any]:
    if raw is None:
        return {}
    if isinstance(raw, dict) and "decisions" in raw:
        raw = raw["decisions"]
        if raw is None:
            return {}
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, list):
        out: dict[str, Any] = {}
        for item in raw:
            if not isinstance(item, dict):
                raise InputError("each decision in a list must be an object with a draft id")
            did = item.get("draft", item.get("id"))
            if not isinstance(did, str) or not did:
                raise InputError("each decision in a list needs a draft id")
            out[did] = {k: v for k, v in item.items() if k not in ("draft", "id")}
        return out
    raise InputError("decisions must be an object or a list")


def apply_decisions(
    drafts: list[dict[str, Any]], decisions: dict[str, Any], by: str, warnings: list[str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    out: list[dict[str, Any]] = []
    log: list[dict[str, Any]] = []
    for d in drafts:
        if d["id"] not in decisions:
            out.append(d)
            continue
        raw = decisions[d["id"]]
        extra: dict[str, Any] = raw if isinstance(raw, dict) else {}
        word = raw if isinstance(raw, str) else extra.get("decision")
        decision = WORDS.get(word.strip(" \t").lower()) if isinstance(word, str) else None
        if decision is None and word is None and any(extra.get(f) is not None for f in EDITABLE):
            decision = "edit"
        if decision is None:
            warnings.append(f"{by}: unknown decision for {d['id']}; use approve, reject or edit")
            out.append(d)
            continue
        changes: dict[str, list[str]] = {}
        bad = False
        if decision == "edit":
            for field in EDITABLE:
                v = extra.get(field)
                if v is None:
                    continue
                if not isinstance(v, str) or not v.strip(" \t"):
                    warnings.append(f"{by}: {field} for {d['id']} must be a non-empty string")
                    bad = True
                    continue
                v = v.strip(" \t")
                if field == "severity":
                    v = v.lower()
                    if v not in SEVERITIES:
                        warnings.append(
                            f"{by}: severity for {d['id']} must be low, medium, high or critical"
                        )
                        bad = True
                        continue
                if v != d[field]:
                    changes[field] = [d[field], v]
            if bad:
                out.append(d)
                continue
            if not changes:
                warnings.append(f"{by}: edit for {d['id']} changes nothing; treated as approve")
                decision = "approve"
        note = extra.get("note")
        note = note.strip(" \t") if isinstance(note, str) else ""
        status = {"approve": "approved", "edit": "edited", "reject": "rejected"}[decision]
        new = {**d, "status": status, "decision": decision, "decided_by": by, "note": note}
        new["changes"] = {**d["changes"], **changes}
        for field, (_old, value) in changes.items():
            new[field] = value
        out.append(new)
        log.append(
            {"draft": d["id"], "decision": decision, "by": by, "note": note, "changes": changes}
        )
    known = {d["id"] for d in drafts}
    for k in sorted(k for k in decisions if k not in known):
        warnings.append(f"{by}: no draft {k}; ignored")
    return out, log


FINAL = {"pending": "draft", "auto": "ready_to_file", "approved": "ready_to_file",
         "edited": "ready_to_file", "rejected": "rejected"}  # fmt: skip


def finalize(drafts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**d, "status": FINAL[d["status"]]} for d in drafts]
