"""Who writes the draft prose. The rules do by default; a chat model may reword the summary,
but never the classification, attribution, severity, owner or review gate."""

from __future__ import annotations

import json
import re
from typing import Any, Protocol


class Writer(Protocol):
    name: str

    def word(self, cluster: dict[str, Any], draft: dict[str, Any]) -> dict[str, Any]: ...


class RuleWriter:
    """Keep the rule-based summary."""

    name = "rules"

    def word(self, cluster: dict[str, Any], draft: dict[str, Any]) -> dict[str, Any]:
        return draft


SYSTEM_PROMPT = (
    "You help a QA engineer write bug report drafts from a failed CI run. You get one cluster of "
    "failing tests (its classification, evidence and suspect commit, all decided by rules) and a "
    'rule-written draft. Reply with only a JSON object: {"summary": two or three plain sentences '
    "for the report body}. Do not change the classification, the suspect commit, the owner or the "
    "severity, and do not invent facts that are not in the input."
)
_JSON = re.compile(r"\{.*\}", re.S)


class ChatModelWriter:
    """Ask a LangChain chat model to reword a draft's summary. Anything else stays rule-based;
    a reply that is not valid JSON, or an error from the model, keeps the rules' text."""

    def __init__(self, model: Any, name: str | None = None) -> None:
        self.model = model
        self.name = name or f"model:{type(model).__name__}"

    def messages(self, cluster: dict[str, Any], draft: dict[str, Any]) -> list[tuple[str, str]]:
        payload = {
            "classification": cluster["classification"],
            "evidence": cluster["evidence"],
            "type": cluster["full_type"],
            "message": cluster["example"],
            "tests": cluster["tests"],
            "suspect": draft["suspect"],
            "draft": {k: draft[k] for k in ("kind", "title", "summary", "severity", "owner")},
        }
        return [("system", SYSTEM_PROMPT), ("human", json.dumps(payload, indent=2, sort_keys=True))]

    def word(self, cluster: dict[str, Any], draft: dict[str, Any]) -> dict[str, Any]:
        fallback = {**draft, "writer": f"{self.name} (kept rules)"}
        try:
            reply = self.model.invoke(self.messages(cluster, draft))
        except Exception:  # the model or its network failed: keep the rules
            return fallback
        content = getattr(reply, "content", reply)
        if isinstance(content, list):
            content = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in content)
        m = _JSON.search(str(content))
        try:
            data = json.loads(m.group(0)) if m else None
        except ValueError:
            data = None
        summary = str(data.get("summary") or "").strip()[:800] if isinstance(data, dict) else ""
        if not summary:
            return fallback
        return {**draft, "summary": summary, "rule_summary": draft["summary"], "writer": self.name}


def load_chat_model(spec: str) -> Any:
    """Build a chat model from "provider:model", for example "openai:gpt-4o-mini"."""
    provider, _, model = spec.partition(":")
    if not model:
        raise ValueError("--model takes provider:model, for example openai:gpt-4o-mini")
    if provider == "openai":
        try:
            from langchain_openai import ChatOpenAI
        except ImportError:
            raise ValueError('the openai model needs: pip install "failsleuth[openai]"') from None
        return ChatOpenAI(model=model, temperature=0)
    try:
        from langchain.chat_models import init_chat_model
    except ImportError:
        raise ValueError(
            f"unknown provider {provider}; install langchain to use init_chat_model providers"
        ) from None
    return init_chat_model(model, model_provider=provider, temperature=0)
