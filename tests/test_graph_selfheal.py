import json

import pandas as pd
from langchain_core.messages import HumanMessage

from agent.executor import ExecResult
from agent.graph import build_graph
from agent.prompts import MARK_REPORT, MARK_ROUTER, MARK_SQL
from tests.conftest import FakeExecutor, ScriptedLLM

T = "`bigquery-public-data.thelook_ecommerce"
ROUTE = {MARK_ROUTER: json.dumps({"intent": "analysis", "question": "monthly revenue"})}
BAD_SQL = f"SELECT revenu FROM {T}.order_items` LIMIT 5"
PII_SQL = f"SELECT email FROM {T}.users` LIMIT 5"
GOOD_SQL = f"SELECT COUNT(*) AS n FROM {T}.order_items` LIMIT 5"


def invoke(graph, text="monthly revenue", thread="t1"):
    return graph.invoke(
        {"messages": [HumanMessage(text)], "user_id": "manager_a"},
        {"configurable": {"thread_id": thread}},
    )


def test_bigquery_error_triggers_one_repair_then_success(settings, tracer, repo, trio_store):
    llm = ScriptedLLM({
        **ROUTE,
        MARK_SQL: [f"```sql\n{BAD_SQL}\n```", f"```sql\n{GOOD_SQL}\n```"],
        MARK_REPORT: "All good: 42 items.",
    })
    executor = FakeExecutor([
        ExecResult(False, None, "semantic", "Unrecognized name: revenu"),
        ExecResult(True, pd.DataFrame({"n": [42]})),
    ])
    graph = build_graph(llm, executor, trio_store, repo, tracer, settings)

    result = invoke(graph)

    assert result["attempts"] == 1
    assert result["report"].startswith("All good")
    assert len(executor.calls) == 2


def test_policy_violation_repaired_without_hitting_bigquery(settings, tracer, repo, trio_store):
    llm = ScriptedLLM({
        **ROUTE,
        MARK_SQL: [f"```sql\n{PII_SQL}\n```", f"```sql\n{GOOD_SQL}\n```"],
        MARK_REPORT: "Done.",
    })
    executor = FakeExecutor([ExecResult(True, pd.DataFrame({"n": [1]}))])
    graph = build_graph(llm, executor, trio_store, repo, tracer, settings)

    result = invoke(graph)

    assert result["report"] == "Done."
    assert len(executor.calls) == 1
    assert "email" not in executor.calls[0]


def test_gives_up_gracefully_after_max_repairs(settings, tracer, repo, trio_store):
    llm = ScriptedLLM({**ROUTE, MARK_SQL: f"```sql\n{BAD_SQL}\n```"})
    executor = FakeExecutor([
        ExecResult(False, None, "semantic", "Unrecognized name: revenu"),
        ExecResult(False, None, "semantic", "Unrecognized name: revenu"),
        ExecResult(False, None, "semantic", "Unrecognized name: revenu"),
    ])
    graph = build_graph(llm, executor, trio_store, repo, tracer, settings)

    result = invoke(graph)

    assert result["attempts"] == settings.max_repair_attempts
    assert "couldn't" in result["report"].lower()
    assert len(executor.calls) == 3


def test_empty_result_retried_once_then_reported_honestly(settings, tracer, repo, trio_store):
    llm = ScriptedLLM({
        **ROUTE,
        MARK_SQL: f"```sql\n{GOOD_SQL}\n```",
        MARK_REPORT: "No data matched that filter.",
    })
    empty = pd.DataFrame({"n": []})
    executor = FakeExecutor([ExecResult(True, empty), ExecResult(True, empty)])
    graph = build_graph(llm, executor, trio_store, repo, tracer, settings)

    result = invoke(graph)

    assert len(executor.calls) == 2
    assert result["row_count"] == 0
    assert "no data" in result["report"].lower()
