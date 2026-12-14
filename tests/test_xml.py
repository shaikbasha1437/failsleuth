"""The small XML reader: what it accepts and what it refuses."""

from __future__ import annotations

import pytest

from failsleuth.errors import InputError
from failsleuth.xmlparse import parse_xml


def test_elements_attributes_text_cdata_and_entities():
    root = parse_xml(
        "\ufeff<?xml version='1.0'?>\r\n<!-- c --><a x='1' y = \"&lt;&#65;&#x42;&amp;&quot;&apos;\">"
        't<b/><![CDATA[<raw & stuff>]]><c k="v">in</c ></a>\n'
    )
    assert root["tag"] == "a"
    assert root["attrs"] == {"x": "1", "y": "<AB&\"'"}
    assert root["text"] == "t<raw & stuff>"
    assert [c["tag"] for c in root["children"]] == ["b", "c"]
    assert root["children"][1]["text"] == "in"


@pytest.mark.parametrize(
    "xml, msg",
    [
        ("", "no root element"),
        ("text", "text outside the root element"),
        ("<a></a>x", "text outside the root element"),
        ("<a><!-- x", "unclosed comment"),
        ("<a><![CDATA[x", "unclosed CDATA section"),
        ("<![CDATA[x]]><a/>", "CDATA outside the root element"),
        ("<?xml x", "unclosed processing instruction"),
        ("<!DOCTYPE a><a/>", "DOCTYPE and other declarations are not allowed"),
        ("<a></ >", "bad closing tag"),
        ("<a></a x>", "bad closing tag </a>"),
        ("<a></b>", "unexpected closing tag </b>"),
        ("<a/></a>", "unexpected closing tag </a>"),
        ("< a/>", "bad start tag"),
        ("<a/><b/>", "more than one root element"),
        ("<a x='1'", "unclosed start tag <a>"),
        ("<a x='1'y='2'/>", "bad attribute in <a>"),
        ("<a x/>", "attribute x has no value"),
        ("<a x=1/>", "attribute x is not quoted"),
        ("<a x='1/>", "attribute x is not closed"),
        ("<a x='<'/>", "'<' in attribute x"),
        ("<a x='1' x='2'/>", "duplicate attribute x"),
        ("<a>&</a>", "bare & (write &amp;)"),
        ("<a>&nbsp;</a>", "unknown entity &nbsp;"),
        ("<a>&#0;</a>", "bad character reference"),
        ("<a>&#xD800;</a>", "bad character reference"),
        ("<a><b></a>", "unexpected closing tag </a>"),
        ("<a><b>", "unclosed element <b>"),
    ],
)
def test_malformed_xml_is_refused(xml, msg):
    with pytest.raises(InputError) as exc:
        parse_xml(xml, "doc.xml")
    assert str(exc.value).startswith(f"doc.xml: not well-formed XML: {msg} (line ")


def test_line_numbers():
    with pytest.raises(InputError, match=r"\(line 3\)"):
        parse_xml("<a>\n<b>\n</c></a>", "x")
