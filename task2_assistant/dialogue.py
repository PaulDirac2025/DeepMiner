from __future__ import annotations

from dataclasses import fields

from .models import DialogueState, QueryPlan


class DialogueManager:
    def resolve(self, plan: QueryPlan, state: DialogueState) -> QueryPlan:
        plan.follow_up = any(getattr(state, field.name) not in (None, "", False) for field in fields(state))
        for field in fields(state):
            if hasattr(plan, field.name):
                value = getattr(plan, field.name)
                if value in (None, "", False) and getattr(state, field.name) not in (None, "", False):
                    setattr(plan, field.name, getattr(state, field.name))

        if plan.analysis_type == "trend":
            plan.need_chart = True
            if plan.chart_type == "无":
                plan.chart_type = "折线图"

        plan.missing_slots = self._collect_missing_slots(plan)
        plan.clarification_question = self._build_clarification(plan)
        return plan

    def update_state(self, state: DialogueState, plan: QueryPlan) -> DialogueState:
        for field in fields(state):
            if hasattr(plan, field.name):
                value = getattr(plan, field.name)
                if value not in (None, "", False):
                    setattr(state, field.name, value)
        return state

    @staticmethod
    def _collect_missing_slots(plan: QueryPlan) -> list[str]:
        missing = []
        if plan.analysis_type not in ("ranking", "aggregation") and not plan.company_name:
            missing.append("company_name")
        if not plan.metric_name:
            missing.append("metric_name")
        if plan.analysis_type == "single_value" and not plan.report_period:
            missing.append("report_period")
        if plan.analysis_type in ("ranking", "aggregation") and not plan.report_period:
            missing.append("report_period")
        return missing

    def _build_clarification(self, plan: QueryPlan) -> str | None:
        if not plan.missing_slots:
            return None

        ranking_hints = ""
        if plan.analysis_type == "ranking" and "report_period" in plan.missing_slots:
            ranking_hints = "（当前支持报告期格式：2025Q1、2025HY、2025Q3、2025FY）"

        if set(plan.missing_slots) == {"company_name", "report_period"} and plan.metric_name:
            return f"请先说明要查询哪家公司，以及对应的报告期。{ranking_hints}当前指标为【{plan.metric_name}】。示例：查询华润三九2025年度的{plan.metric_name}。"
        if set(plan.missing_slots) == {"metric_name", "report_period"} and plan.company_name:
            hints = DialogueManager._get_metric_hints()
            return f"请补充 {plan.company_name} 的查询指标和报告期。{ranking_hints}可选指标包括：{hints}"
        if plan.missing_slots == ["report_period"] and plan.company_name and plan.metric_name:
            period_hints = "支持格式：2025Q1(第一季度)、2025HY(半年度)、2025Q3(第三季度)、2025FY(年度)，也可说'今年'/'去年'等相对时间。"
            return f"请问你查询 {plan.company_name} 哪个报告期的{plan.metric_name}？{period_hints}"
        if "company_name" in plan.missing_slots and "metric_name" not in plan.missing_slots:
            company_hint = ""
            if plan.metric_name:
                company_hint = f"（用于查询{plan.metric_name}）"
            return f"请先说明要查询哪一家上市公司。{company_hint}你可以直接说公司简称或全称，例如'华润三九'或'云南白药'。"
        if "metric_name" in plan.missing_slots and "company_name" not in plan.missing_slots:
            hints = DialogueManager._get_metric_hints()
            return f"请先说明你要查询{plan.company_name or ''}的哪个财务指标？{hints}\n常用指标：营业总收入、净利润、净资产收益率(ROE)、毛利率、资产负债率等。"
        if plan.analysis_type == "ranking" and "rank_limit" not in plan.missing_slots and len(plan.missing_slots) <= 1:
            return f"排名查询需要指定报告期和指标。{ranking_hints}你想查看前多少名？（默认前10名）"

        parts = []
        if "company_name" in plan.missing_slots:
            parts.append("公司名称")
        if "metric_name" in plan.missing_slots:
            parts.append("财务指标")
        if "report_period" in plan.missing_slots:
            parts.append("报告期")

        hint_text = ""
        if parts:
            hint_text = f"缺少以下信息：{'、'.join(parts)}。"

        examples = DialogueManager._get_example_for_type(plan.analysis_type)
        return f"{hint_text}{examples}"

    @staticmethod
    def _get_metric_hints() -> str:
        return "核心业绩类（营收、净利润、ROE）、资产负债类（总资产、负债率）、现金流类（经营现金流净额）"

    @staticmethod
    def _get_example_for_type(analysis_type: str) -> str:
        examples = {
            "trend": " 示例问法：'华润三九近三年净利润变化趋势' 或 '云南白药的营业收入趋势'",
            "ranking": " 示例问法：'2025年年度净利润最高的前10家公司' 或 '哪些公司ROE最高'",
            "comparison": " 示例问法：'华润三九和云南白药2025年净利润对比'",
            "aggregation": " 示例问法：'2025年所有公司的平均净利润是多少' 或 '行业平均ROE'",
            "single_value": " 示例问法：'华润三九2025年的净利润是多少'",
        }
        return examples.get(analysis_type, " 请提供完整的查询条件，包括公司、指标和时间。")
