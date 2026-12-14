"""failsleuth: investigate a failed CI test run with a LangGraph agent."""

from __future__ import annotations

__version__ = "0.1.0"

from .errors import InputError
from .graph import build_graph, investigate, mermaid
from .writer import ChatModelWriter, RuleWriter, Writer

__all__ = [
    "ChatModelWriter",
    "InputError",
    "RuleWriter",
    "Writer",
    "__version__",
    "build_graph",
    "investigate",
    "mermaid",
]
