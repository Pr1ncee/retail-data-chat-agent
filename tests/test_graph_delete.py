import json

from langchain_core.messages import HumanMessage
from langgraph.types import Command

from agent.graph import build_graph, confirm_matches
from agent.prompts import MARK_FILTER
from tests.conftest import FakeExecutor, ScriptedLLM

FILTER_CLIENT_X = {MARK_FILTER: json.dumps({"keyword": "client x", "today": False})}


def start(graph, text, thread="d1"):
    return graph.invoke(
        {"messages": [HumanMessage(text)], "user_id": "manager_a"},
        {"configurable": {"thread_id": thread}},
    )


def resume(graph, answer, thread="d1"):
    return graph.invoke(Command(resume=answer), {"configurable": {"thread_id": thread}})


def seeded_graph(settings, tracer, repo, trio_store, script):
    repo.save("manager_a", "Client X Q1 spend", "body mentions client x")
    repo.save("manager_a", "Client X churn", "more client x analysis")
    repo.save("manager_b", "Client X private", "belongs to someone else")
    return build_graph(ScriptedLLM(script), FakeExecutor([]), trio_store, repo,
                       tracer, settings)


def test_confirm_matches_is_strict():
    assert confirm_matches("delete 2 reports", 2)
    assert confirm_matches("  DELETE   2   REPORTS ", 2)
    assert confirm_matches("delete 1 report", 1)
    assert not confirm_matches("delete 3 reports", 2)
    assert not confirm_matches("yes", 2)
    assert not confirm_matches("ok go ahead", 2)


def test_delete_pauses_with_preview_scoped_to_owner(settings, tracer, repo, trio_store):
    graph = seeded_graph(settings, tracer, repo, trio_store, FILTER_CLIENT_X)

    result = start(graph, "Delete all reports mentioning Client X")

    (intr,) = result["__interrupt__"]
    assert intr.value["count"] == 2
    assert "Client X private" not in intr.value["titles"]


def test_confirmation_executes_soft_delete(settings, tracer, repo, trio_store):
    graph = seeded_graph(settings, tracer, repo, trio_store, FILTER_CLIENT_X)
    start(graph, "Delete all reports mentioning Client X")

    result = resume(graph, "delete 2 reports")

    assert "Deleted 2 reports" in result["report"]
    assert repo.find("manager_a", keyword="client x") == []
    assert len(repo.find("manager_b", keyword="client x")) == 1


def test_anything_else_cancels(settings, tracer, repo, trio_store):
    graph = seeded_graph(settings, tracer, repo, trio_store, FILTER_CLIENT_X)
    start(graph, "Delete all reports mentioning Client X")

    result = resume(graph, "yes")

    assert "Cancelled" in result["report"]
    assert len(repo.find("manager_a", keyword="client x")) == 2


def test_no_matches_ends_cleanly_without_interrupt(settings, tracer, repo, trio_store):
    graph = seeded_graph(
        settings, tracer, repo, trio_store,
        {MARK_FILTER: json.dumps({"keyword": "nonexistent client", "today": False})},
    )

    result = start(graph, "Delete all reports mentioning Nonexistent Client")

    assert "__interrupt__" not in result
    assert "nothing to delete" in result["report"].lower()
