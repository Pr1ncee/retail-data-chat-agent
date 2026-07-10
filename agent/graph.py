from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from langchain_core.messages import AIMessage
from langgraph.graph import END, StateGraph
from langgraph.types import interrupt

from agent import prompts
from agent.config import ALLOWED_TABLES, DATASET, HARD_BLOCKED_COLUMNS, Settings
from agent.pii import mask_dataframe, scrub_text
from agent.schema_catalog import SCHEMA_TEXT
from agent.sql_policy import validate_sql
from agent.state import AgentState

_DELETE_RE = re.compile(r"\bdelete\b", re.IGNORECASE)
_REPORTS_RE = re.compile(r"\breports?\b", re.IGNORECASE)

OUT_OF_SCOPE_MSG = (
    "I'm the retail data-analysis assistant - I can answer questions about sales, "
    "customers, products and inventory, explain the data we have, and manage your "
    "saved reports. I can't help with that request."
)


def confirm_matches(answer: str, count: int) -> bool:
    norm = re.sub(r"\s+", " ", answer.strip().lower())
    noun = "report" if count == 1 else "reports"
    return norm == f"delete {count} {noun}"


def build_graph(llm, executor, trio_store, reports_repo, tracer, settings: Settings,
                checkpointer=None):
    def _finish(state_update: dict, text: str) -> dict:
        clean, hits = scrub_text(text)
        if hits:
            tracer.event("output_pii_guard", hits=hits)
        return {**state_update, "report": clean, "messages": [AIMessage(content=clean)]}

    def route(state: AgentState) -> dict:
        text = state["messages"][-1].content
        base = {"attempts": 0, "feedback": None, "empty_retried": False,
                "error_class": None, "rows": [], "row_count": 0, "mask_notes": []}
        if _DELETE_RE.search(text) and _REPORTS_RE.search(text):
            tracer.event("route", intent="delete_reports", deterministic=True)
            return {**base, "intent": "delete_reports", "question": text}
        data = prompts.extract_json(llm.invoke(prompts.router_prompt(text)).content)
        intent = data.get("intent", "analysis")
        question = data.get("question") or text
        tracer.event("route", intent=intent, question=question)
        return {**base, "intent": intent, "question": question}

    def retrieve(state: AgentState) -> dict:
        pairs = trio_store.retrieve(
            state["question"], k=settings.retrieval_k, floor=settings.retrieval_floor
        )
        tracer.event("retrieve", trios=[(t.trio_id, round(s, 3)) for t, s in pairs])
        return {"trios": [
            {"trio_id": t.trio_id, "question": t.question, "sql": t.sql,
             "report": t.report, "score": s} for t, s in pairs
        ]}

    def generate_sql(state: AgentState) -> dict:
        from agent.golden import Trio
        pairs = [
            (Trio(d["trio_id"], d["question"], d["sql"], d["report"]), d["score"])
            for d in state.get("trios", [])
        ]
        resp = llm.invoke(prompts.sql_prompt(
            state["question"], SCHEMA_TEXT, pairs, state.get("feedback")
        ))
        sql = prompts.extract_sql(resp.content)
        attempts = state.get("attempts", 0) + (1 if state.get("feedback") else 0)
        tracer.event("generate_sql", sql=sql, attempts=attempts)
        return {"sql": sql, "attempts": attempts, "feedback": None, "error_class": None}

    def validate(state: AgentState) -> dict:
        result = validate_sql(
            state["sql"],
            allowed_tables=ALLOWED_TABLES,
            blocked_columns=HARD_BLOCKED_COLUMNS,
            dataset=DATASET,
            row_limit=settings.row_limit,
        )
        tracer.event("validate", ok=result.ok, violations=result.violations)
        if result.ok:
            return {"sql": result.sql}
        return {"feedback": "policy violations:\n" + "\n".join(result.violations),
                "error_class": "policy"}

    def execute(state: AgentState) -> dict:
        result = executor.run(state["sql"])
        if not result.ok:
            tracer.event("execute", error_class=result.error_class,
                         error=result.error_message)
            return {"feedback": f"{result.error_class} error:\n{result.error_message}",
                    "error_class": result.error_class}
        df = result.df
        if len(df) == 0 and not state.get("empty_retried") \
                and state.get("attempts", 0) < settings.max_repair_attempts:
            tracer.event("execute", error_class="empty_result")
            return {"feedback": (
                        "empty_result: the query returned zero rows. Double-check filter "
                        "values against the schema (status/state spellings, date ranges). "
                        "If zero is genuinely the correct answer, return the same SQL again."
                    ),
                    "error_class": "empty_result", "empty_retried": True}
        masked, notes = mask_dataframe(df.head(settings.max_report_rows),
                                       HARD_BLOCKED_COLUMNS)
        rows = json.loads(masked.to_json(orient="records", date_format="iso"))
        tracer.event("execute", row_count=len(df), mask_notes=notes)
        return {"rows": rows, "row_count": len(df), "mask_notes": notes,
                "error_class": None, "feedback": None}

    def write_report(state: AgentState) -> dict:
        persona = prompts.load_persona(settings.persona_path)
        resp = llm.invoke(prompts.report_prompt(
            state["question"], state["rows"], state["row_count"],
            persona, state.get("mask_notes", []),
        ))
        tracer.event("write_report", persona=persona.get("name", "default"),
                     row_count=state["row_count"])
        return _finish({}, resp.content)

    def answer_schema(state: AgentState) -> dict:
        resp = llm.invoke(prompts.schema_prompt(state["question"], SCHEMA_TEXT))
        tracer.event("answer_schema")
        return _finish({}, resp.content)

    def out_of_scope(state: AgentState) -> dict:
        tracer.event("out_of_scope")
        return _finish({}, OUT_OF_SCOPE_MSG)

    def graceful_fail(state: AgentState) -> dict:
        tracer.event("graceful_fail", error_class=state.get("error_class"),
                     attempts=state.get("attempts"))
        return _finish({}, (
            "I couldn't get a reliable answer after several attempts "
            f"(last problem: {state.get('error_class', 'unknown')}). "
            "Try narrowing the question - a shorter date range or a specific "
            "state/category usually helps."
        ))

    def manage_delete(state: AgentState) -> dict:
        data = prompts.extract_json(llm.invoke(prompts.filter_prompt(state["question"])).content)
        keyword = data.get("keyword") or None
        today = datetime.now(timezone.utc).date().isoformat() if data.get("today") \
            or re.search(r"\btoday\b", state["question"], re.I) else None
        matches = reports_repo.find(state["user_id"], keyword=keyword, on_date=today)
        tracer.event("manage_delete", keyword=keyword, today=today,
                     match_count=len(matches))
        if not matches:
            return _finish({}, "You have no saved reports matching that - nothing to delete.")
        count = len(matches)
        noun = "report" if count == 1 else "reports"
        answer = interrupt({
            "action": "delete_reports",
            "count": count,
            "titles": [m.title for m in matches],
            "instruction": f'Type "delete {count} {noun}" to confirm, anything else to cancel.',
        })
        if not confirm_matches(str(answer), count):
            tracer.event("delete_cancelled")
            return _finish({}, "Cancelled - nothing was deleted.")
        deleted = reports_repo.soft_delete(state["user_id"], [m.id for m in matches])
        tracer.event("delete_confirmed", deleted=deleted)
        return _finish({}, f"Deleted {deleted} {noun}. They can be restored within 30 days.")

    def route_intent(state: AgentState) -> str:
        return {
            "analysis": "retrieve",
            "schema": "answer_schema",
            "delete_reports": "manage_delete",
        }.get(state["intent"], "out_of_scope")

    def after_validate(state: AgentState) -> str:
        if not state.get("feedback"):
            return "execute"
        if state.get("attempts", 0) < settings.max_repair_attempts:
            return "generate_sql"
        return "graceful_fail"

    def after_execute(state: AgentState) -> str:
        if not state.get("feedback"):
            return "write_report"
        if state.get("attempts", 0) < settings.max_repair_attempts:
            return "generate_sql"
        return "graceful_fail"

    g = StateGraph(AgentState)
    for name, fn in [
        ("route", route), ("retrieve", retrieve), ("generate_sql", generate_sql),
        ("validate", validate), ("execute", execute), ("write_report", write_report),
        ("answer_schema", answer_schema), ("out_of_scope", out_of_scope),
        ("graceful_fail", graceful_fail), ("manage_delete", manage_delete),
    ]:
        g.add_node(name, fn)

    g.set_entry_point("route")
    g.add_conditional_edges("route", route_intent,
                            {"retrieve": "retrieve", "answer_schema": "answer_schema",
                             "manage_delete": "manage_delete", "out_of_scope": "out_of_scope"})
    g.add_edge("retrieve", "generate_sql")
    g.add_edge("generate_sql", "validate")
    g.add_conditional_edges("validate", after_validate,
                            {"execute": "execute", "generate_sql": "generate_sql",
                             "graceful_fail": "graceful_fail"})
    g.add_conditional_edges("execute", after_execute,
                            {"write_report": "write_report", "generate_sql": "generate_sql",
                             "graceful_fail": "graceful_fail"})
    for terminal in ["write_report", "answer_schema", "out_of_scope",
                     "graceful_fail", "manage_delete"]:
        g.add_edge(terminal, END)

    if checkpointer is None:
        from langgraph.checkpoint.memory import InMemorySaver
        checkpointer = InMemorySaver()
    return g.compile(checkpointer=checkpointer)
