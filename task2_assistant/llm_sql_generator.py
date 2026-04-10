"""LLM-driven SQL generator that produces SQL from natural language questions."""
from __future__ import annotations

import logging
import re
from typing import Any

from .metadata import MetadataRepository
from .models import DialogueState, QueryPlan

logger = logging.getLogger(__name__)

# ── DDL schema builder ──────────────────────────────────────────────

# Common columns shared by all financial tables
_COMMON_COLS = {
    "stock_code": "stock_code   VARCHAR(6)   COMMENT '股票代码'",
    "stock_abbr": "stock_abbr   VARCHAR(20)  COMMENT '股票简称'",
    "report_period": "report_period VARCHAR(10)  COMMENT '报告期，格式如 2024FY, 2024Q1, 2024HY, 2024Q3'",
    "report_year": "report_year  INT          COMMENT '报告年份'",
}

# Column type mapping heuristics
_NUMERIC_KEYWORDS = ("额", "率", "比", "益", "值", "量", "数", "占比", "权重")
_TEXT_KEYWORDS = ("名称", "类型", "代码", "编号")


def _guess_column_type(field_name: str, chinese_label: str) -> str:
    label = chinese_label + field_name
    if any(kw in label for kw in _NUMERIC_KEYWORDS):
        return "DECIMAL(20,4)"
    if any(kw in label for kw in _TEXT_KEYWORDS):
        return "VARCHAR(100)"
    return "DECIMAL(20,4)"


def build_ddl_schema(metadata: MetadataRepository) -> str:
    """Build a CREATE TABLE DDL string from the loaded metadata."""
    parts: list[str] = []
    for table_name in metadata.table_names:
        fields = metadata.fields_by_table.get(table_name, {})
        cols = list(_COMMON_COLS.values())
        for field_name, field_meta in fields.items():
            if field_name in _COMMON_COLS:
                continue
            col_type = _guess_column_type(field_name, field_meta.chinese_label)
            comment = field_meta.chinese_label
            if field_meta.unit:
                comment += f"（{field_meta.unit}）"
            cols.append(f"  {field_name}  {col_type}  COMMENT '{comment}'")
        table_ddl = f"CREATE TABLE {table_name} (\n" + ",\n".join(cols) + "\n);"
        parts.append(table_ddl)
    return "\n\n".join(parts)


# ── Few-shot examples ───────────────────────────────────────────────

_FEW_SHOT_EXAMPLES = [
    {
        "question": "金花股份2025年第三季度的利润总额是多少",
        "sql": "SELECT total_profit FROM income_sheet WHERE stock_abbr = '金花股份' AND report_period = '2025Q3' LIMIT 1;",
    },
    {
        "question": "华润三九近几年的营业总收入变化趋势",
        "sql": "SELECT report_period, total_operating_revenue FROM income_sheet WHERE stock_abbr = '华润三九' AND report_year BETWEEN 2023 AND 2025 ORDER BY report_year, CASE WHEN report_period LIKE '%Q1' THEN 1 WHEN report_period LIKE '%HY' OR report_period LIKE '%H1' THEN 2 WHEN report_period LIKE '%Q3' THEN 3 WHEN report_period LIKE '%FY' THEN 4 ELSE 5 END;",
    },
    {
        "question": "2024年利润总额最高的前10家公司",
        "sql": "SELECT stock_abbr, stock_code, total_profit FROM income_sheet WHERE report_period = '2024FY' ORDER BY total_profit DESC LIMIT 10;",
    },
    {
        "question": "金花股份2024年的资产负债率和净资产收益率分别是多少",
        "sql": "SELECT asset_liability_ratio, roe FROM balance_sheet WHERE stock_abbr = '金花股份' AND report_period = '2024FY' LIMIT 1;",
    },
    {
        "question": "2024年营业总收入超过50亿的公司有哪些",
        "sql": "SELECT stock_abbr, total_operating_revenue FROM income_sheet WHERE report_period = '2024FY' AND total_operating_revenue > 500000 GROUP BY stock_abbr, total_operating_revenue ORDER BY total_operating_revenue DESC;",
    },
]


def _build_few_shot_block() -> str:
    lines: list[str] = []
    for ex in _FEW_SHOT_EXAMPLES:
        lines.append(f"问题：{ex['question']}")
        lines.append(f"SQL：{ex['sql']}")
        lines.append("")
    return "\n".join(lines)


# ── Prompt builder ──────────────────────────────────────────────────

