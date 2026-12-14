"""The optional chat-model writer, tested with fake models only (no network, no keys)."""

from __future__ import annotations

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from failsleuth import ChatModelWriter, investigate
from failsleuth.writer import load_chat_model


class Boom:
    def invoke(self, messages):
        raise RuntimeError("network down")


class Parts:
    def invoke(self, messages):
        return type("R", (), {"content": [{"text": '{"summary": '}, '"Model words."}']})()


def test_model_rewords_summaries_but_nothing_else(sample):
    model = FakeListChatModel(responses=['{"summary": "Model summary."}'] * 8)
    report = investigate(
        sample["junit"], sample["context"], writer=ChatModelWriter(model, name="fake")
    )
    rules = investigate(sample["junit"], sample["context"])
    d0 = report["drafts"][0]
    assert d0["summary"] == "Model summary." and d0["writer"] == "fake"
    assert d0["rule_summary"] == rules["drafts"][0]["summary"]
    keep = (
        "kind",
        "classification",
        "title",
        "severity",
        "owner",
        "suspect",
        "needs_review",
        "status",
    )
    assert [{k: d[k] for k in keep} for d in report["drafts"]] == [
        {k: d[k] for k in keep} for d in rules["drafts"]
    ]
    assert report["clusters"] == rules["clusters"]
    assert report["options"]["writer"] == "fake"


@pytest.mark.parametrize(
    "model",
    [
        FakeListChatModel(responses=["not json"] * 8),
        FakeListChatModel(responses=["{bad json}"] * 8),
        FakeListChatModel(responses=['{"summary": ""}'] * 8),
        FakeListChatModel(responses=['["a list"]'] * 8),
        Boom(),
    ],
)
def test_bad_replies_keep_the_rules(sample, model):
    report = investigate(sample["junit"], sample["context"], writer=ChatModelWriter(model))
    rules = investigate(sample["junit"], sample["context"])
    assert [d["summary"] for d in report["drafts"]] == [d["summary"] for d in rules["drafts"]]
    assert report["drafts"][0]["writer"].endswith("(kept rules)")


def test_list_content_and_messages(sample):
    w = ChatModelWriter(Parts())
    report = investigate(sample["junit"], sample["context"], writer=w)
    assert report["drafts"][0]["summary"] == "Model words."
    assert w.name == "model:Parts"
    msgs = w.messages(report["clusters"][0], report["drafts"][0])
    assert msgs[0][0] == "system" and '"classification": "regression"' in msgs[1][1]


def test_load_chat_model(monkeypatch):
    with pytest.raises(ValueError, match="provider:model"):
        load_chat_model("openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-not-a-real-key")
    model = load_chat_model("openai:gpt-4o-mini")
    assert type(model).__name__ == "ChatOpenAI"
    with pytest.raises(
        ValueError, match="unknown provider|init_chat_model|Unsupported|not supported"
    ):
        load_chat_model("nosuchprovider:model")
