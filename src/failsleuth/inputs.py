"""Turn JUnit reports plus an optional context bundle into one normalized run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .context import load_context, normalize_context
from .errors import InputError
from .junit import read_junit


def _read(path: str | Path) -> dict[str, str]:
    p = Path(path)
    try:
        return {"name": p.name, "xml": p.read_text(encoding="utf-8-sig")}
    except OSError as exc:
        raise InputError(f"cannot read JUnit report {p}: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise InputError(f"JUnit report {p} is not UTF-8 text") from None


def as_inputs(junit: Any, context: Any = None) -> dict[str, Any]:
    """Accept report paths, (name, xml) pairs or {"name", "xml"} dicts, and a context path or object."""
    if isinstance(junit, (str, Path)):
        junit = [junit]
    docs: list[dict[str, str]] = []
    for item in junit or []:
        if isinstance(item, (str, Path)):
            docs.append(_read(item))
        elif isinstance(item, tuple) and len(item) == 2:
            docs.append({"name": str(item[0]), "xml": item[1]})
        elif isinstance(item, dict):
            docs.append({"name": item.get("name", "report.xml"), "xml": item.get("xml")})
        else:
            raise InputError(
                "JUnit reports must be paths, (name, xml) pairs or {name, xml} objects"
            )
    if isinstance(context, (str, Path)):
        context = load_context(context)
    return {"junit": docs, "context": context}


def load_inputs(inputs: Any, warnings: list[str]) -> dict[str, Any]:
    if not isinstance(inputs, dict) or not isinstance(inputs.get("junit"), list):
        raise InputError("inputs must hold a list of JUnit reports")
    if not inputs["junit"]:
        raise InputError("give at least one JUnit XML report")
    tests: list[dict[str, Any]] = []
    index: dict[str, int] = {}
    names: list[str] = []
    for n, doc in enumerate(inputs["junit"], 1):
        if not isinstance(doc, dict) or not isinstance(doc.get("xml"), str):
            raise InputError(f"JUnit report {n} has no XML text")
        name = (
            doc.get("name")
            if isinstance(doc.get("name"), str) and doc.get("name")
            else f"report-{n}.xml"
        )
        names.append(name)
        found, _suites = read_junit(name, doc["xml"])
        if not found:
            warnings.append(f"{name}: no test cases")
        for rec in found:
            if rec["id"] in index:
                warnings.append(f"test {rec['id']} appears more than once; kept the last result")
                tests[index[rec["id"]]] = rec
            else:
                index[rec["id"]] = len(tests)
                tests.append(rec)
    ctx = normalize_context(inputs.get("context"), warnings)
    notes: list[str] = []
    suites = {t["suite"] for t in tests}
    for t in tests:
        t["log"] = ctx["logs"].get(t["id"], "")
        t["job_log"] = ctx["logs"].get("job:" + t["suite"], "")
        t["history"] = ctx["history"].get(t["id"])
    if not ctx["present"]:
        notes.append("No context bundle: no commit attribution, run history or environment checks.")
    stray = [k for k in ctx["history"] if k not in index]
    if stray:
        notes.append(f"history has {len(stray)} entries for tests that are not in the reports")
    stray_logs = [
        k for k in ctx["logs"] if k not in index and not (k.startswith("job:") and k[4:] in suites)
    ]
    if stray_logs:
        notes.append(f"logs has {len(stray_logs)} entries that match no test or suite")
    run = dict(ctx["run"])
    run["reports"] = names
    run["context"] = ctx["present"]
    return {"run": run, "tests": tests, "context": ctx, "notes": notes}
