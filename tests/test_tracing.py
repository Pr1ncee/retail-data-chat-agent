import json

from agent.tracing import Tracer


def test_events_share_trace_id_and_append_jsonl(tmp_path):
    tracer = Tracer(str(tmp_path / "traces"))
    trace_id = tracer.start_turn("manager_a")
    tracer.event("route", intent="analysis")
    tracer.event("execute", sql="SELECT 1", error=None)

    files = list((tmp_path / "traces").glob("*.jsonl"))
    assert len(files) == 1
    records = [json.loads(line) for line in files[0].read_text().splitlines()]
    assert [r["event"] for r in records] == ["turn_start", "route", "execute"]
    assert {r["trace_id"] for r in records} == {trace_id}
    assert records[1]["intent"] == "analysis"


def test_new_turn_gets_new_trace_id(tmp_path):
    tracer = Tracer(str(tmp_path))
    a = tracer.start_turn("u")
    b = tracer.start_turn("u")
    assert a != b
