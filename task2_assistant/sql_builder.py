from __future__ import annotations

from .models import QueryPlan


class SQLBuilder:
    @staticmethod
    def build(plan: QueryPlan) -> str:
        if plan.clarification_question:
            return "无"
        if not plan.table_name or not plan.metric_column:
            return "无"

        if plan.calc_type in ("yoy", "qoq"):
            if plan.report_period:
                return SQLBuilder._build_single_value_yoy_qoq(plan)
            return SQLBuilder._build_yoy_qoq(plan)

        if plan.metric_columns and len(plan.metric_columns) > 1 and plan.analysis_type != "single_value":
            return SQLBuilder._build_multi_metric(plan)

        if plan.analysis_type == "aggregation":
            return SQLBuilder._build_aggregation(plan)

        if plan.group_by:
            return SQLBuilder._build_grouped(plan)

        builder = {
            "trend": SQLBuilder._build_trend,
            "comparison": SQLBuilder._build_comparison,
            "ranking": SQLBuilder._build_ranking,
            "aggregation": SQLBuilder._build_aggregation,
        }.get(plan.analysis_type)

        if builder:
            return builder(plan)

        if not plan.company_name:
            return "无"
        return SQLBuilder._build_single_value(plan)

    @staticmethod
    def _build_single_value(plan: QueryPlan) -> str:
        company_clause = SQLBuilder._build_company_clause(plan)
        report_period = SQLBuilder._quote(plan.report_period)
        return (
            f"SELECT {plan.metric_column}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE {company_clause}\n"
            f"  AND report_period = {report_period}\n"
            f"LIMIT 1;"
        )

    @staticmethod
    def _build_single_value_yoy_qoq(plan: QueryPlan) -> str:
        company_clause = SQLBuilder._build_company_clause(plan)
        report_period = SQLBuilder._quote(plan.report_period)
        col = plan.metric_column or ""
        if plan.calc_type == "yoy":
            if col.endswith("_yoy_growth") or col.endswith("_yoy"):
                target_col = col
            else:
                target_col = f"{col}_yoy_growth"
        else:
            if col.endswith("_qoq_growth") or col.endswith("_qoq"):
                target_col = col
            else:
                target_col = f"{col}_qoq_growth"
        return (
            f"SELECT {target_col}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE {company_clause}\n"
            f"  AND report_period = {report_period}\n"
            f"LIMIT 1;"
        )

    @staticmethod
    def _build_trend(plan: QueryPlan) -> str:
        company_clause = SQLBuilder._build_company_clause(plan)
        columns = ["report_period"]
        if plan.metric_columns and len(plan.metric_columns) > 1:
            for col in plan.metric_columns:
                if col not in columns:
                    columns.append(col)
        else:
            columns.append(plan.metric_column)
        select_cols = ", ".join(columns)
        return (
            f"SELECT {select_cols}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE {company_clause}\n"
            f"  AND report_year BETWEEN {plan.year_start} AND {plan.year_end}\n"
            f"ORDER BY report_year,\n"
            f"  CASE\n"
            f"    WHEN report_period LIKE '%Q1' THEN 1\n"
            f"    WHEN report_period LIKE '%HY' OR report_period LIKE '%H1' THEN 2\n"
            f"    WHEN report_period LIKE '%Q3' THEN 3\n"
            f"    WHEN report_period LIKE '%FY' THEN 4\n"
            f"    ELSE 5\n"
            f"  END;"
        )

    @staticmethod
    def _build_comparison(plan: QueryPlan) -> str:
        if not plan.company_name or not plan.compare_company_name:
            return "无"
        report_period = SQLBuilder._quote(plan.report_period)
        company1 = SQLBuilder._quote(plan.company_name)
        company2 = SQLBuilder._quote(plan.compare_company_name)
        columns = ["stock_abbr"]
        if plan.metric_columns and len(plan.metric_columns) > 1:
            for col in plan.metric_columns:
                if col not in columns:
                    columns.append(col)
        else:
            columns.append(plan.metric_column)
        select_cols = ", ".join(columns)
        return (
            f"SELECT {select_cols}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE stock_abbr IN ({company1}, {company2})\n"
            f"  AND report_period = {report_period}\n"
            f"ORDER BY {plan.metric_column} DESC;"
        )

    @staticmethod
    def _build_ranking(plan: QueryPlan) -> str:
        report_period = SQLBuilder._quote(plan.report_period)
        filter_clause = ""
        if plan.filter_condition:
            filter_clause = f"  AND {plan.filter_condition}\n"

        group_by_clause = ""
        group_select = ""
        if plan.group_by == "industry":
            group_by_clause = f"\nGROUP BY industry\n"
            group_select = f", industry"
        elif plan.group_by == "exchange":
            group_by_clause = f"\nGROUP BY exchange\n"
            group_select = f", exchange"

        select_base = f"stock_abbr{group_select}, {plan.metric_column}"
        agg_func = ""
        if plan.group_by:
            agg_func = f"AVG({plan.metric_column}) AS {plan.metric_column}"
            select_base = f"{plan.group_by}{group_select.replace(plan.group_by + ', ', '')}, {agg_func}"

        return (
            f"SELECT {select_base}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE report_period = {report_period}\n"
            f"{filter_clause}"
            f"  AND {plan.metric_column} IS NOT NULL\n"
            f"{group_by_clause}"
            f"ORDER BY {plan.metric_column} {plan.rank_order}\n"
            f"LIMIT {plan.rank_limit};"
        )

    @staticmethod
    def _build_aggregation(plan: QueryPlan) -> str:
        report_period = SQLBuilder._quote(plan.report_period)
        agg_func = plan.aggregation_type or "avg"
        agg_func_upper = agg_func.upper()
        if agg_func_upper == "AVG":
            sql_func = "AVG"
        elif agg_func_upper == "SUM":
            sql_func = "SUM"
        elif agg_func_upper == "MAX":
            sql_func = "MAX"
        elif agg_func_upper == "MIN":
            sql_func = "MIN"
        else:
            sql_func = "AVG"

        filter_clause = ""
        if plan.filter_condition:
            filter_clause = f"  AND {plan.filter_condition}\n"

        group_by_clause = ""
        group_col = ""
        is_global_agg = not plan.company_name
        if plan.group_by == "industry" and not is_global_agg:
            group_by_clause = "\nGROUP BY industry\n"
            group_col = ", industry"
        elif plan.group_by == "exchange" and not is_global_agg:
            group_by_clause = "\nGROUP BY exchange\n"
            group_col = ", exchange"
        elif plan.group_by == "stock_abbr" and not is_global_agg:
            group_by_clause = "\nGROUP BY stock_abbr\n"
            group_col = ", stock_abbr"

        return (
            f"SELECT {sql_func}({plan.metric_column}) AS {plan.metric_column}{group_col}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE report_period = {report_period}\n"
            f"{filter_clause}"
            f"  AND {plan.metric_column} IS NOT NULL\n"
            f"{group_by_clause};"
        )

    @staticmethod
    def _build_yoy_qoq(plan: QueryPlan) -> str:
        company_clause = SQLBuilder._build_company_clause(plan)
        col = plan.metric_column

        if plan.calc_type == "yoy":
            yoy_col = f"{col}_yoy_growth"
            lag_expr = f"LAG({col}, 4) OVER (PARTITION BY stock_abbr ORDER BY report_year, report_period)"
            return (
                f"SELECT \n"
                f"  report_period,\n"
                f"  {col},\n"
                f"  CASE \n"
                f"    WHEN {lag_expr} = 0 OR {lag_expr} IS NULL THEN NULL\n"
                f"    ELSE ROUND(({col} - {lag_expr}) / ABS({lag_expr}) * 100, 2)\n"
                f"  END AS {yoy_col}\n"
                f"FROM {plan.table_name}\n"
                f"WHERE {company_clause}\n"
                f"  AND report_year BETWEEN {plan.year_start or 2023} AND {plan.year_end or 2025}\n"
                f"ORDER BY report_year, report_period;"
            )
        elif plan.calc_type == "qoq":
            qoq_col = f"{col}_qoq_growth"
            lag_expr = f"LAG({col}, 1) OVER (PARTITION BY stock_abbr ORDER BY report_year, report_period)"
            return (
                f"SELECT \n"
                f"  report_period,\n"
                f"  {col},\n"
                f"  CASE \n"
                f"    WHEN {lag_expr} = 0 OR {lag_expr} IS NULL THEN NULL\n"
                f"    ELSE ROUND(({col} - {lag_expr}) / ABS({lag_expr}) * 100, 2)\n"
                f"  END AS {qoq_col}\n"
                f"FROM {plan.table_name}\n"
                f"WHERE {company_clause}\n"
                f"  AND report_year BETWEEN {plan.year_start or 2023} AND {plan.year_end or 2025}\n"
                f"ORDER BY report_year, report_period;"
            )
        return SQLBuilder._build_single_value(plan)

    @staticmethod
    def _build_multi_metric(plan: QueryPlan) -> str:
        if not plan.metric_columns or len(plan.metric_columns) < 2:
            return SQLBuilder._build_single_value(plan)

        cols_str = ", ".join(plan.metric_columns)
        base_cols = ["report_period"] + plan.metric_columns

        if plan.analysis_type == "trend":
            company_clause = SQLBuilder._build_company_clause(plan)
            select_cols = ", ".join(base_cols)
            return (
                f"SELECT {select_cols}\n"
                f"FROM {plan.table_name}\n"
                f"WHERE {company_clause}\n"
                f"  AND report_year BETWEEN {plan.year_start or 2023} AND {plan.year_end or 2025}\n"
                f"ORDER BY report_year,\n"
                f"  CASE\n"
                f"    WHEN report_period LIKE '%Q1' THEN 1\n"
                f"    WHEN report_period LIKE '%HY' OR report_period LIKE '%H1' THEN 2\n"
                f"    WHEN report_period LIKE '%Q3' THEN 3\n"
                f"    WHEN report_period LIKE '%FY' THEN 4\n"
                f"    ELSE 5\n"
                f"  END;"
            )

        elif plan.analysis_type == "comparison":
            if not plan.company_name or not plan.compare_company_name:
                return "无"
            report_period = SQLBuilder._quote(plan.report_period)
            company1 = SQLBuilder._quote(plan.company_name)
            company2 = SQLBuilder._quote(plan.compare_company_name)
            select_cols = "stock_abbr, " + cols_str
            return (
                f"SELECT {select_cols}\n"
                f"FROM {plan.table_name}\n"
                f"WHERE stock_abbr IN ({company1}, {company2})\n"
                f"  AND report_period = {report_period};"
            )

        elif plan.analysis_type in ("ranking", "aggregation"):
            report_period = SQLBuilder._quote(plan.report_period)
            select_cols = "stock_abbr, " + cols_str
            return (
                f"SELECT {select_cols}\n"
                f"FROM {plan.table_name}\n"
                f"WHERE report_period = {report_period}\n"
                f"  AND {plan.metric_columns[0]} IS NOT NULL\n"
                f"ORDER BY {plan.metric_columns[0]} DESC\n"
                f"LIMIT {plan.rank_limit or 10};"
            )

        company_clause = SQLBuilder._build_company_clause(plan)
        report_period = SQLBuilder._quote(plan.report_period)
        select_cols = ", ".join(base_cols)
        return (
            f"SELECT {select_cols}\n"
            f"FROM {plan.table_name}\n"
            f"WHERE {company_clause}\n"
            f"  AND report_period = {report_period}\n"
            f"LIMIT 1;"
        )

    @staticmethod
    def _build_grouped(plan: QueryPlan) -> str:
        if not plan.group_by:
            return SQLBuilder._build_single_value(plan)

        report_period = SQLBuilder._quote(plan.report_period)
        group_col = plan.group_by

        filter_clause = ""
        if plan.filter_condition:
            filter_clause = f"  AND {plan.filter_condition}\n"

        if group_col == "industry":
            return (
                f"SELECT industry, AVG({plan.metric_column}) AS avg_{plan.metric_column}, "
                f"COUNT(*) AS company_count, SUM({plan.metric_column}) AS sum_{plan.metric_column}\n"
                f"FROM {plan.table_name}\n"
                f"WHERE report_period = {report_period}\n"
                f"{filter_clause}"
                f"  AND {plan.metric_column} IS NOT NULL\n"
                f"GROUP BY industry\n"
                f"ORDER BY avg_{plan.metric_column} DESC;"
            )
        elif group_col == "exchange":
            return (
                f"SELECT exchange, AVG({plan.metric_column}) AS avg_{plan.metric_column}, "
                f"COUNT(*) AS company_count\n"
                f"FROM {plan.table_name}\n"
                f"WHERE report_period = {report_period}\n"
                f"{filter_clause}"
                f"  AND {plan.metric_column} IS NOT NULL\n"
                f"GROUP BY exchange\n"
                f"ORDER BY avg_{plan.metric_column} DESC;"
            )
        else:
            return (
                f"SELECT stock_abbr, {plan.metric_column}\n"
                f"FROM {plan.table_name}\n"
                f"WHERE report_period = {report_period}\n"
                f"{filter_clause}"
                f"  AND {plan.metric_column} IS NOT NULL\n"
                f"ORDER BY {plan.metric_column} DESC\n"
                f"LIMIT {plan.rank_limit or 20};"
            )

    @staticmethod
    def _build_company_clause(plan: QueryPlan) -> str:
        company = SQLBuilder._quote(plan.company_name)
        if plan.stock_code:
            stock_code = SQLBuilder._quote(plan.stock_code)
            return f"(stock_abbr = {company} OR stock_code = {stock_code})"
        return f"stock_abbr = {company}"

    @staticmethod
    def _quote(value: str | None) -> str:
        if value is None:
            return "NULL"
        return "'" + value.replace("'", "''") + "'"
