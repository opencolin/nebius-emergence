"""Domain models for TrustSQL verification pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CheckStatus(str, Enum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    SKIP = "skip"


class DataSourceMode(str, Enum):
    CRAFT = "craft"
    OFFLINE = "offline"


class SQLSourceMode(str, Enum):
    PASTE = "paste"
    GENERATED = "generated"


@dataclass
class CraftConnection:
    slug: str
    display_name: str
    database_fqn: str
    schema_fqn: str
    key_tables: list[str] = field(default_factory=list)


@dataclass
class GeneratedSQLMeta:
    sql: str
    explanation: str = ""
    assumptions: list[str] = field(default_factory=list)


@dataclass
class VerificationRequest:
    business_question: str
    sql: str
    craft_connection: str
    schema_fqn: str
    data_source_mode: DataSourceMode = DataSourceMode.CRAFT
    sql_source: SQLSourceMode = SQLSourceMode.PASTE
    generated_meta: GeneratedSQLMeta | None = None


@dataclass
class TermDefinition:
    term: str
    definition: str = ""
    sql_pattern: str = ""
    related_columns: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class BusinessIntent:
    metric: str = ""
    aggregation: str = ""
    entity_grain: str = ""
    time_range: str = ""
    required_filters: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    resolved_terms: dict[str, TermDefinition] = field(default_factory=dict)


@dataclass
class JoinInfo:
    join_type: str
    left_table: str
    right_table: str
    condition: str


@dataclass
class ParsedSQL:
    tables: list[str] = field(default_factory=list)
    joins: list[JoinInfo] = field(default_factory=list)
    select_expressions: list[str] = field(default_factory=list)
    group_by: list[str] = field(default_factory=list)
    where_clauses: list[str] = field(default_factory=list)
    having_clauses: list[str] = field(default_factory=list)
    aggregations: list[str] = field(default_factory=list)
    raw_sql: str = ""


@dataclass
class VerificationHypothesis:
    id: str
    description: str
    check_type: str
    severity: str = "medium"


@dataclass
class ValidationQuery:
    hypothesis_id: str
    sql: str
    check_type: str
    description: str = ""


@dataclass
class QueryResult:
    columns: list[str] = field(default_factory=list)
    rows: list[list[Any]] = field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    error: str | None = None

    def to_dict_rows(self) -> list[dict[str, Any]]:
        return [dict(zip(self.columns, row)) for row in self.rows]

    def summary(self) -> str:
        if self.error:
            return f"Error: {self.error}"
        if not self.rows:
            return "No rows returned"
        preview = self.to_dict_rows()[:5]
        return str(preview)


@dataclass
class CheckResult:
    hypothesis_id: str
    check_type: str
    status: CheckStatus
    validation_sql: str
    query_result: QueryResult
    metric_value: float | None = None
    reasoning: str = ""
    recommendation: str = ""


@dataclass
class DimensionScore:
    dimension: str
    label: str
    weight: float
    score: float
    status: CheckStatus
    reasoning: str = ""
    evidence: list[str] = field(default_factory=list)
    validation_sql: str = ""
    recommendation: str = ""


@dataclass
class VerificationCard:
    dimension: str
    label: str
    status: CheckStatus
    score: float
    reasoning: str = ""
    evidence: list[str] = field(default_factory=list)
    validation_sql: str = ""
    results_preview: str = ""
    recommendation: str = ""


@dataclass
class VerificationReport:
    confidence_score: float
    confidence_label: str
    cards: list[VerificationCard]
    corrected_sql: str
    summary: str
    original_sql: str
    business_question: str
    phase_log: list[str] = field(default_factory=list)
    mcp_tool_calls: list[str] = field(default_factory=list)
    correction_source: str = ""
    correction_explanation: str = ""
    corrected_sql_valid: bool = False
    corrected_sql_notes: str = ""
    sql_source: str = "paste"
    generated_sql_explanation: str = ""
    generated_sql_assumptions: list[str] = field(default_factory=list)


@dataclass
class VerificationState:
    request: VerificationRequest
    intent: BusinessIntent | None = None
    parsed_sql: ParsedSQL | None = None
    alignment_gaps: list[str] = field(default_factory=list)
    hypotheses: list[VerificationHypothesis] = field(default_factory=list)
    validation_queries: list[ValidationQuery] = field(default_factory=list)
    check_results: list[CheckResult] = field(default_factory=list)
    dimension_scores: list[DimensionScore] = field(default_factory=list)
    baseline_result: QueryResult | None = None
    confidence_score: float = 0.0
    corrected_sql: str | None = None
    report: VerificationReport | None = None
    current_phase: str = "init"
    phase_log: list[str] = field(default_factory=list)
    mcp_tool_calls: list[str] = field(default_factory=list)
