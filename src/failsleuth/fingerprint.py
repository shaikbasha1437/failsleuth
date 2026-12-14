"""Fingerprint failures: strip the parts that change from run to run, then group."""

from __future__ import annotations

import re
from typing import Any

from .junit import FAILING
from .util import fnv1a, trunc, uniq

_NO = r"[^ \t\n'\"),:;]"
NORMALIZERS = [
    (re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:[.,][0-9]+)?)?(?:Z|[+-][0-9]{2}:?[0-9]{2})?"), "<ts>"),
    (re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}"), "<date>"),
    (re.compile(r"[0-9]{1,2}:[0-9]{2}:[0-9]{2}(?:[.,][0-9]+)?"), "<time>"),
    (re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"), "<uuid>"),
    (re.compile(r"(?:/private)?(?:/tmp|/var/tmp|/var/folders)(?:/" + _NO + r"*)?"), "<tmp>"),
    (re.compile(r"[A-Za-z]:\\" + _NO + r"*\\(?:Temp|tmp)\\" + _NO + r"*"), "<tmp>"),
    (re.compile(r"pytest-of-" + _NO + r"*"), "<tmp>"),
    (re.compile(r"0x[0-9a-fA-F]+"), "<hex>"),
    (re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){3}(?::[0-9]{1,5})?"), "<ip>"),
    (re.compile(r"(?<=[A-Za-z\]]):[0-9]{2,5}(?![0-9])"), ":<port>"),
    (re.compile(r"(?<![A-Za-z0-9_])[0-9a-f]{8,}(?![A-Za-z0-9_])"), "<hex>"),
    (re.compile(r"[0-9]+(?:\.[0-9]+)?"), "<n>"),
    (re.compile(r"[ \t]+"), " "),
]  # fmt: skip


def normalize_message(msg: str) -> str:
    for pattern, repl in NORMALIZERS:
        msg = pattern.sub(repl, msg)
    return trunc(msg.strip(" "), 160)


def frame_text(frame: dict[str, Any] | None) -> str:
    if not frame:
        return ""
    return frame["path"] + (":" + frame["func"] if frame["func"] else "")


def app_frame(frames: list[dict[str, Any]]) -> dict[str, Any] | None:
    for f in reversed(frames):
        if not f["lib"]:
            return f
    return None


def fingerprint_key(rec: dict[str, Any]) -> str:
    where = frame_text(rec["frames"][-1]) if rec["frames"] else ""
    return f"{rec['short_type']}|{normalize_message(rec['message'])}|{where}"


def cluster_failures(tests: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for rec in tests:
        if rec["status"] in FAILING:
            groups.setdefault(fingerprint_key(rec), []).append(rec)
    out: list[dict[str, Any]] = []
    for n, (key, recs) in enumerate(groups.items(), 1):
        first = recs[0]
        app = app_frame(first["frames"])
        out.append(
            {
                "id": f"C{n:02d}",
                "fingerprint": fnv1a(key),
                "type": first["short_type"],
                "full_type": first["type"],
                "message": normalize_message(first["message"]),
                "example": trunc(first["message"], 200),
                "where": frame_text(first["frames"][-1]) if first["frames"] else "",
                "app_frame": frame_text(app),
                "app_path": app["path"] if app else "",
                "app_func": app["func"] if app else "",
                "tests": [r["id"] for r in recs],
                "test_files": uniq([r["file"] for r in recs if r["file"]]),
                "stack_files": uniq([f["path"] for r in recs for f in r["frames"] if not f["lib"]]),
                "lib_frame": next((f["path"] for f in reversed(first["frames"]) if f["lib"]), ""),
            }
        )
    return out
