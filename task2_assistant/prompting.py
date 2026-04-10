from __future__ import annotations

import json

from .metadata import MetadataRepository
from .models import DialogueState, QueryPlan


def build_query_plan_prompt(question: str, state: DialogueState, metadata: MetadataRepository) -> str:
    companies = [profile.stock_abbr for profile in metadata.companies.values()]
    metrics = [metric.canonical_name for metric in metadata.metrics.values()]
    state_json = json.dumps(state.__dict__, ensure_ascii=False)
    return (
        "你是上市公司财报问数助手的意图规划器。\n"
        "请从用户问题中抽取 company_name、metric_name、report_period、analysis_type、need_chart。\n"
        "如果信息缺失，不要编造，返回 missing_slots。\n"
        f"候选公司: {companies}\n"
        f"候选指标: {metrics}\n"
        f"历史对话状态: {state_json}\n"
        f"用户问题: {question}\n"
        "输出 JSON，不要附加解释。"
    )


def build_sql_repair_prompt(question: str, plan: QueryPlan, sql: str, error: str) -> str:
    plan_json = json.dumps(plan.to_dict(), ensure_ascii=False)
    return (
        "你是财报 SQL 修正器。\n"
        "请根据问题、结构化查询计划和报错信息，仅修正 SQL 本身。\n"
        "要求：保持公司、指标、报告期口径不变；只输出 SQL。\n"
        f"问题: {question}\n"
        f"查询计划: {plan_json}\n"
        f"当前 SQL: {sql}\n"
        f"报错信息: {error}\n"
    )
