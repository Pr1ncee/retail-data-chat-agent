from agent.golden import Trio
from agent.prompts import (
    MARK_REPORT, MARK_SQL, extract_json, extract_sql, load_persona,
    report_prompt, sql_prompt,
)

TRIO = Trio("t1", "Top customers?", "SELECT 1", "Analyst framing here", ("customers",))


def test_sql_prompt_contains_marker_schema_trios_and_rules():
    p = sql_prompt("top customers", "SCHEMA_HERE", [(TRIO, 0.5)], feedback=None)
    assert p.startswith(MARK_SQL)
    assert "SCHEMA_HERE" in p
    assert "Top customers?" in p and "SELECT 1" in p
    assert "never select" in p.lower() or "never query" in p.lower()


def test_sql_prompt_includes_repair_feedback_when_given():
    p = sql_prompt("q", "s", [], feedback="blocked_column: email is restricted")
    assert "blocked_column: email" in p


def test_report_prompt_carries_persona_and_masking_notes():
    persona = {"tone": "PIRATE-TONE", "format_rules": "USE-TABLES"}
    p = report_prompt("q", [{"n": 1}], 1, persona, ["dropped restricted PII column(s): email"])
    assert p.startswith(MARK_REPORT)
    assert "PIRATE-TONE" in p and "USE-TABLES" in p
    assert "dropped restricted PII column(s): email" in p


def test_extract_sql_handles_fence_and_raw():
    assert extract_sql("```sql\nSELECT 1\n```") == "SELECT 1"
    assert extract_sql("  SELECT 2  ") == "SELECT 2"


def test_extract_json_tolerates_noise():
    assert extract_json('prose {"intent": "analysis"} more') == {"intent": "analysis"}
    assert extract_json("no json at all") == {}


def test_persona_hot_reload_and_fallback(tmp_path):
    f = tmp_path / "persona.yaml"
    f.write_text("tone: cheerful\nformat_rules: tables\n")
    assert load_persona(str(f))["tone"] == "cheerful"
    f.write_text("tone: stern\nformat_rules: bullets\n")
    assert load_persona(str(f))["tone"] == "stern"
    assert "tone" in load_persona(str(tmp_path / "missing.yaml"))