def build_sql_generation_prompt(
    question: str,
    ddl: str,
    state: DialogueState | None = None,
    analysis_type: str = "single_value",
) -> str:
    """Build the full prompt for LLM SQL generation."""
    context_block = ""
    if state:
        context_parts: list[str] = []
        if state.company_name:
            context_parts.append(f"公司={state.company_name}")
        if state.metric_name:
            context_parts.append(f"指标={state.metric_name}")
        if state.report_period:
            context_parts.append(f"报告期={state.report_period}")
        if state.year_start and state.year_end:
            context_parts.append(f"年份范围={state.year_start}-{state.year_end}")
        if context_parts:
            context_block = f"\n历史对话上下文：{'，'.join(context_parts)}\n"

    type_hint = ""
    if analysis_type == "single_value":
        type_hint = "\n7. 这是一个单值查询，只返回一个数值，SQL 末尾加 LIMIT 1\n"
    elif analysis_type == "trend":
        type_hint = "\n7. 这是一个趋势查询，SELECT 中包含 report_period，按时间排序，不要加 LIMIT 1\n"

    return (
        "你是一个专业的财务数据库 SQL 生成器。根据用户问题和数据库 schema，生成正确的 SQL 查询。\n"
        "规则：\n"
        "1. 只输出一条 SQL，不要附加任何解释\n"
        "2. SQL 必须以 SELECT 开头，以分号结尾\n"
        "3. 公司匹配用 stock_abbr 字段，也可同时用 stock_code 做双重匹配\n"
        "4. report_period 格式为 2024FY（年报）、2024Q1（一季报）、2024HY（半年报）、2024Q3（三季报）\n"
        "5. 趋势查询需要 ORDER BY report_year 和季度排序\n"
        "6. 如果是多轮对话，利用历史上下文补充缺失信息\n"
        f"{type_hint}\n"
        f"数据库 Schema：\n{ddl}\n\n"
        f"示例：\n{_build_few_shot_block()}\n"
        f"{context_block}"
        f"问题：{question}\n"
        "SQL："
    )


# ── SQL generator class ─────────────────────────────────────────────

class LLMSQLGenerator:
    """Generate SQL using LLM with DDL schema and few-shot examples."""

    def __init__(self, metadata: MetadataRepository, llm: Any) -> None:
        self.metadata = metadata
        self.llm = llm
        self._ddl: str | None = None

    @property
    def ddl(self) -> str:
        if self._ddl is None:
            self._ddl = build_ddl_schema(self.metadata)
        return self._ddl

    def generate(self, question: str, plan: QueryPlan, state: DialogueState | None = None) -> str:
        """Generate SQL for the given question. Returns SQL string or '无'."""
        if not self.llm or not self.llm.available:
            return "无"

        # If the plan has a clarification question, no SQL needed
        if plan.clarification_question:
            return "无"

        try:
            prompt = build_sql_generation_prompt(question, self.ddl, state=state, analysis_type=plan.analysis_type)
            raw = self.llm.chat([{"role": "user", "content": prompt}], max_tokens=1024, temperature=0.0)
            sql = self._clean_sql(raw)
            if sql:
                plan.trace_notes.append("LLM生成SQL")
                # Sync plan analysis_type with actual SQL shape
                self._sync_analysis_type(sql, plan)
                return sql
        except Exception as e:
            logger.warning("LLM SQL generation failed: %s", e)

        return "无"

    @staticmethod
    def _sync_analysis_type(sql: str, plan: QueryPlan) -> None:
        """Detect if SQL is a trend query and update plan accordingly."""
        sql_upper = sql.upper()
        is_trend = (
            "ORDER BY" in sql_upper
            and ("report_year" in sql_upper or "report_period" in sql_upper)
            and "LIMIT 1" not in sql_upper
        )
        if is_trend and plan.analysis_type != "trend":
            plan.analysis_type = "trend"
            plan.need_chart = True
            plan.chart_type = "折线图"
            plan.trace_notes.append("SQL类型检测→trend")

    @staticmethod
    def _clean_sql(raw: str) -> str | None:
        """Extract and validate SQL from LLM response."""
        text = raw.strip()
        # Remove markdown code fences
        if text.startswith("```"):
            lines = text.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            text = "\n".join(lines).strip()

        # Find the SQL statement
        text = text.replace("\n", " ")
        match = re.search(r"(SELECT\s+.+?);", text, re.IGNORECASE | re.DOTALL)
        if not match:
            return None

        sql = match.group(1).strip()
        # Normalize whitespace
        sql = re.sub(r"\s+", " ", sql)
        # Remove backticks
        sql = sql.replace("`", "")
        return sql + ";"