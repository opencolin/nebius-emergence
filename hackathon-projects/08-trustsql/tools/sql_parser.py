"""SQL parsing via sqlglot."""

from __future__ import annotations

import sqlglot
from sqlglot import exp

from models.verification import JoinInfo, ParsedSQL


def parse_sql(sql: str, dialect: str = "snowflake") -> ParsedSQL:
    result = ParsedSQL(raw_sql=sql)
    try:
        expressions = sqlglot.parse(sql, read=dialect)
    except Exception:
        try:
            expressions = sqlglot.parse(sql, read="")
        except Exception:
            return result

    if not expressions:
        return result

    for expression in expressions:
        if expression is None:
            continue
        for table in expression.find_all(exp.Table):
            name = _table_name(table)
            if name and name not in result.tables:
                result.tables.append(name)

        for join in expression.find_all(exp.Join):
            on = join.args.get("on")
            result.joins.append(
                JoinInfo(
                    join_type=join.kind or "INNER",
                    left_table="",
                    right_table=_table_name(join.this) if join.this else "",
                    condition=on.sql(dialect=dialect) if on else "",
                )
            )

        for select in expression.find_all(exp.Select):
            for proj in select.expressions:
                result.select_expressions.append(proj.sql(dialect=dialect))
                if isinstance(proj, exp.Alias):
                    inner = proj.this
                else:
                    inner = proj
                if isinstance(inner, (exp.Count, exp.Sum, exp.Avg, exp.Min, exp.Max)):
                    result.aggregations.append(inner.sql(dialect=dialect))

            if select.args.get("group"):
                for g in select.args["group"].expressions:
                    result.group_by.append(g.sql(dialect=dialect))

        for where in expression.find_all(exp.Where):
            result.where_clauses.append(where.this.sql(dialect=dialect))

        for having in expression.find_all(exp.Having):
            result.having_clauses.append(having.this.sql(dialect=dialect))

    return result


def _table_name(table: exp.Table) -> str:
    parts = []
    if table.catalog:
        parts.append(table.catalog)
    if table.db:
        parts.append(table.db)
    parts.append(table.name)
    return ".".join(parts) if parts else table.name
