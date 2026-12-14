"""The context bundle: run info, environment, CI logs, recent commits, history and owners."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import InputError

KEYS = ("run", "environment", "logs", "commits", "history", "owners")
RUN_KEYS = ("id", "pipeline", "branch", "commit", "url")
HISTORY_WORDS = {
    "p": "P", "pass": "P", "passed": "P", "ok": "P", "success": "P",
    "f": "F", "fail": "F", "failed": "F", "failure": "F", "error": "F",
    "s": "S", "skip": "S", "skipped": "S",
}  # fmt: skip
GOOD_STATUS = ("up", "ok", "healthy", "running", "available", "installed", "present")


def empty_context() -> dict[str, Any]:
    return {
        "present": False,
        "run": {},
        "environment": {"runner": None, "owner": None, "services": {}},
        "logs": {},
        "commits": [],
        "history": {},
        "owners": {},
    }


def _str_map(value: Any, what: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise InputError(f"{what} must be an object")
    out: dict[str, str] = {}
    for k, v in value.items():
        if not isinstance(v, str):
            raise InputError(f"{what}.{k} must be a string")
        out[k] = v
    return out


def _opt_str(value: Any, what: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise InputError(f"{what} must be a string")
    return value.strip(" \t") or None


def _history(value: Any, tid: str) -> str:
    if isinstance(value, str):
        out = value.strip(" \t").upper()
        if any(ch not in "PFS" for ch in out):
            raise InputError(f"history for {tid} may only use P, F and S")
        return out
    if isinstance(value, list):
        chars = []
        for v in value:
            word = HISTORY_WORDS.get(v.strip(" \t").lower()) if isinstance(v, str) else None
            if word is None:
                raise InputError(f"history for {tid} has an entry that is not pass, fail or skip")
            chars.append(word)
        return "".join(chars)
    raise InputError(f"history for {tid} must be a string like PPFP or a list")


def normalize_context(ctx: Any, warnings: list[str]) -> dict[str, Any]:
    out = empty_context()
    if ctx is None:
        return out
    if not isinstance(ctx, dict):
        raise InputError("the context bundle must be an object")
    out["present"] = True
    for k in ctx:
        if k not in KEYS:
            warnings.append(f"context: ignored unknown key {k}")
    run = ctx.get("run")
    if run is not None:
        if not isinstance(run, dict):
            raise InputError("run must be an object")
        for k in RUN_KEYS:
            v = _opt_str(run.get(k), f"run.{k}")
            if v is not None:
                out["run"][k] = v
    env = ctx.get("environment")
    if env is not None:
        if not isinstance(env, dict):
            raise InputError("environment must be an object")
        out["environment"]["runner"] = _opt_str(env.get("runner"), "environment.runner")
        out["environment"]["owner"] = _opt_str(env.get("owner"), "environment.owner")
        if env.get("services") is not None:
            services = _str_map(env["services"], "environment.services")
            out["environment"]["services"] = {
                k.strip(" \t").lower(): v.strip(" \t").lower()
                for k, v in services.items()
                if k.strip(" \t")
            }
    logs = ctx.get("logs")
    if logs is not None:
        if not isinstance(logs, dict):
            raise InputError("logs must be an object keyed by test id or job:<suite>")
        for k, v in logs.items():
            if isinstance(v, list) and all(isinstance(x, str) for x in v):
                v = "\n".join(v)
            if not isinstance(v, str):
                raise InputError(f"logs.{k} must be a string or a list of lines")
            out["logs"][k] = v
    commits = ctx.get("commits")
    if commits is not None:
        if not isinstance(commits, list):
            raise InputError("commits must be a list, newest first")
        seen: set[str] = set()
        for n, c in enumerate(commits, 1):
            if not isinstance(c, dict):
                raise InputError(f"commit {n} must be an object")
            sha = _opt_str(c.get("sha"), f"commit {n} sha")
            if not sha:
                raise InputError(f"commit {n} has no sha")
            if sha in seen:
                raise InputError(f"commit {sha} is listed twice")
            seen.add(sha)
            files = c.get("files", [])
            if not isinstance(files, list) or not all(isinstance(f, str) for f in files):
                raise InputError(f"commit {sha}: files must be a list of paths")
            out["commits"].append(
                {
                    "sha": sha,
                    "message": _opt_str(c.get("message"), f"commit {sha} message") or "",
                    "author": _opt_str(c.get("author"), f"commit {sha} author") or "unknown",
                    "files": [f.strip(" \t").removeprefix("./") for f in files if f.strip(" \t")],
                }
            )
    hist = ctx.get("history")
    if hist is not None:
        if not isinstance(hist, dict):
            raise InputError("history must be an object keyed by test id")
        out["history"] = {k: _history(v, k) for k, v in hist.items()}
    owners = ctx.get("owners")
    if owners is not None:
        out["owners"] = {k.strip(" \t").removeprefix("./"): v.strip(" \t")
                         for k, v in _str_map(owners, "owners").items() if k.strip(" \t")}  # fmt: skip
    return out


def parse_context_text(text: str, yaml_ok: bool = False) -> Any:
    if not text.strip():
        return None
    try:
        return json.loads(text)
    except ValueError as exc:
        if not yaml_ok:
            raise InputError(f"context is not valid JSON: {exc}") from None
    import yaml

    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise InputError(f"context is not valid JSON or YAML: {exc}") from None


def load_context(path: str | Path) -> Any:
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise InputError(f"cannot read context {p}: {exc.strerror or exc}") from None
    if p.suffix.lower() in (".yaml", ".yml"):
        import yaml

        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise InputError(f"context {p} is not valid YAML: {exc}") from None
    return parse_context_text(text, yaml_ok=True)
