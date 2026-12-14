from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def tb(*frames: tuple[str, str], final: str) -> str:
    """A native Python traceback; frames are (path, function)."""
    lines = ["Traceback (most recent call last):"]
    for n, (path, func) in enumerate(frames, 1):
        lines.append(f'  File "/home/runner/work/app/app/{path}", line {n * 10}, in {func}')
        lines.append("    do_something()")
    return "\n".join(lines + [final])


def tc(name: str, inner: str = "", file: str = "tests/test_a.py", extra: str = "") -> str:
    cls = file[:-3].replace("/", ".")
    return f'<testcase classname="{cls}" name="{name}" file="{file}"{extra}>{inner}</testcase>'


def fail(msg: str, body: str = "", tag: str = "failure", etype: str = "") -> str:
    t = f' type="{esc(etype)}"' if etype else ""
    return f'<{tag} message="{esc(msg)}"{t}>{esc(body)}</{tag}>'


def suite(*cases: str, name: str = "unit") -> str:
    return f'<testsuites><testsuite name="{name}">' + "".join(cases) + "</testsuite></testsuites>"


def doc(xml: str, name: str = "r.xml") -> dict[str, str]:
    return {"name": name, "xml": xml}


@pytest.fixture()
def sample():
    from failsleuth.sample import inputs

    return inputs()
