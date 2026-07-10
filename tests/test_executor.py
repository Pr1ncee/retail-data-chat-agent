from unittest.mock import MagicMock

import pandas as pd

from agent.config import Settings
from agent.executor import SafeExecutor, classify_error


def test_classify_error():
    assert classify_error("Syntax error: Unexpected keyword FRM at [1:8]") == "syntax"
    assert classify_error("Unrecognized name: total_spendd at [2:10]") == "semantic"
    assert classify_error("Not found: Table project.ds.foo") == "semantic"
    assert classify_error("Query exceeded limit for bytes billed: 100") == "cost"
    assert classify_error("Deadline of 60.0s exceeded") == "timeout"
    assert classify_error("503 Service Unavailable") == "transient"
    assert classify_error("something else entirely") == "unknown"


def test_run_success_passes_cost_guards_to_runner():
    runner = MagicMock()
    runner.execute_query.return_value = pd.DataFrame({"n": [1]})
    ex = SafeExecutor(runner, Settings())

    result = ex.run("SELECT 1 AS n LIMIT 1")

    assert result.ok and result.df is not None and len(result.df) == 1
    _, kwargs = runner.execute_query.call_args
    assert kwargs["maximum_bytes_billed"] == 2_000_000_000
    assert kwargs["timeout"] == 60.0


def test_run_failure_is_classified_not_raised():
    runner = MagicMock()
    runner.execute_query.side_effect = Exception("Syntax error: Unexpected FRM")
    ex = SafeExecutor(runner, Settings())

    result = ex.run("SELEC 1")

    assert not result.ok
    assert result.error_class == "syntax"
    assert "Syntax error" in result.error_message
