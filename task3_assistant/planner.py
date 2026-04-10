from __future__ import annotations

from task2_assistant.metadata import MetadataRepository
from task2_assistant.parser import QuestionParser

from .models import Task3Plan, Task3State


class Task3Planner:
    def __init__(self, metadata: MetadataRepository, parser: QuestionParser) -> None:
        self.metadata = metadata
        self.parser = parser

    def plan(self, question: str, state: Task3State) -> Task3Plan:
        parsed = self.parser.parse(question)
        company_name = parsed.company_name or state.company_name
        stock_code = parsed.stock_code or state.stock_code
        metric_name = parsed.metric_name or state.metric_name

        if self._is_multi_intent(question):
            return Task3Plan(
                question_type="multi_intent",
                use_structured_data=True,
                company_name=company_name,
                stock_code=stock_code,
                metric_name=metric_name,
                sub_tasks=["rank_companies", "fetch_yoy_metrics", "select_max_growth"],
                trace_notes=["识别为多意图查询"],
            )

        if self._is_attribution(question):
            return Task3Plan(
                question_type="attribution",
                use_structured_data=bool(company_name and metric_name),
                use_reports=True,
                company_name=company_name,
                stock_code=stock_code,
                metric_name=metric_name,
                sub_tasks=["reuse_context", "retrieve_reports", "compose_reasoning"],
                trace_notes=["识别为归因分析问题"],
            )

        if self._is_research_only(question, company_name):
            return Task3Plan(
                question_type="research_lookup",
                use_reports=True,
                company_name=company_name,
                stock_code=stock_code,
                metric_name=metric_name,
                sub_tasks=["retrieve_reports", "compose_reference_answer"],
                trace_notes=["识别为非结构化知识检索问题"],
            )

        return Task3Plan(
            question_type="structured",
            use_structured_data=True,
            company_name=company_name,
            stock_code=stock_code,
            metric_name=metric_name,
            need_chart=parsed.need_chart,
            sub_tasks=["delegate_task2"],
            trace_notes=["默认按结构化查询处理"],
        )

    @staticmethod
    def _is_multi_intent(question: str) -> bool:
        return "top" in question.lower() or ("哪些" in question and "哪家" in question and "同比" in question)

    @staticmethod
    def _is_attribution(question: str) -> bool:
        triggers = ("原因", "为什么", "为何", "主因", "驱动因素", "驱动", "影响因素")
        return any(trigger in question for trigger in triggers)

    @staticmethod
    def _is_research_only(question: str, company_name: str | None) -> bool:
        if any(keyword in question for keyword in ("医保目录", "新增的中药产品", "中成药", "受益企业", "医保谈判", "新版医保目录")):
            return True
        return company_name is None and any(keyword in question for keyword in ("研报", "行业", "政策", "目录", "医保", "中药"))
