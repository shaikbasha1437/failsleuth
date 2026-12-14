"""Classify clusters (regression, flaky, environment, test_data, unknown) and attribute commits."""

from __future__ import annotations

import re
from typing import Any

from .context import GOOD_STATUS
from .util import dirname, owner_for, plural

ENV = [
    ("connection refused", r"connection refused|econnrefused|error 111"),
    ("DNS failure", r"name or service not known|temporary failure in name resolution|getaddrinfo|could not resolve host|nodename nor servname"),
    ("out of memory", r"out of memory|outofmemory|memoryerror|cannot allocate memory|oomkilled|killed by signal 9"),
    ("disk full", r"no space left on device|disk full|enospc"),
    ("missing browser", r"executable doesn't exist|browser (?:is )?not (?:installed|found)|chromedriver|geckodriver|failed to launch (?:the )?browser"),
    ("unavailable service", r"service unavailable|503 service|connection reset by peer|server closed the connection unexpectedly"),
    ("job timeout", r"exceeded the maximum execution time|job (?:was )?cancelled after|job timed out"),
]  # fmt: skip
DATA = [
    ("unique constraint", r"duplicate key|unique constraint|uniqueviolation|integrityerror"),
    ("missing fixture", r"fixture '[^']+' not found"),
    ("missing test record", r"doesnotexist|matching query does not exist|no such (?:row|record)|record not found|no row was found"),
    ("seed data", r"seed data|seeded"),
]  # fmt: skip
TIMING = [
    ("timeout", r"timed out|timeouterror|timeout expired|deadline exceeded"),
    ("async", r"asyncio|event loop|wait_for"),
    ("race", r"race condition|flaky|intermittent|sleep\("),
]  # fmt: skip
CLASSES = ("regression", "flaky", "environment", "test_data", "unknown")
_TABLES = {
    name: [(label, re.compile(pat)) for label, pat in table]
    for name, table in (("env", ENV), ("data", DATA), ("timing", TIMING))
}


def scan(text: str, table: str) -> list[str]:
    return [label for label, pat in _TABLES[table] if pat.search(text)]


def history_kind(h: str | None, history_min: int) -> str:
    if h is None:
        return "none"
    runs = h.replace("S", "")
    k = runs.find("F")
    if k != -1 and "P" in runs[k:]:
        return "intermittent"
    if k != -1:
        return "broken"
    return "green" if len(runs) >= history_min else "short"


def overlap(commit: dict[str, Any], cluster: dict[str, Any]) -> tuple[int, int, list[str]]:
    """Score one commit against a cluster: (score, direct hits, reasons)."""
    tests = set(cluster["test_files"])
    stack = set(cluster["stack_files"]) - tests
    dirs = {dirname(p) for p in list(tests) + list(stack) if dirname(p)}
    score, direct, reasons = 0, 0, []
    for f in commit["files"]:
        if f in stack:
            score, direct = score + 3, direct + 1
            reasons.append(f"{f} is in the failing stack (+3)")
        elif f in tests:
            score, direct = score + 2, direct + 1
            reasons.append(f"{f} is a failing test file (+2)")
        elif dirname(f) in dirs:
            score += 1
            reasons.append(f"{f} is next to a failing file (+1)")
    return score, direct, reasons


