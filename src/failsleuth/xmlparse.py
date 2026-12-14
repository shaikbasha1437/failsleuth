"""A small, strict XML reader for JUnit reports.

It understands elements, attributes, text, CDATA, comments and processing instructions, the
five predefined entities and character references. DOCTYPE declarations are refused, so there
is no entity expansion and no external fetch. The browser demo carries a line-for-line port.
"""

from __future__ import annotations

import re
from typing import Any

from .errors import InputError

NAME = re.compile(r"[A-Za-z_:][A-Za-z0-9_:.\-]*")
REF = re.compile(r"&(?:#x([0-9A-Fa-f]+)|#([0-9]+)|([A-Za-z]+));")
ENTITIES = {"lt": "<", "gt": ">", "amp": "&", "quot": '"', "apos": "'"}
WS = " \t\n"


class _Reader:
    def __init__(self, text: str, label: str) -> None:
        self.text = text
        self.label = label

    def fail(self, msg: str, pos: int) -> None:
        line = self.text.count("\n", 0, pos) + 1
        raise InputError(f"{self.label}: not well-formed XML: {msg} (line {line})")

    def decode(self, raw: str, pos: int) -> str:
        out: list[str] = []
        i = 0
        while True:
            amp = raw.find("&", i)
            if amp == -1:
                out.append(raw[i:])
                return "".join(out)
            out.append(raw[i:amp])
            m = REF.match(raw, amp)
            if not m:
                self.fail("bare & (write &amp;)", pos)
            if m.group(3) is not None:
                if m.group(3) not in ENTITIES:
                    self.fail(f"unknown entity &{m.group(3)};", pos)
                out.append(ENTITIES[m.group(3)])
            else:
                cp = int(m.group(1), 16) if m.group(1) is not None else int(m.group(2))
                if cp == 0 or cp > 0x10FFFF or 0xD800 <= cp <= 0xDFFF:
                    self.fail("bad character reference", pos)
                out.append(chr(cp))
            i = m.end()


def parse_xml(text: str, label: str = "XML") -> dict[str, Any]:
    """Parse text into {"tag", "attrs", "children", "text"} dicts; raises InputError."""
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    rd = _Reader(text, label)
    n = len(text)
    i = 0
    stack: list[dict[str, Any]] = []
    root: dict[str, Any] | None = None

    def add_text(chunk: str, pos: int) -> None:
        if stack:
            stack[-1]["text"] += rd.decode(chunk, pos)
        elif chunk.strip(WS):
            rd.fail("text outside the root element", pos)

    while i < n:
        lt = text.find("<", i)
        if lt == -1:
            add_text(text[i:], i)
            break
        if lt > i:
            add_text(text[i:lt], i)
        if text.startswith("<!--", lt):
            end = text.find("-->", lt + 4)
            if end == -1:
                rd.fail("unclosed comment", lt)
            i = end + 3
            continue
        if text.startswith("<![CDATA[", lt):
            end = text.find("]]>", lt + 9)
            if end == -1:
                rd.fail("unclosed CDATA section", lt)
            if not stack:
                rd.fail("CDATA outside the root element", lt)
            stack[-1]["text"] += text[lt + 9 : end]
            i = end + 3
            continue
        if text.startswith("<?", lt):
            end = text.find("?>", lt + 2)
            if end == -1:
                rd.fail("unclosed processing instruction", lt)
            i = end + 2
            continue
        if text.startswith("<!", lt):
            rd.fail("DOCTYPE and other declarations are not allowed", lt)
        if text.startswith("</", lt):
            m = NAME.match(text, lt + 2)
            if not m:
                rd.fail("bad closing tag", lt)
            name = m.group(0)
            j = m.end()
            while j < n and text[j] in WS:
                j += 1
            if j >= n or text[j] != ">":
                rd.fail(f"bad closing tag </{name}>", lt)
            if not stack or stack[-1]["tag"] != name:
                rd.fail(f"unexpected closing tag </{name}>", lt)
            stack.pop()
            i = j + 1
            continue
        m = NAME.match(text, lt + 1)
        if not m:
            rd.fail("bad start tag", lt)
        if root is not None and not stack:
            rd.fail("more than one root element", lt)
        tag = m.group(0)
        el: dict[str, Any] = {"tag": tag, "attrs": {}, "children": [], "text": ""}
        j = m.end()
        while True:
            k = j
            while j < n and text[j] in WS:
                j += 1
            if j >= n:
                rd.fail(f"unclosed start tag <{tag}>", lt)
            if text.startswith("/>", j):
                closed = True
                j += 2
                break
            if text[j] == ">":
                closed = False
                j += 1
                break
            am = NAME.match(text, j)
            if j == k or not am:
                rd.fail(f"bad attribute in <{tag}>", j)
            aname = am.group(0)
            j = am.end()
            while j < n and text[j] in WS:
                j += 1
            if j >= n or text[j] != "=":
                rd.fail(f"attribute {aname} has no value", j)
            j += 1
            while j < n and text[j] in WS:
                j += 1
            if j >= n or text[j] not in "\"'":
                rd.fail(f"attribute {aname} is not quoted", j)
            end = text.find(text[j], j + 1)
            if end == -1:
                rd.fail(f"attribute {aname} is not closed", j)
            raw = text[j + 1 : end]
            if "<" in raw:
                rd.fail(f"'<' in attribute {aname}", j)
            if aname in el["attrs"]:
                rd.fail(f"duplicate attribute {aname}", j)
            el["attrs"][aname] = rd.decode(raw, j)
            j = end + 1
        if stack:
            stack[-1]["children"].append(el)
        else:
            root = el
        if not closed:
            stack.append(el)
        i = j
    if stack:
        rd.fail(f"unclosed element <{stack[-1]['tag']}>", n)
    if root is None:
        rd.fail("no root element", n)
    assert root is not None
    return root
