from __future__ import annotations

from .metadata import MetadataRepository
from .models import ExecutionResult, QueryPlan


class ResponseFormatter:
    def __init__(self, metadata: MetadataRepository) -> None:
        self.metadata = metadata

    def format_content(self, plan: QueryPlan, result: ExecutionResult) -> str:
        if plan.clarification_question:
            return plan.clarification_question
        if result.error:
            return f"SQL 执行失败：{result.error}"
        if result.dry_run:
            return "已完成问题解析并生成 SQL，待接入任务一数据库后可返回正式数值结果。"
        if not result.rows:
            return "未查询到符合条件的数据，请检查公司名称、报告期和指标口径。"

        if plan.calc_type in ("yoy", "qoq"):
            return self._format_yoy_qoq_result(plan, result.rows)

        if plan.metric_columns and len(plan.metric_columns) > 1:
            return self._format_multi_metric(plan, result.rows)

        if plan.analysis_type == "aggregation":
            return self._format_aggregation(plan, result.rows)

        if plan.analysis_type == "ranking":
            return self._format_ranking(plan, result.rows)

        if plan.group_by:
            return self._format_grouped(plan, result.rows)

        formatter = {
            "trend": self._format_trend,
            "comparison": self._format_comparison,
            "ranking": self._format_ranking,
            "aggregation": self._format_aggregation,
        }.get(plan.analysis_type)

        if formatter:
            return formatter(plan, result.rows)

        if self._is_yoy_qoq_metric(plan.metric_column):
            return self._format_yoy_qoq(plan, result.rows[0])

        return self._format_single_value_with_analysis(plan, result.rows[0])

    def _format_single_value_with_analysis(self, plan: QueryPlan, row: dict) -> str:
        value = row.get(plan.metric_column)
        numeric_value = self._safe_float(value)
        base = f"{plan.company_name}{self._readable_period(plan.report_period)}的{plan.metric_name}为{self._format_value(value, plan.metric_column)}。"

        analysis_parts = []

        unit = ""
        if plan.metric_column and plan.metric_column in self.metadata.fields:
            unit = self.metadata.fields[plan.metric_column].unit

        if numeric_value > 0:
            if unit == "%":
                if numeric_value > 50:
                    analysis_parts.append(f"该{plan.metric_name}处于较高水平，表明{'盈利' if '率' in (plan.metric_name or '') else '经营'}能力较强。")
                elif numeric_value > 20:
                    analysis_parts.append(f"该{plan.metric_name}处于中等偏上水平。")
                else:
                    analysis_parts.append(f"该{plan.metric_name}处于相对较低水平。")
            else:
                if numeric_value > 100000:
                    analysis_parts.append(f"该{plan.metric_name}规模较大，在同行中具有显著优势。")
                elif numeric_value > 10000:
                    analysis_parts.append(f"该{plan.metric_name}保持在合理区间。")
                else:
                    analysis_parts.append(f"该{plan.metric_name}相对较小，需关注后续变化趋势。")

        if analysis_parts:
            return base + " " + " ".join(analysis_parts)
        return base

    def _format_yoy_qoq(self, plan: QueryPlan, row: dict) -> str:
        value = row.get(plan.metric_column)
        metric_name = plan.metric_name or ""
        if "同比" in metric_name:
            direction = "同比增长" if self._safe_float(value) >= 0 else "同比下降"
            magnitude = abs(self._safe_float(value))
            if magnitude > 30:
                strength = "大幅"
            elif magnitude > 10:
                strength = "明显"
            elif magnitude > 0:
                strength = ""
            else:
                strength = "基本持平"
            base = f"{plan.company_name}{self._readable_period(plan.report_period)}的{plan.metric_name}为{self._format_value(value, plan.metric_column)}，{direction}。"
            if strength and strength != "基本持平":
                return base + f"变动幅度{strength}，需关注持续性和影响因素。"
            elif strength == "基本持平":
                return base + "经营表现相对稳定。"
            return base
        if "环比" in metric_name:
            direction = "环比增长" if self._safe_float(value) >= 0 else "环比下降"
            return f"{plan.company_name}{self._readable_period(plan.report_period)}的{plan.metric_name}为{self._format_value(value, plan.metric_column)}，{direction}。"
        return self._format_single_value_with_analysis(plan, row)

    def _format_yoy_qoq_result(self, plan: QueryPlan, rows: list[dict]) -> str:
        if not rows:
            return f"未查询到{plan.company_name}{plan.metric_name}的{'同比' if plan.calc_type == 'yoy' else '环比'}数据。"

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
        calc_label = "同比增速" if plan.calc_type == "yoy" else "环比增速"

        valid_rows = [r for r in rows if r.get(target_col) is not None]
        if not valid_rows:
            return f"{plan.company_name}{plan.metric_name}的{calc_label}数据暂无完整计算结果（可能缺少前期对比基准）。"

        if len(valid_rows) == 1:
            row = valid_rows[0]
            val = self._safe_float(row.get(target_col))
            direction = "同比增长" if plan.calc_type == "yoy" else "环比增长"
            if val < 0:
                direction = "同比" + "下降" if plan.calc_type == "yoy" else "环比" + "下降"
            period_str = self._readable_period(plan.report_period) or str(row.get("report_period", ""))
            return f"{plan.company_name}{period_str}的{plan.metric_name}{'同比' if plan.calc_type == 'yoy' else '环比'}为{val:.2f}%，{direction}。"

        lines = [f"{plan.company_name}{plan.metric_name}{calc_label}情况："]
        for row in valid_rows:
            period = str(row.get("report_period", ""))
            val = self._safe_float(row.get(target_col))
            original_val = self._format_value(row.get(plan.metric_column), plan.metric_column)
            direction = "增长" if val >= 0 else "下降"
            lines.append(f"- {period}: {plan.metric_name}为{original_val}，{calc_label}为{val:+.2f}%（{direction}）")

        growth_values = [self._safe_float(r.get(target_col)) for r in valid_rows]
        avg_growth = sum(growth_values) / len(growth_values)
        positive_count = sum(1 for v in growth_values if v >= 0)

        summary = f"\n整体来看，{len(valid_rows)}个报告期中{positive_count}期为正增长，平均{calc_label}为{avg_growth:+.2f}%。"
        if avg_growth > 10:
            summary += f"{plan.metric_name}呈现良好的{'同比' if plan.calc_type == 'yoy' else '环比'}增长态势。"
        elif avg_growth < -10:
            summary += f"需关注{plan.metric_name}的下行压力和潜在风险因素。"
        else:
            summary += f"{plan.metric_name}整体保持相对稳定。"

        return "\n".join(lines) + summary

    def _format_multi_metric(self, plan: QueryPlan, rows: list[dict]) -> str:
        if not rows:
            return "未查询到相关多指标数据。"

        if plan.analysis_type == "trend":
            lines = [f"{plan.company_name}多指标趋势："]
            for row in rows:
                period = str(row.get("report_period", ""))
                parts = [f"{period}:"]
                for i, col in enumerate(plan.metric_columns):
                    name = plan.metric_names[i] if i < len(plan.metric_names) else col
                    val = self._format_value(row.get(col), col)
                    parts.append(f"{name}={val}")
                lines.append("  " + "，".join(parts))
            return "\n".join(lines)

        if plan.analysis_type == "comparison":
            lines = [f"{self._readable_period(plan.report_period)}多指标对比："]
            for row in rows:
                company = str(row.get("stock_abbr", ""))
                parts = [f"{company}:"]
                for i, col in enumerate(plan.metric_columns):
                    name = plan.metric_names[i] if i < len(plan.metric_names) else col
                    val = self._format_value(row.get(col), col)
                    parts.append(f"{name}={val}")
                lines.append("  " + "，".join(parts))
            return "\n".join(lines)

        row = rows[0]
        parts = [f"{plan.company_name or ''}{self._readable_period(plan.report_period)}的多指标数据："]
        for i, col in enumerate(plan.metric_columns):
            name = plan.metric_names[i] if i < len(plan.metric_names) else col
            val = self._format_value(row.get(col), col)
            parts.append(f"{name}为{val}")
        return "；".join(parts) + "。"

    def _format_grouped(self, plan: QueryPlan, rows: list[dict]) -> str:
        if not rows:
            return "未查询到分组统计数据。"

        group_col = plan.group_by or "stock_abbr"
        group_label = {"industry": "行业", "exchange": "交易所", "stock_abbr": "公司"}.get(group_col, group_col)

        if plan.analysis_type == "aggregation":
            agg_label = {"avg": "平均", "sum": "合计", "max": "最大", "min": "最小"}.get(plan.aggregation_type or "avg", "平均")
            lines = [f"按{group_label}分组的{plan.metric_name}{agg_label}："]

            display_col = f"avg_{plan.metric_column}" if plan.aggregation_type in ("avg", None) else plan.metric_column
            for row in rows:
                group_val = str(row.get(group_col, ""))
                val = self._format_value(row.get(display_col), plan.metric_column)
                count = row.get("company_count")
                extra = f"（共{count}家公司）" if count else ""
                lines.append(f"- {group_val}: {val}{extra}")

            values = [self._safe_float(row.get(display_col)) for row in rows if row.get(display_col) is not None]
            if values:
                max_val = max(values)
                min_val = min(values)
                spread = self._calc_change_pct(min_val, max_val)
                lines.append(f"\n各{group_label}间差异{spread if spread else '较小'}，最高组与最低组差距明显。" if spread else "")

            return "\n".join(lines)

        lines = [f"按{group_label}分组的{plan.metric_name}明细："]
        for i, row in enumerate(rows[:15], 1):
            group_val = str(row.get(group_col, ""))
            val = self._format_value(row.get(plan.metric_column), plan.metric_column)
            lines.append(f"{i}. {group_val}: {val}")
        if len(rows) > 15:
            lines.append(f"... 共{len(rows)}条记录")
        return "\n".join(lines)

    def _format_trend(self, plan: QueryPlan, rows: list[dict]) -> str:
        valid_pairs = [
            (str(row.get("report_period", "")), self._safe_float(row.get(plan.metric_column)))
            for row in rows
            if row.get(plan.metric_column) is not None
        ]
        if not valid_pairs:
            return f"未查询到{plan.company_name}{plan.metric_name}的有效数据。"
        periods = [p for p, _ in valid_pairs]
        values = [v for _, v in valid_pairs]
        start_value = values[0]
        end_value = values[-1]

        if end_value > start_value:
            trend = "整体呈上升趋势"
            trend_strength = self._classify_trend_strength(start_value, end_value)
        elif end_value < start_value:
            trend = "整体呈下降趋势"
            trend_strength = self._classify_trend_strength(end_value, start_value)
        else:
            trend = "整体较为平稳"
            trend_strength = ""

        max_index = max(range(len(values)), key=lambda idx: values[idx])
        min_index = min(range(len(values)), key=lambda idx: values[idx])
        change_pct = self._calc_change_pct(start_value, end_value)
        change_desc = f"，累计变化幅度为{change_pct}" if change_pct else ""

        volatility = self._calc_volatility(values)
        volatility_desc = ""
        if volatility is not None:
            if volatility > 20:
                volatility_desc = "波动较大，稳定性有待提升。"
            elif volatility > 10:
                volatility_desc = "存在一定波动性。"
            elif volatility > 0:
                volatility_desc = "波动较小，表现相对稳定。"

        conclusion = (
            f"{plan.company_name}{plan.metric_name}在{periods[0]}至{periods[-1]}之间{trend}{trend_strength}{change_desc}。"
            f"最高点出现在{periods[max_index]}，数值为{self._format_value(values[max_index], plan.metric_column)}；"
            f"最低点出现在{periods[min_index]}，数值为{self._format_value(values[min_index], plan.metric_column)}。"
        )
        if volatility_desc:
            conclusion += f"从波动性来看，{volatility_desc}"

        recent_trend = self._detect_recent_trend(values)
        if recent_trend:
            conclusion += f" 近期{recent_trend}"

        return conclusion

    @staticmethod
    def _classify_trend_strength(start: float, end: float) -> str:
        if start == 0:
            return ""
        pct = abs(end - start) / abs(start) * 100
        if pct > 50:
            return "（幅度较大）"
        if pct > 20:
            return "（幅度中等）"
        if pct > 5:
            return "（小幅）"
        return ""

    @staticmethod
    def _calc_volatility(values: list[float]) -> float | None:
        if len(values) < 3:
            return None
        mean = sum(values) / len(values)
        if mean == 0:
            return None
        variance = sum((v - mean) ** 2 for v in values) / len(values)
        import math
        return (math.sqrt(variance) / abs(mean)) * 100

    @staticmethod
    def _detect_recent_trend(values: list[float]) -> str | None:
        if len(values) < 3:
            return None
        recent = values[-3:]
        if all(recent[i] <= recent[i + 1] for i in range(len(recent) - 1)):
            diff_pct = abs(recent[-1] - recent[0]) / abs(recent[0] or 1) * 100
            if diff_pct > 5:
                return "连续上升，势头良好。"
            return "连续小幅上升。"
        if all(recent[i] >= recent[i + 1] for i in range(len(recent) - 1)):
            diff_pct = abs(recent[0] - recent[-1]) / abs(recent[-1] or 1) * 100
            if diff_pct > 5:
                return "连续下降，需关注。"
            return "连续小幅下降。"
        return None

    def _format_comparison(self, plan: QueryPlan, rows: list[dict]) -> str:
        if len(rows) < 2:
            return "对比数据不足，无法完成比较。"
        company1 = str(rows[0].get("stock_abbr", ""))
        value1 = self._safe_float(rows[0].get(plan.metric_column))
        company2 = str(rows[1].get("stock_abbr", ""))
        value2 = self._safe_float(rows[1].get(plan.metric_column))
        diff = abs(value1 - value2)
        higher = company1 if value1 >= value2 else company2
        lower = company2 if value1 >= value2 else company1
        higher_val = max(value1, value2)
        lower_val = min(value1, value2)
        pct = self._calc_change_pct(lower_val, higher_val)

        insight = ""
        if pct:
            pct_val = float(pct.replace("%", "").replace("+", ""))
            if pct_val > 50:
                insight = f"差异显著，{higher}在该指标上具有压倒性优势。"
            elif pct_val > 20:
                insight = f"差异较为明显，{higher}领先优势突出。"
            elif pct_val > 5:
                insight = f"两者有一定差距，但总体接近。"
            else:
                insight = f"两者表现相近，差距不大。"

        return (
            f"{self._readable_period(plan.report_period)}，"
            f"{company1}的{plan.metric_name}为{self._format_value(value1, plan.metric_column)}，"
            f"{company2}的{plan.metric_name}为{self._format_value(value2, plan.metric_column)}。"
            f"{higher}高于{lower}{self._format_value(diff, plan.metric_column)}"
            f"{f'（高{pct}）' if pct else ''}。{insight}"
        )

    def _format_ranking(self, plan: QueryPlan, rows: list[dict]) -> str:
        if not rows:
            return f"未查询到{self._readable_period(plan.report_period)}的排名数据。"
        period = self._readable_period(plan.report_period)
        order_desc = "从高到低" if plan.rank_order == "DESC" else "从低到高"
        lines = [f"{period}{plan.metric_name}排名{order_desc}："]
        for i, row in enumerate(rows, 1):
            company = str(row.get("stock_abbr", ""))
            value = self._format_value(row.get(plan.metric_column), plan.metric_column)
            medal = ""
            if i == 1:
                medal = " 🥇"
            elif i == 2:
                medal = " 🥈"
            elif i == 3:
                medal = " 🥉"
            lines.append(f"{i}. {company}：{value}{medal}")

        if rows:
            top_val = self._safe_float(rows[0].get(plan.metric_column))
            bottom_val = self._safe_float(rows[-1].get(plan.metric_column))
            spread = self._calc_change_pct(bottom_val, top_val)
            if spread:
                lines.append(f"\n头部企业与尾部企业差距达{spread}，分化程度值得关注。")

        return "\n".join(lines)

    def _format_aggregation(self, plan: QueryPlan, rows: list[dict]) -> str:
        if not rows:
            return "未查询到聚合数据。"
        value = rows[0].get(plan.metric_column)
        agg_label = {"avg": "平均", "sum": "合计", "max": "最大", "min": "最小"}.get(plan.aggregation_type or "avg", "平均")
        period = self._readable_period(plan.report_period)
        base = f"{period}所有公司{plan.metric_name}{agg_label}值为{self._format_value(value, plan.metric_column)}。"

        insight = ""
        numeric_val = self._safe_float(value)
        unit = ""
        if plan.metric_column and plan.metric_column in self.metadata.fields:
            unit = self.metadata.fields[plan.metric_column].unit

        if unit == "%":
            if numeric_val > 50:
                insight = f"行业整体{plan.metric_name}处于较高水平，反映出板块盈利质量较好。"
            elif numeric_val > 20:
                insight = f"行业{plan.metric_name}处于中等水平，个体差异可能较大。"
            else:
                insight = f"行业整体{plan.metric_name}偏低，部分企业可能面临经营压力。"
        elif numeric_val > 0:
            insight = f"该数值可作为评估行业内公司表现的参考基准。"

        return base + (" " + insight if insight else "")

    @staticmethod
    def _is_yoy_qoq_metric(metric_column: str | None) -> bool:
        if not metric_column:
            return False
        return "yoy" in metric_column.lower() or "qoq" in metric_column.lower()

    @staticmethod
    def _calc_change_pct(start: float, end: float) -> str:
        if start == 0:
            return ""
        pct = (end - start) / abs(start) * 100
        return f"{pct:+.2f}%"

    @staticmethod
    def _safe_float(value) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

    def _format_value(self, value, metric_column: str | None) -> str:
        numeric_value = self._safe_float(value)
        unit = ""
        if metric_column and metric_column in self.metadata.fields:
            unit = self.metadata.fields[metric_column].unit
        if unit:
            if unit == "%":
                return f"{numeric_value:.2f}{unit}"
            return f"{numeric_value:,.2f}{unit}"
        return f"{numeric_value:,.2f}"

    @staticmethod
    def _readable_period(report_period: str | None) -> str:
        if not report_period:
            return ""
        if report_period.endswith("Q1"):
            return f"{report_period[:4]}年第一季度"
        if report_period.endswith("HY") or report_period.endswith("H1"):
            return f"{report_period[:4]}年半年度"
        if report_period.endswith("Q3"):
            return f"{report_period[:4]}年第三季度"
        if report_period.endswith("FY"):
            return f"{report_period[:4]}年年度"
        return report_period
