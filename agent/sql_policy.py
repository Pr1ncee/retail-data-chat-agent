from __future__ import annotations

from dataclasses import dataclass, field

import sqlglot
from sqlglot import exp

FORBIDDEN_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter)


@dataclass
class PolicyResult:
    ok: bool
    sql: str
    violations: list[str] = field(default_factory=list)


def validate_sql(
    sql: str,
    *,
    allowed_tables: set[str],
    blocked_columns: set[str],
    dataset: str,
    row_limit: int,
) -> PolicyResult:
    try:
        statements = [s for s in sqlglot.parse(sql, read="bigquery") if s is not None]
    except sqlglot.errors.ParseError as e:
        return PolicyResult(False, sql, [f"parse_error: {e}"])

    if len(statements) != 1:
        return PolicyResult(False, sql, ["multiple_statements: submit exactly one SELECT statement"])
    tree = statements[0]

    if not isinstance(tree, (exp.Select, exp.Union)):
        return PolicyResult(False, sql, [f"not_a_select: {type(tree).__name__} is not allowed"])

    violations: list[str] = []

    for node_cls in FORBIDDEN_NODES:
        if next(iter(tree.find_all(node_cls)), None) is not None:
            violations.append(f"forbidden_operation: {node_cls.__name__.upper()} is not allowed")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        # Normalize table name — may be "orders" or "project.dataset.orders" if
        # sqlglot parses the fully-backticked identifier as a single string.
        raw = table.name
        name = raw.split(".")[-1].lower()
        if name in cte_names:
            continue
        if name not in allowed_tables:
            violations.append(f"table_not_allowed: {name}")
        qualifier_parts: list[str] = []
        if table.catalog:
            qualifier_parts.append(table.catalog)
        if table.db:
            qualifier_parts.append(table.db)
        if not qualifier_parts and "." in raw:
            # single-identifier form like "project.dataset.table"
            qualifier_parts = raw.split(".")[:-1]
        qualifier = ".".join(qualifier_parts)
        if qualifier and qualifier.lower() != dataset.lower():
            violations.append(f"dataset_not_allowed: {qualifier}")

    for select in tree.find_all(exp.Select):
        for proj in select.expressions:
            if isinstance(proj, exp.Star) or (
                isinstance(proj, exp.Column) and isinstance(proj.this, exp.Star)
            ):
                violations.append("star_select: list columns explicitly, never use SELECT *")

    for column in tree.find_all(exp.Column):
        if column.name.lower() in blocked_columns:
            violations.append(
                f"blocked_column: {column.name} is restricted PII and must never be queried"
            )

    if violations:
        return PolicyResult(False, sql, sorted(set(violations)))

    if next(iter(tree.find_all(exp.Limit)), None) is None:
        if isinstance(tree, exp.Select):
            tree = tree.limit(row_limit)
        else:
            return PolicyResult(False, sql, ["missing_limit: add an explicit LIMIT clause"])

    return PolicyResult(True, tree.sql(dialect="bigquery"), [])
