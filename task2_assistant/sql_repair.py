from __future__ import annotations

import difflib
import logging
import re

from .metadata import MetadataRepository
from .models import QueryPlan
from .prompting import build_sql_repair_prompt

logger = logging.getLogger(__name__)


class SQLRepairEngine:
    def __init__(self, metadata: MetadataRepository, llm=None) -> None:
        self.metadata = metadata
        self.llm = llm

    def repair_sql(self, sql: str, plan: QueryPlan, error: str) -> str | None:
        repaired = sql.strip()
        if not repaired:
            return None

        repaired = repaired.replace("`", "")
        if not repaired.endswith(";"):
            repaired += ";"

        table_match = re.search(r"no such table: ([\w_]+)", error, re.IGNORECASE)
        if table_match:
            bad_table = table_match.group(1)
            target_table = plan.table_name or self._closest(bad_table, self.metadata.table_names)
            if target_table:
                repaired = re.sub(rf"\b{re.escape(bad_table)}\b", target_table, repaired)

        column_match = re.search(r"no such column: ([\w_]+)", error, re.IGNORECASE)
        if column_match:
            bad_column = column_match.group(1)
            candidate_columns = self.metadata.get_table_columns(plan.table_name or "") + [
                "stock_code",
                "stock_abbr",
                "report_period",
                "report_year",
            ]
            target_column = plan.metric_column if plan.metric_column in candidate_columns else self._closest(bad_column, candidate_columns)
            if target_column:
                repaired = re.sub(rf"\b{re.escape(bad_column)}\b", target_column, repaired)

        if repaired != sql:
            return repaired

        if self.llm and self.llm.available:
            try:
                return self._repair_with_llm(sql, plan, error)
            except Exception as e:
                logger.warning("LLM SQL repair failed, returning None: %s", e)

        return None

    def _repair_with_llm(self, sql: str, plan: QueryPlan, error: str) -> str | None:
        prompt = build_sql_repair_prompt(plan.raw_question or "", plan, sql, error)
        repaired = self.llm.chat([{"role": "user", "content": prompt}])
        repaired = repaired.strip()
        if repaired and repaired.upper().startswith("SELECT"):
            if not repaired.endswith(";"):
                repaired += ";"
            return repaired
        return None

    def repair_empty_result(self, sql: str, plan: QueryPlan) -> str | None:
        if plan.analysis_type != "single_value" or not plan.table_name or not plan.metric_column or not plan.company_name:
            return None
        if not plan.report_year:
            return None

        if plan.stock_code:
            company_clause = f"(stock_abbr = '{plan.company_name}' OR stock_code = '{plan.stock_code}')"
        else:
            company_clause = f"stock_abbr = '{plan.company_name}'"

        fallback_sql = (
            f"SELECT {plan.metric_column}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE {company_clause}\n"
            f"  AND report_year = {plan.report_year}\n"
            f"ORDER BY CASE\n"
            f"  WHEN report_period LIKE '%Q1' THEN 1\n"
            f"  WHEN report_period LIKE '%H1' THEN 2\n"
            f"  WHEN report_period LIKE '%Q3' THEN 3\n"
            f"  WHEN report_period LIKE '%FY' THEN 4\n"
            f"  ELSE 5\n"
            f"END DESC\n"
            f"LIMIT 1;"
        )
        return fallback_sql if fallback_sql != sql else None

    @staticmethod
    def _closest(token: str, choices: list[str] | tuple[str, ...]) -> str | None:
        matches = difflib.get_close_matches(token, list(choices), n=1, cutoff=0.4)
        return matches[0] if matches else None
