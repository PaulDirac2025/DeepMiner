from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class CompanyProfile:
    stock_code: str
    stock_abbr: str
    company_name: str
    exchange: str
    industry: str


@dataclass(frozen=True)
class MetricDefinition:
    canonical_name: str
    aliases: tuple[str, ...]
    table_name: str
    column_name: str
    chinese_label: str
    unit: str = ""


@dataclass
class QueryPlan:
    raw_question: str
    normalized_question: str = ""
    company_name: str | None = None
    stock_code: str | None = None
    metric_name: str | None = None
    table_name: str | None = None
    metric_column: str | None = None
    metric_names: list[str] = field(default_factory=list)
    metric_columns: list[str] = field(default_factory=list)
    report_period: str | None = None
    report_year: int | None = None
    year_start: int | None = None
    year_end: int | None = None
    analysis_type: str = "single_value"  # single_value, trend, comparison, ranking, aggregation
    need_chart: bool = False
    chart_type: str = "无"  # 折线图, 柱状图, 饼图
    missing_slots: list[str] = field(default_factory=list)
    clarification_question: str | None = None
    follow_up: bool = False
    trace_notes: list[str] = field(default_factory=list)
    # New fields for extended analysis types
    compare_company_name: str | None = None  # comparison: second company
    compare_metric_column: str | None = None  # comparison: second metric
    filter_condition: str | None = None  # e.g. "asset_liability_ratio > 50"
    rank_order: str = "DESC"  # ranking: ASC or DESC
    rank_limit: int = 10  # ranking: top N
    aggregation_type: str | None = None  # aggregation: sum, avg, max, min
    calc_type: str | None = None  # yoy, qoq, growth (同比/环比/增速)
    group_by: str | None = None  # industry, exchange, stock_abbr

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DialogueState:
    company_name: str | None = None
    stock_code: str | None = None
    metric_name: str | None = None
    table_name: str | None = None
    metric_column: str | None = None
    report_period: str | None = None
    report_year: int | None = None
    year_start: int | None = None
    year_end: int | None = None
    analysis_type: str | None = None
    need_chart: bool | None = None
    chart_type: str | None = None


@dataclass
class ExecutionResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    error: str | None = None
    dry_run: bool = False
    executed_sql: str | None = None


@dataclass
class ConversationRun:
    question_id: str
    question_payload: list[dict[str, Any]]
    sql: str
    chart_format: str
    answer_payload: list[dict[str, Any]]
