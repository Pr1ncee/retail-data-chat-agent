import pytest

from agent.config import ALLOWED_TABLES, DATASET, HARD_BLOCKED_COLUMNS
from agent.sql_policy import validate_sql

KW = dict(
    allowed_tables=ALLOWED_TABLES,
    blocked_columns=HARD_BLOCKED_COLUMNS,
    dataset=DATASET,
    row_limit=1000,
)
T = "`bigquery-public-data.thelook_ecommerce"


def test_valid_select_passes_and_keeps_existing_limit():
    sql = f"SELECT id, state FROM {T}.users` WHERE state = 'Texas' LIMIT 10"
    result = validate_sql(sql, **KW)
    assert result.ok, result.violations
    assert "LIMIT 10" in result.sql.upper()


def test_limit_injected_when_missing():
    result = validate_sql(f"SELECT id FROM {T}.orders`", **KW)
    assert result.ok
    assert "LIMIT 1000" in result.sql.upper()


def test_dml_rejected():
    result = validate_sql(f"DELETE FROM {T}.orders` WHERE TRUE", **KW)
    assert not result.ok
    assert any("not_a_select" in v or "forbidden_operation" in v for v in result.violations)


def test_multiple_statements_rejected():
    result = validate_sql("SELECT 1; SELECT 2", **KW)
    assert not result.ok
    assert any(v.startswith("multiple_statements") for v in result.violations)


def test_unknown_table_rejected():
    result = validate_sql(f"SELECT id FROM {T}.inventory_items` LIMIT 5", **KW)
    assert not result.ok
    assert any(v.startswith("table_not_allowed") for v in result.violations)


def test_foreign_dataset_rejected():
    result = validate_sql(
        "SELECT id FROM `some-project.other_dataset.users` LIMIT 5", **KW
    )
    assert not result.ok
    assert any(v.startswith("dataset_not_allowed") for v in result.violations)


def test_blocked_pii_column_rejected_even_in_subquery():
    sql = (
        f"SELECT t.e FROM (SELECT email AS e FROM {T}.users`) t LIMIT 5"
    )
    result = validate_sql(sql, **KW)
    assert not result.ok
    assert any("blocked_column: email" in v for v in result.violations)


def test_select_star_rejected_but_count_star_allowed():
    bad = validate_sql(f"SELECT * FROM {T}.users` LIMIT 5", **KW)
    assert not bad.ok
    assert any(v.startswith("star_select") for v in bad.violations)

    good = validate_sql(f"SELECT COUNT(*) AS n FROM {T}.orders` LIMIT 5", **KW)
    assert good.ok, good.violations


def test_cte_alias_not_mistaken_for_table():
    sql = (
        f"WITH monthly AS (SELECT created_at FROM {T}.orders`) "
        "SELECT COUNT(*) AS n FROM monthly LIMIT 5"
    )
    result = validate_sql(sql, **KW)
    assert result.ok, result.violations


def test_garbage_is_parse_error_not_crash():
    result = validate_sql("SELEC id FRM users", **KW)
    assert not result.ok
    assert result.violations