def classify_cluster(
    cluster: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    ctx: dict[str, Any],
    opts: dict[str, Any],
) -> dict[str, Any]:
    recs = [by_id[t] for t in cluster["tests"]]
    fail_text = "\n".join(r["type"] + "\n" + r["detail"] for r in recs).lower()
    log_text = "\n".join(r["log"] + "\n" + r["output"] for r in recs).lower()
    job_text = "\n".join(r["job_log"] for r in recs).lower()
    n = len(recs)
    spread = (
        f"{plural(n, 'test')} in {plural(len(cluster['test_files']), 'file')} "
        f"share fingerprint {cluster['fingerprint']}"
    )
    ev: list[str] = []
    signal = None
    services: list[str] = []
    env_msg, env_log = scan(fail_text, "env"), scan(log_text, "env")
    if not env_msg and not env_log and "job timeout" in scan(job_text, "env"):
        env_log = ["job timeout"]
    data = scan(fail_text, "data") or scan(log_text, "data")
    timing = scan(fail_text, "timing")
    kinds = [history_kind(r["history"], opts["history_min"]) for r in recs]
    if env_msg or env_log:
        cls = "environment"
        signal = (env_msg or env_log)[0]
        ev.append(f"matches the {signal} signature" + ("" if env_msg else " in the CI log"))
        for name, status in ctx["environment"]["services"].items():
            if status not in GOOD_STATUS and (name in fail_text or name in log_text):
                services.append(f"{name}: {status}")
        if services:
            ev.append("environment reports " + ", ".join(services))
        conf = 0.9 if services else 0.75
        ev.append(spread)
    elif data:
        cls, signal, conf = "test_data", data[0], 0.85
        ev.append(f"matches the {signal} signature")
        ev.append(spread)
    else:
        retried = [r for r in recs if r["status"] == "passed_on_retry"]
        inter = [r for r, k in zip(recs, kinds) if k == "intermittent"]
        touching = [c for c in ctx["commits"] if overlap(c, cluster)[1]]
        if retried or inter:
            cls = "flaky"
            conf = 0.9 if retried and inter else (0.8 if inter else 0.75)
            for r in inter:
                runs = r["history"].replace("S", "")
                ev.append(
                    f"{r['id']}: intermittent history {r['history']} "
                    f"({runs.count('F')} of {len(runs)} earlier runs failed)"
                )
            for r in retried:
                ev.append(
                    f"{r['id']}: passed on retry after {plural(r['retry_failures'], 'failed attempt')}"
                )
        elif touching:
            cls = "regression"
            if all(k == "green" for k in kinds):
                conf = 0.9
                shortest = min(len(r["history"].replace("S", "")) for r in recs)
                ev.append(f"newly failing: every test passed its last {shortest} runs")
            elif "broken" in kinds:
                conf = 0.7
                ev.append("some tests were already failing before this run")
            else:
                conf = 0.65
                ev.append("little or no run history for these tests")
            for c in touching:
                ev.append(
                    f"commit {c['sha']} by {c['author']} touched the failing stack or test files"
                )
            if timing:
                ev.append(
                    f"also matches the {timing[0]} signature, but the history was green until a commit touched it"
                )
        elif timing:
            cls, signal, conf = "flaky", timing[0], 0.5
            ev.append(
                f"matches the {signal} signature, a common flaky pattern; no history to confirm it"
            )
        else:
            cls, conf = "unknown", 0.3
            ev.append(
                "no environment, test-data or timing signature, no flaky history, and no recent commit touches the stack"
            )
            if all(k == "green" for k in kinds):
                ev.append("newly failing: the history was green")
    for r in recs:
        if r["reruns"]:
            ev.append(f"{r['id']} failed again on {plural(r['reruns'], 'rerun')}")
    return {
        **cluster,
        "classification": cls,
        "confidence": conf,
        "evidence": ev,
        "signal": signal,
        "services": services,
        "history": kinds,
        "candidates": [],
        "suspect": None,
    }


def classify_all(clusters, tests, ctx, opts):  # type: ignore[no-untyped-def]
    by_id = {t["id"]: t for t in tests}
    return [classify_cluster(c, by_id, ctx, opts) for c in clusters]


def attribute_cluster(cluster: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    if cluster["classification"] not in ("regression", "test_data"):
        return cluster
    scored = []
    for i, c in enumerate(ctx["commits"]):
        score, direct, reasons = overlap(c, cluster)
        if score:
            scored.append((score, i, direct, reasons, c))
    scored.sort(key=lambda s: (-s[0], s[1]))
    candidates = [
        {"sha": c["sha"], "author": c["author"], "message": c["message"], "score": s, "reasons": rs}
        for s, _i, _d, rs, c in scored
    ]
    suspect = None
    for s, _i, direct, _rs, c in scored:
        if direct:
            hits = [
                f for f in c["files"] if f in cluster["stack_files"] or f in cluster["test_files"]
            ]
            team = owner_for(hits[0], ctx["owners"])
            if team is None and cluster["app_path"]:
                team = owner_for(cluster["app_path"], ctx["owners"])
            suspect = {
                "sha": c["sha"], "author": c["author"], "message": c["message"], "score": s,
                "files": hits, "team": team,
            }  # fmt: skip
            break
    return {**cluster, "candidates": candidates, "suspect": suspect}


def attribute_all(clusters, ctx):  # type: ignore[no-untyped-def]
    return [attribute_cluster(c, ctx) for c in clusters]
