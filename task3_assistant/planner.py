from __future__ import annotations

from task2_assistant.metadata import MetadataRepository
from task2_assistant.parser import QuestionParser

from .models import Task3Plan, Task3State


MULTI_INTENT_KEYWORDS = ("top", "排名", "前十", "前五", "最高", "最低")
ATTRIBUTION_KEYWORDS = ("原因", "为什么", "为何", "主因", "驱动", "影响因素", "解释")
RESEARCH_KEYWORDS = (
    "研报",
    "行业研报",
    "医保",
    "目录",
    "政策",
    "强烈推荐",
    "海外市场",
    "配方颗粒",
    "审批提速",
    "管线",
    "受益",
    "证据",
    "来源",
    "依据",
    "出处",
)
STRUCTURED_METRIC_KEYWORDS = (
    "营收",
    "收入",
    "利润",
    "净利润",
    "毛利率",
    "研发费用",
    "现金流",
    "同比",
    "环比",
    "占比",
    "查询",
    "统计",
)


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
                trace_notes=["识别为多意图结构化排序查询"],
            )

        has_attribution = self._is_attribution(question)
        has_research = self._has_research_signal(question)
        has_structured = self._has_structured_signal(question, company_name, metric_name)

        # Attribution + structured indicators should also enter hybrid route.
        if has_attribution and has_structured and self._needs_structured_reasoning(question):
            return Task3Plan(
                question_type="hybrid_reasoning",
                use_structured_data=True,
                use_reports=True,
                company_name=company_name,
                stock_code=stock_code,
                metric_name=metric_name,
                need_chart=parsed.need_chart,
                sub_tasks=["delegate_task2", "retrieve_reports", "fuse_attribution"],
                trace_notes=["识别为数值计算+归因解释的复合问题"],
            )

        if has_research and has_structured:
            return Task3Plan(
                question_type="hybrid_reasoning",
                use_structured_data=True,
                use_reports=True,
                company_name=company_name,
                stock_code=stock_code,
                metric_name=metric_name,
                need_chart=parsed.need_chart,
                sub_tasks=["delegate_task2", "retrieve_reports", "fuse_evidence"],
                trace_notes=["识别为结构化查询+研报证据的复合问题"],
            )

        if has_attribution:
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

        if has_research:
            return Task3Plan(
                question_type="research_lookup",
                use_reports=True,
                company_name=company_name,
                stock_code=stock_code,
                metric_name=metric_name,
                sub_tasks=["retrieve_reports", "compose_reference_answer"],
                trace_notes=["识别为非结构化研报检索问题"],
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
        q = question.lower()
        if "利润最高的top10" in question:
            return True
        return "top10" in q and "利润" in question and ("同比" in question or "上涨幅度最大" in question)

    @staticmethod
    def _is_attribution(question: str) -> bool:
        return any(keyword in question for keyword in ATTRIBUTION_KEYWORDS)

    @staticmethod
    def _has_research_signal(question: str) -> bool:
        return any(keyword in question for keyword in RESEARCH_KEYWORDS)

    @staticmethod
    def _has_structured_signal(question: str, company_name: str | None, metric_name: str | None) -> bool:
        if metric_name:
            return True
        if company_name and any(keyword in question for keyword in STRUCTURED_METRIC_KEYWORDS):
            return True
        return any(keyword in question for keyword in ("查询", "统计", "同比", "环比", "第三季度", "上半年", "2024", "2025"))

    @staticmethod
    def _needs_structured_reasoning(question: str) -> bool:
        signals = ("对比", "同比", "环比", "多少", "统计", "趋势", "排名", "近三年", "2024", "2025", "与")
        return any(token in question for token in signals)
