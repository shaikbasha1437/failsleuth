"""Small helpers shared by the engine and the renderers (mirrored in docs/failsleuth.js)."""

from __future__ import annotations

from typing import Any


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def fmt2(x: float) -> str:
    return f"{x:.2f}"


def trunc(s: str, n: int) -> str:
    if len(s) <= n:
        return s
    return s[: n - 3].rstrip(" \t") + "..."


def fnv1a(s: str) -> str:
    """32-bit FNV-1a of the UTF-8 bytes, as 8 hex digits (a stable short fingerprint id)."""
    h = 0x811C9DC5
    for b in s.encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def is_whole(v: Any) -> bool:
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return True
    return isinstance(v, float) and v.is_integer()


def dirname(path: str) -> str:
    return path.rsplit("/", 1)[0] if "/" in path else ""


def basename(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def owner_for(path: str, owners: dict[str, str]) -> str | None:
    """The team whose path prefix is the longest match for path."""
    best, team = -1, None
    for prefix, t in owners.items():
        if path.startswith(prefix) and len(prefix) > best:
            best, team = len(prefix), t
    return team


def first_line(s: str) -> str:
    for line in s.split("\n"):
        if line.strip(" \t"):
            return line.strip(" \t")
    return ""


def uniq(items: list[str]) -> list[str]:
    out: list[str] = []
    for x in items:
        if x not in out:
            out.append(x)
    return out
