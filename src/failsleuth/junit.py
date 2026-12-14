"""Read JUnit XML into flat test records with failure details and parsed stack frames."""

from __future__ import annotations

import re
from typing import Any

from .errors import InputError
from .util import first_line
from .xmlparse import parse_xml

FAILING = ("failed", "error", "passed_on_retry")
HARD = ("failed", "error")

TYPE_PREFIX = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Failure|Timeout|Exit|Interrupt|Violation))(?::|$)"
)
E_LINE = re.compile(r"^E[ \t]+([^ \t].*)$")
FRAME_PY = re.compile(r'^[ \t]*File "([^"]+)", line [0-9]+, in ([A-Za-z_<][A-Za-z0-9_<>.]*)')
FRAME_PYTEST = re.compile(r'^([^ \t:"]+\.py):[0-9]+: in ([A-Za-z_<][A-Za-z0-9_<>.]*)')
FRAME_PYTEST_LAST = re.compile(r'^([^ \t:"]+\.py):[0-9]+: ([A-Za-z_][A-Za-z0-9_.]*)$')
STDLIB = re.compile(r"(?:^|/)lib/python[0-9.]*/")
DRIVE = re.compile(r"^[A-Za-z]:/")
UPPER = re.compile(r"^[A-Z]")


def norm_path(path: str) -> tuple[str, bool]:
    """Return (path relative to the repository, is a library or stdlib frame)."""
    p = path.strip(" \t").replace("\\", "/")
    for marker in ("site-packages/", "dist-packages/"):
        k = p.find(marker)
        if k != -1:
            return "<lib>/" + p[k + len(marker) :], True
    m = STDLIB.search(p)
    if m:
        return "<stdlib>/" + p[m.end() :], True
    if p.startswith("<"):
        return p, True
    if p.startswith("/") or DRIVE.match(p):
        found = [k for k in (p.find("/src/"), p.find("/tests/"), p.find("/test/")) if k != -1]
        if found:
            return p[min(found) + 1 :], False
        return p, False
    while p.startswith("./"):
        p = p[2:]
    return p, False


def parse_frames(text: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for line in text.split("\n"):
        m = FRAME_PY.match(line) or FRAME_PYTEST.match(line)
        func = None
        if m:
            func = m.group(2)
        else:
            m = FRAME_PYTEST_LAST.match(line)
            if m:
                func = ""
        if m and func is not None:
            path, lib = norm_path(m.group(1))
            frames.append({"path": path, "func": func, "lib": lib})
    return frames


def test_identity(name: str, classname: str, file: str) -> tuple[str, str]:
    """Return (test id in pytest node id form when possible, test file path)."""
    parts = [p for p in classname.split(".") if p] if classname else []
    cls: list[str] = []
    while parts and UPPER.match(parts[-1]):
        cls.insert(0, parts.pop())
    if file:
        path = norm_path(file)[0]
    elif parts:
        path = "/".join(parts) + ".py"
    else:
        path = ""
    head = path or ".".join(cls)
    if path and cls:
        head = path + "::" + "::".join(cls)
    return (f"{head}::{name}" if head else name), path


def _failure(el: dict[str, Any], kind: str) -> dict[str, Any]:
    attrs = el["attrs"]
    body = el["text"]
    for c in el["children"]:
        if c["tag"] == "stackTrace":
            body += "\n" + c["text"]
    raw_msg = attrs.get("message", "")
    msg = first_line(raw_msg)
    if not msg:
        for line in body.split("\n"):
            m = E_LINE.match(line)
            if m:
                msg = m.group(1).strip(" \t")
                break
    if not msg:
        msg = first_line(body)
    etype = attrs.get("type", "").strip(" \t")
    if not etype:
        m = TYPE_PREFIX.match(msg)
        etype = m.group(1) if m else kind
    short = etype.split(".")[-1] or etype
    for prefix in (etype + ":", short + ":"):
        if msg.startswith(prefix):
            msg = msg[len(prefix) :].strip(" \t")
            break
    return {
        "type": etype,
        "short_type": short,
        "message": msg,
        "detail": raw_msg + "\n" + body,
        "frames": parse_frames(body),
    }


def _case(el: dict[str, Any], suite: str, source: str, k: int) -> dict[str, Any]:
    attrs = el["attrs"]
    name = attrs.get("name", "").strip(" \t")
    if not name:
        raise InputError(f"{source}: test case {k} has no name")
    classname = attrs.get("classname", "").strip(" \t")
    tid, path = test_identity(name, classname, attrs.get("file", ""))
    kids = {c["tag"]: c for c in reversed(el["children"])}
    count = {
        t: sum(1 for c in el["children"] if c["tag"] == t)
        for t in ("flakyFailure", "flakyError", "rerunFailure", "rerunError")
    }
    info: dict[str, Any] | None = None
    if "failure" in kids:
        status, info = "failed", _failure(kids["failure"], "failure")
    elif "error" in kids:
        status, info = "error", _failure(kids["error"], "error")
    elif "skipped" in kids:
        status = "skipped"
    elif "flakyFailure" in kids or "flakyError" in kids:
        status = "passed_on_retry"
        tag = "flakyFailure" if "flakyFailure" in kids else "flakyError"
        info = _failure(kids[tag], "failure" if tag == "flakyFailure" else "error")
    else:
        status = "passed"
    output = "\n".join(
        c["text"] for c in el["children"] if c["tag"] in ("system-out", "system-err")
    )
    rec: dict[str, Any] = {
        "id": tid,
        "name": name,
        "classname": classname,
        "file": path,
        "suite": suite,
        "source": source,
        "status": status,
        "retry_failures": count["flakyFailure"] + count["flakyError"],
        "reruns": count["rerunFailure"] + count["rerunError"],
        "output": output,
    }
    if info:
        rec.update(info)
    return rec


def read_junit(source: str, xml: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse one JUnit document. Returns (test records, suite names)."""
    root = parse_xml(xml, source)
    if root["tag"] not in ("testsuites", "testsuite"):
        raise InputError(
            f"{source}: the root element is <{root['tag']}>, not <testsuites> or <testsuite>"
        )
    stem = source.rsplit("/", 1)[-1]
    if stem.endswith(".xml"):
        stem = stem[:-4]
    tests: list[dict[str, Any]] = []
    suites: list[str] = []

    def walk(el: dict[str, Any], suite: str) -> None:
        for c in el["children"]:
            if c["tag"] == "testsuite":
                name = c["attrs"].get("name", "").strip(" \t") or suite
                if name not in suites:
                    suites.append(name)
                walk(c, name)
            elif c["tag"] == "testcase":
                tests.append(_case(c, suite, source, len(tests) + 1))

    if root["tag"] == "testsuite":
        top = root["attrs"].get("name", "").strip(" \t") or stem
        suites.append(top)
        walk(root, top)
    else:
        walk(root, root["attrs"].get("name", "").strip(" \t") or stem)
    return tests, suites
