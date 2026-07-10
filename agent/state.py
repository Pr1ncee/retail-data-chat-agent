from __future__ import annotations

from typing import Annotated, TypedDict

from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    messages: Annotated[list, add_messages]
    user_id: str
    intent: str
    question: str
    trios: list[dict]
    sql: str
    attempts: int
    feedback: str | None
    empty_retried: bool
    rows: list[dict]
    row_count: int
    mask_notes: list[str]
    report: str
    error_class: str | None
