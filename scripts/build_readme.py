"""Fill README.md's generated blocks: the sample output, the Mermaid graph and the planted list."""

from __future__ import annotations

import io
import re
import sys
from pathlib import Path

from failsleuth.cli import main
from failsleuth.graph import mermaid
from failsleuth.sample import DECOYS, EXPECTED

ROOT = Path(__file__).resolve().parents[1]


def sample_output() -> str:
    out = io.StringIO()
    main(["demo"], stdout=out)
    return out.getvalue()


def planted() -> str:
    lines = []
    for n, (label, cls, suspect, tests, why) in enumerate(EXPECTED, 1):
        blame = f", blamed on {suspect}" if suspect else ""
        lines.append(
            f"{n}. **{label}** ({cls}{blame}, {len(tests)} {'test' if len(tests) == 1 else 'tests'}): {why}."
        )
    return "\n".join(lines)


def decoys() -> str:
    return "\n".join(f"- {d}" for d in DECOYS)


def update(readme: str) -> str:
    def block(name: str, lang: str, body: str, text: str) -> str:
        pat = re.compile(
            rf"(<!-- {name}:start -->\n```{lang}\n).*?(```\n<!-- {name}:end -->)", re.S
        )
        return pat.sub(lambda m: m.group(1) + body + m.group(2), text)

    readme = block("sample-output", "text", sample_output(), readme)
    return block("graph", "mermaid", mermaid().rstrip("\n") + "\n", readme)


def render(template: str) -> str:
    return update(template.replace("@@PLANTED@@", planted()).replace("@@DECOYS@@", decoys()))


if __name__ == "__main__":
    path = ROOT / "README.md"
    if len(sys.argv) > 1 and sys.argv[1] == "--from-template":
        tmpl = ROOT / "README.tmpl.md"
        path.write_text(render(tmpl.read_text(encoding="utf-8")), encoding="utf-8")
        tmpl.unlink()
    else:
        path.write_text(update(path.read_text(encoding="utf-8")), encoding="utf-8")
    print("wrote README.md")
