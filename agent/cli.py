from __future__ import annotations

import argparse
import sqlite3
import sys

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import Command

from agent.config import Settings
from agent.executor import SafeExecutor
from agent.golden import TrioStore
from agent.graph import build_graph
from agent.llm import build_llm
from agent.reports import ReportsRepo
from agent.tracing import Tracer

BANNER = """Retail Data Analysis Assistant  (type your question, /quit to exit)
Ask about sales, customers, products - or manage your saved reports."""


def main() -> int:
    parser = argparse.ArgumentParser(description="Retail data-analysis chat agent")
    parser.add_argument("--user", required=True, help="user id, e.g. manager_a")
    args = parser.parse_args()

    settings = Settings.from_env()
    if not settings.google_api_key:
        print("ERROR: GOOGLE_API_KEY is not set. Copy .env.example to .env and fill it in.")
        return 1

    from agent.bq_client import BigQueryRunner
    try:
        runner = BigQueryRunner(project_id=settings.bq_project)
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: could not initialize BigQuery client: {e}\n"
              "Run: gcloud auth application-default login")
        return 1

    tracer = Tracer(settings.traces_dir)
    repo = ReportsRepo(settings.reports_db)
    checkpointer = SqliteSaver(
        sqlite3.connect(settings.checkpoints_db, check_same_thread=False)
    )
    graph = build_graph(
        llm=build_llm(settings),
        executor=SafeExecutor(runner, settings),
        trio_store=TrioStore(settings.golden_dir),
        reports_repo=repo,
        tracer=tracer,
        settings=settings,
        checkpointer=checkpointer,
    )
    config = {"configurable": {"thread_id": f"{args.user}-cli"}}

    print(BANNER)
    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in {"/quit", "/exit", "quit", "exit"}:
            break
        if not text:
            continue

        trace_id = tracer.start_turn(args.user)
        try:
            result = graph.invoke(
                {"messages": [HumanMessage(text)], "user_id": args.user}, config
            )
            while result.get("__interrupt__"):
                payload = result["__interrupt__"][0].value
                print(f"\nagent> This will permanently delete {payload['count']} report(s):")
                for title in payload["titles"]:
                    print(f"        - {title}")
                print(f"        {payload['instruction']}")
                answer = input("confirm> ").strip()
                result = graph.invoke(Command(resume=answer), config)
        except Exception as e:  # noqa: BLE001
            tracer.event("fatal", error=str(e)[:500])
            print(f"agent> Something went wrong ({type(e).__name__}). "
                  f"Your session is saved - please try again. [trace {trace_id}]")
            continue

        print(f"\nagent> {result.get('report', '(no response)')}")

        if result.get("intent") == "analysis" and result.get("row_count", 0) > 0:
            save = input("save this as a report? (y/n)> ").strip().lower()
            if save.startswith("y"):
                rid = repo.save(args.user, title=result["question"][:80],
                                body=result["report"])
                print(f"agent> Saved as report #{rid}.")

    print("bye!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
