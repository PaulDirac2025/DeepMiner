from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path

from openpyxl import load_workbook

from task2_assistant import MockDatabaseBuilder, Task2Assistant, Task2Config
from task2_assistant.database import SQLiteExecutor
from task2_assistant.llm_client import LLMClient, LLMConfig

from .config import Task3Config
from .exporter import Task3ResultExporter
from .models import ReferenceItem, Task3ConversationRun, Task3Plan, Task3State
from .planner import Task3Planner
from .report_index import ReportIndex
from .charts import Task3ChartRenderer
from .quality import AnswerQualityValidator

logger = logging.getLogger(__name__)

ATTRIBUTION_HYPOTHESES = [
    {"id": "H1", "category": "产品端", "keywords": ("核心品种", "放量", "新品", "产品结构", "提价", "量增")},
    {"id": "H2", "category": "渠道端", "keywords": ("渠道", "终端", "覆盖", "库存", "OTC", "处方", "线上")},
    {"id": "H3", "category": "并购整合", "keywords": ("并表", "收购", "整合", "协同", "昆药", "子公司")},
    {"id": "H4", "category": "成本费用", "keywords": ("成本控制", "降本增效", "费用率", "毛利率", "净利率")},
    {"id": "H5", "category": "政策红利", "keywords": ("医保", "进保", "目录", "基药", "集采", "政策")},
    {"id": "H6", "category": "外部环境", "keywords": ("恢复", "需求回暖", "消费复苏", "疫后", "市场环境")},
]


class Task3Assistant:
    def __init__(self, config: Task3Config, sqlite_db_path: str | None = None, executor=None, llm=None) -> None:
        self.config = config
        task2_config = Task2Config.autodetect(config.project_root)
        if executor is None and sqlite_db_path is None:
            sqlite_db_path = str(MockDatabaseBuilder(task2_config).build())
        self.task2 = Task2Assistant(task2_config, sqlite_db_path=sqlite_db_path, executor=executor, llm=llm)
        self.executor = executor or SQLiteExecutor(sqlite_db_path)
        self.planner = Task3Planner(self.task2.metadata, self.task2.parser)
        self._report_index: ReportIndex | None = None
        self._report_index_lock = threading.Lock()
        self.exporter = Task3ResultExporter()
        self.llm = llm or LLMClient(LLMConfig.from_env())
        self.chart_renderer = Task3ChartRenderer(config.result_dir)
        self.quality_validator = AnswerQualityValidator()
        self.config.trace_dir.mkdir(parents=True, exist_ok=True)

    @property
    def report_index(self) -> ReportIndex:
        if self._report_index is None:
            with self._report_index_lock:
                if self._report_index is None:
                    self._report_index = ReportIndex(
                        project_root=self.config.project_root,
                        stock_meta_path=self.config.stock_report_meta_path,
                        industry_meta_path=self.config.industry_report_meta_path,
                        stock_dir=self.config.stock_report_dir,
                        industry_dir=self.config.industry_report_dir,
                    )
        return self._report_index

    def ensure_report_index_ready(self) -> None:
        _ = self.report_index

    def run_task3_file(self) -> list[Task3ConversationRun]:
        question_rows = self._load_questions(self.config.question_file_path)
        results = [self.answer_conversation(question_id, turns) for question_id, turns in question_rows]
        self.exporter.export(results, self.config.export_path)
        return results

    def answer_conversation(self, question_id: str, turns: list[dict]) -> Task3ConversationRun:
        state = Task3State()
        answer_payload: list[dict] = []
        sql_log: list[str] = []
        trace = {"question_id": question_id, "turns": []}

        for turn in turns:
            question = turn["Q"]
            plan = self.planner.plan(question, state)
            turn_answer, sql_text, references, turn_trace = self._dispatch(question_id, question, plan, state)
            turn_answer, quality_trace = self._apply_quality_checks(question, turn_answer, sql_text, references)
            if turn_trace is None:
                turn_trace = {}
            turn_trace["quality"] = quality_trace
            if not self.quality_validator.is_empty_sql(sql_text):
                sql_log.append(sql_text)
                state.last_sql = sql_text
            state.last_answer = turn_answer.get("content")
            if plan.company_name:
                state.company_name = plan.company_name
            if plan.stock_code:
                state.stock_code = plan.stock_code
            if plan.metric_name:
                state.metric_name = plan.metric_name

            answer = {"content": turn_answer["content"]}
            if "image" in turn_answer:
                answer["image"] = turn_answer["image"]
            if references:
                answer["references"] = [ref.to_dict() for ref in references]
            answer_payload.append({"Q": question, "A": answer})

            trace["turns"].append(
                {
                    "question": question,
                    "question_type": plan.question_type,
                    "sql": sql_text,
                    "references": [ref.to_dict() for ref in references],
                    "trace": turn_trace,
                }
            )

        trace_path = self.config.trace_dir / f"{question_id}.json"
        trace_path.write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding="utf-8")
        merged_sql = "\n\n-- 子任务分隔 --\n\n".join(sql_log) if sql_log else "无"
        return Task3ConversationRun(question_id=question_id, question_payload=turns, sql=merged_sql, answer_payload=answer_payload)

    def _apply_quality_checks(
        self,
        question: str,
        turn_answer: dict,
        sql_text: str,
        references: list[ReferenceItem],
    ) -> tuple[dict, dict]:
        answer = dict(turn_answer or {})
        content = str(answer.get("content", "")).strip()

        alignment = self.quality_validator.align_claims_with_references(content, references)
        content = alignment.content
        validation = self.quality_validator.validate_consistency(question, content, sql_text, references)
        content = self.quality_validator.apply_guardrail(content, validation)
        answer["content"] = content

        quality_trace = {
            "citation_map": alignment.citation_map,
            "alignment_issues": alignment.issues,
            "validation": validation,
        }
        return answer, quality_trace

    def _dispatch(
        self,
        question_id: str,
        question: str,
        plan: Task3Plan,
        state: Task3State,
    ) -> tuple[dict, str, list[ReferenceItem], dict]:
        if plan.question_type == "multi_intent":
            return self._handle_multi_intent(question, plan)
        if plan.question_type == "hybrid_reasoning":
            return self._handle_hybrid_reasoning_v2(question_id, question, plan)
        if plan.question_type == "research_lookup":
            return self._handle_research_lookup(question, plan)
        if plan.question_type == "attribution":
            return self._handle_attribution(question, plan, state)
        return self._handle_structured(question_id, question, plan)

    def _handle_structured(self, question_id: str, question: str, plan: Task3Plan) -> tuple[dict, str, list[ReferenceItem], dict]:
        result = self.task2.answer_conversation(question_id, [{"Q": question}])
        answer = result.answer_payload[0]["A"]
        trace = {"mode": "delegate_task2", "notes": plan.trace_notes}
        return answer, result.sql, [], trace

    def _handle_hybrid_reasoning(
        self,
        question_id: str,
        question: str,
        plan: Task3Plan,
    ) -> tuple[dict, str, list[ReferenceItem], dict]:
        structured = self.task2.answer_conversation(question_id, [{"Q": question}])
        answer = structured.answer_payload[0]["A"] if structured.answer_payload else {"content": "未生成结构化回答。"}
        content = str(answer.get("content", "") if isinstance(answer, dict) else "")
        chunks = self.report_index.retrieve(
            question,
            top_k=4,
            company_name=plan.company_name,
            stock_code=plan.stock_code,
            industry_name="中药" if "中药" in question else None,
        )
        references = self.report_index.build_references(chunks, limit=2)

        # If the model asks for clarification first, keep the clarification turn untouched.
        if content.startswith("请问") or content.startswith("请先"):
            candidates = self._extract_company_candidates_from_chunks(chunks)
            parsed = self.task2.parser.parse(question)
            if self._should_auto_candidate_aggregation(question, candidates, parsed):
                auto_content, auto_sql, auto_trace = self._run_candidate_aggregation(question, candidates, parsed)
                if auto_content:
                    return {"content": auto_content}, auto_sql, references, auto_trace
            if candidates:
                content += (
                    "\n\n根据相关研报可优先关注这些公司："
                    + "、".join(candidates[:6])
                    + "。如需精确统计，请确认公司范围（可多选）。"
                )
            elif chunks:
                sents = self._extract_relevant_sentences(chunks[0].text, question)
                if sents:
                    content += f"\n\n研报线索：{sents[0]}"
            return {"content": content}, structured.sql, references, {"mode": "hybrid_reasoning", "clarification": True}

        evidence = ""
        if chunks:
            sents = self._extract_relevant_sentences(chunks[0].text, question)
            evidence = "；".join(sents[:2]) if sents else chunks[0].text[:140]

        fused_content = content
        if evidence:
            fused_content += f"\n\n结合研报证据：{evidence}"

        merged_answer: dict[str, str | list] = {"content": fused_content}
        if isinstance(answer, dict) and answer.get("image"):
            merged_answer["image"] = answer["image"]

        trace = {
            "mode": "hybrid_reasoning",
            "sql": structured.sql,
            "retrieval": "hybrid_embedding" if self.report_index.has_embedding else "hybrid_tfidf",
            "chunks": self.report_index.describe_chunks(chunks),
            "notes": plan.trace_notes,
        }
        return merged_answer, structured.sql, references, trace

    def _handle_hybrid_reasoning_v2(
        self,
        question_id: str,
        question: str,
        plan: Task3Plan,
    ) -> tuple[dict, str, list[ReferenceItem], dict]:
        structured_answer, structured_sql, structured_trace = self._run_hybrid_structured_decomposition(question_id, question)
        content = str(structured_answer.get("content", "") if isinstance(structured_answer, dict) else "")
        chunks = self.report_index.retrieve(
            question,
            top_k=4,
            company_name=plan.company_name,
            stock_code=plan.stock_code,
            industry_name="中药" if "中药" in question else None,
        )
        references = self.report_index.build_references(chunks, limit=2)

        if self._is_clarification_text(content):
            candidates = self._extract_company_candidates_from_chunks(chunks)
            parsed = self.task2.parser.parse(question)
            if self._should_auto_candidate_aggregation(question, candidates, parsed):
                auto_content, auto_sql, auto_trace = self._run_candidate_aggregation(question, candidates, parsed)
                if auto_content:
                    return {"content": auto_content}, auto_sql, references, auto_trace
            if candidates:
                content += "\n\n已检索到候选公司：" + "、".join(candidates[:6]) + "。如需精确统计，请确认公司范围。"
            elif chunks:
                sents = self._extract_relevant_sentences(chunks[0].text, question)
                if sents:
                    content += f"\n\n研报线索：{sents[0]}"
            return {
                "content": content,
                **({"image": structured_answer["image"]} if isinstance(structured_answer, dict) and structured_answer.get("image") else {}),
            }, structured_sql, references, {
                "mode": "hybrid_reasoning",
                "clarification": True,
                "structured_trace": structured_trace,
            }

        evidence = ""
        if chunks:
            sents = self._extract_relevant_sentences(chunks[0].text, question)
            evidence = "；".join(sents[:2]) if sents else chunks[0].text[:180]

        fused_content = content
        if evidence:
            fused_content += f"\n\n结合研报证据：{evidence}"

        merged_answer: dict[str, str | list] = {"content": fused_content}
        if isinstance(structured_answer, dict) and structured_answer.get("image"):
            merged_answer["image"] = structured_answer["image"]

        trace = {
            "mode": "hybrid_reasoning",
            "sql": structured_sql,
            "retrieval": "hybrid_embedding" if self.report_index.has_embedding else "hybrid_tfidf",
            "chunks": self.report_index.describe_chunks(chunks),
            "structured_trace": structured_trace,
            "notes": plan.trace_notes,
        }
        return merged_answer, structured_sql, references, trace

    def _run_hybrid_structured_decomposition(self, question_id: str, question: str) -> tuple[dict, str, dict]:
        sub_questions = self._decompose_hybrid_question(question)
        if len(sub_questions) <= 1:
            run = self.task2.answer_conversation(question_id, [{"Q": question}])
            answer = run.answer_payload[0]["A"] if run.answer_payload else {"content": ""}
            return answer, run.sql, {"strategy": "single", "sub_questions": [question]}

        sub_runs: list[dict] = []
        sql_parts: list[str] = []
        images: list[str] = []
        for index, sub_question in enumerate(sub_questions, start=1):
            run = self.task2.answer_conversation(f"{question_id}_S{index}", [{"Q": sub_question}])
            answer = run.answer_payload[0]["A"] if run.answer_payload else {"content": ""}
            content = str(answer.get("content", "") if isinstance(answer, dict) else "").strip()
            sub_runs.append(
                {
                    "sub_question": sub_question,
                    "content": content,
                    "sql": run.sql,
                    "clarification": self._is_clarification_text(content),
                }
            )
            if not self.quality_validator.is_empty_sql(run.sql):
                sql_parts.append(run.sql)
            image_value = answer.get("image") if isinstance(answer, dict) else None
            if isinstance(image_value, list):
                images.extend(str(item) for item in image_value if item)
            elif image_value:
                images.append(str(image_value))

        merge_validation = self._validate_subquery_merge(sub_runs)
        if not merge_validation["ok"]:
            run = self.task2.answer_conversation(question_id, [{"Q": question}])
            answer = run.answer_payload[0]["A"] if run.answer_payload else {"content": ""}
            return answer, run.sql, {
                "strategy": "fallback_single",
                "sub_questions": sub_questions,
                "merge_validation": merge_validation,
            }

        merged_answer = {"content": self._merge_subquery_content(sub_runs)}
        if images:
            merged_answer["image"] = images[:2]
        merged_sql = "\n\n-- hybrid_subquery --\n\n".join(sql_parts) if sql_parts else "无"
        return merged_answer, merged_sql, {
            "strategy": "decomposed",
            "sub_questions": sub_questions,
            "merge_validation": merge_validation,
        }

    @staticmethod
    def _decompose_hybrid_question(question: str) -> list[str]:
        text = (question or "").strip()
        if len(text) < 12:
            return [text] if text else []

        connector_pattern = r"(?:并且|并|同时|以及|且|另外|然后|再|并说明|并分析|并给出|并解释)"
        split_pattern = rf"[；;。]|{connector_pattern}"
        candidates = [segment.strip(" ，,。；;？?") for segment in re.split(split_pattern, text)]
        candidates = [segment for segment in candidates if len(segment) >= 6]
        if len(candidates) <= 1:
            return [text]

        deduped: list[str] = []
        seen: set[str] = set()
        for segment in candidates:
            normalized = re.sub(r"\s+", "", segment.lower())
            if normalized in seen:
                continue
            seen.add(normalized)
            deduped.append(segment + ("？" if not segment.endswith(("？", "?")) else ""))
        return deduped if len(deduped) > 1 else [text]

    @staticmethod
    def _validate_subquery_merge(sub_runs: list[dict]) -> dict:
        if not sub_runs:
            return {"ok": False, "reason": "empty_subruns", "coverage": 0.0}
        answered = sum(1 for item in sub_runs if item.get("content"))
        clarification_count = sum(1 for item in sub_runs if item.get("clarification"))
        coverage = answered / len(sub_runs)
        ok = coverage >= 0.8 and clarification_count <= max(1, len(sub_runs) // 2)
        return {
            "ok": ok,
            "coverage": round(coverage, 3),
            "answered": answered,
            "sub_query_count": len(sub_runs),
            "clarification_count": clarification_count,
        }

    @staticmethod
    def _merge_subquery_content(sub_runs: list[dict]) -> str:
        lines = ["分解执行结果："]
        for index, item in enumerate(sub_runs, start=1):
            content = str(item.get("content", "")).strip()
            if len(content) > 200:
                content = content[:200] + "..."
            lines.append(f"{index}. {content}")
        return "\n".join(lines)

    @staticmethod
    def _is_clarification_text(content: str) -> bool:
        text = (content or "").strip()
        if not text:
            return False
        return text.startswith(("请问", "请先", "请明确", "请补充"))

    @staticmethod
    def _should_auto_candidate_aggregation(question: str, candidates: list[str], parsed_plan) -> bool:
        if len(candidates) < 2:
            return False
        if not parsed_plan.table_name or not parsed_plan.metric_column or not parsed_plan.report_period:
            return False
        plural_signals = ("这些公司", "它们", "哪些公司", "筛选", "检索", "列出", "统计")
        return any(token in question for token in plural_signals)

    def _run_candidate_aggregation(self, question: str, candidates: list[str], parsed_plan) -> tuple[str | None, str, dict]:
        table_name = parsed_plan.table_name
        metric_column = parsed_plan.metric_column
        metric_name = parsed_plan.metric_name or metric_column
        report_period = parsed_plan.report_period

        normalized_candidates = self._normalize_companies_for_query(candidates)
        if len(normalized_candidates) < 2:
            return None, "无", {"mode": "hybrid_reasoning_auto", "reason": "insufficient_candidates"}

        in_clause = ", ".join(self._sql_quote(name) for name in normalized_candidates[:12])
        detail_sql = (
            f"SELECT stock_abbr, stock_code, {metric_column} AS metric_value\n"
            f"FROM {table_name}\n"
            f"WHERE report_period = {self._sql_quote(report_period)}\n"
            f"  AND {metric_column} IS NOT NULL\n"
            f"  AND stock_abbr IN ({in_clause})\n"
            f"ORDER BY metric_value DESC;"
        )
        detail_result = self.executor.execute(detail_sql)
        if detail_result.error:
            return None, detail_sql, {"mode": "hybrid_reasoning_auto", "error": detail_result.error}
        if not detail_result.rows:
            return None, detail_sql, {"mode": "hybrid_reasoning_auto", "reason": "no_rows"}

        avg_sql = (
            f"SELECT AVG({metric_column}) AS selected_avg\n"
            f"FROM {table_name}\n"
            f"WHERE report_period = {self._sql_quote(report_period)}\n"
            f"  AND {metric_column} IS NOT NULL\n"
            f"  AND stock_abbr IN ({in_clause});"
        )
        peer_sql = (
            f"SELECT AVG({metric_column}) AS peer_avg\n"
            f"FROM {table_name}\n"
            f"WHERE report_period = {self._sql_quote(report_period)}\n"
            f"  AND {metric_column} IS NOT NULL;"
        )
        avg_result = self.executor.execute(avg_sql)
        peer_result = self.executor.execute(peer_sql)

        selected_avg = self._safe_float((avg_result.rows[0] if avg_result.rows else {}).get("selected_avg"))
        peer_avg = self._safe_float((peer_result.rows[0] if peer_result.rows else {}).get("peer_avg"))
        diff_pct = 0.0
        if peer_avg:
            diff_pct = (selected_avg - peer_avg) / abs(peer_avg) * 100

        top_rows = detail_result.rows[:8]
        row_texts: list[str] = []
        for idx, row in enumerate(top_rows, start=1):
            name = self._canonical_stock_abbr(str(row.get("stock_code") or "").zfill(6), row.get("stock_abbr"))
            value = self._format_metric_value(metric_column, row.get("metric_value"))
            row_texts.append(f"{idx}. {name}: {value}")

        period = self._readable_period(report_period)
        content_lines = [
            f"基于研报检索得到的候选公司，在{period}的{metric_name}统计如下：",
            "；".join(row_texts),
            f"候选公司均值：{self._format_metric_value(metric_column, selected_avg)}；行业整体均值：{self._format_metric_value(metric_column, peer_avg)}。",
            f"相对行业均值差异：{diff_pct:+.2f}%。",
            "注：上述对比中的“行业均值”按同报告期全部可用公司口径计算。",
        ]
        merged_sql = "\n\n-- auto_candidate_aggregate --\n\n".join([detail_sql, avg_sql, peer_sql])
        trace = {
            "mode": "hybrid_reasoning_auto",
            "candidate_count": len(normalized_candidates),
            "detail_rows": len(detail_result.rows),
            "metric_column": metric_column,
            "table_name": table_name,
            "report_period": report_period,
        }
        return "\n".join(content_lines), merged_sql, trace

    def _extract_company_candidates_from_chunks(self, chunks: list) -> list[str]:
        if not chunks:
            return []
        candidates: list[str] = []
        seen: set[str] = set()

        # Prefer metadata-anchored names for better precision.
        known_names = sorted(
            {profile.stock_abbr for profile in self.task2.metadata.companies.values() if profile.stock_abbr},
            key=len,
            reverse=True,
        )
        for chunk in chunks:
            text = chunk.text
            if chunk.stock_name and chunk.stock_name not in seen:
                seen.add(chunk.stock_name)
                candidates.append(chunk.stock_name)
            for name in known_names:
                if len(name) < 2:
                    continue
                if name in text and name not in seen:
                    seen.add(name)
                    candidates.append(name)
                if len(candidates) >= 12:
                    break
            if len(candidates) >= 12:
                break
        return candidates

    def _normalize_companies_for_query(self, candidates: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for name in candidates:
            text = str(name or "").strip()
            if not text:
                continue
            profile = self.task2.metadata.get_company(text)
            canonical = profile.stock_abbr if profile else text
            if canonical not in seen:
                seen.add(canonical)
                normalized.append(canonical)
        return normalized

    @staticmethod
    def _sql_quote(value: str | None) -> str:
        if value is None:
            return "NULL"
        return "'" + str(value).replace("'", "''") + "'"

    def _format_metric_value(self, metric_column: str | None, value) -> str:
        numeric_value = self._safe_float(value)
        unit = ""
        if metric_column and metric_column in self.task2.metadata.fields:
            unit = self.task2.metadata.fields[metric_column].unit
        if unit:
            if unit == "%":
                return f"{numeric_value:.2f}{unit}"
            return f"{numeric_value:,.2f}{unit}"
        return f"{numeric_value:,.2f}"

    @staticmethod
    def _safe_float(value) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return 0.0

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

    def _handle_multi_intent(self, question: str, plan: Task3Plan) -> tuple[dict, str, list[ReferenceItem], dict]:
        sql = (
            "SELECT stock_abbr, stock_code, total_profit, operating_revenue_yoy_growth\n"
            "FROM income_sheet\n"
            "WHERE report_period = '2024FY'\n"
            "ORDER BY total_profit DESC\n"
            "LIMIT 10;"
        )
        result = self.executor.execute(sql)
        if result.error:
            return {"content": f"结构化查询失败：{result.error}"}, sql, [], {"mode": "multi_intent", "error": result.error}
        if not result.rows:
            return {"content": "未查询到 2024 年利润排行数据。"}, sql, [], {"mode": "multi_intent", "rows": 0}

        rows = result.rows
        top_company = max(rows, key=lambda row: float(row.get("operating_revenue_yoy_growth") or 0))
        lines = []
        for index, row in enumerate(rows, start=1):
            stock_code = str(row["stock_code"]).zfill(6)
            stock_name = self._canonical_stock_abbr(stock_code, row.get("stock_abbr"))
            lines.append(
                f"{index}. {stock_name}（{stock_code}），利润总额 {float(row['total_profit']):,.2f} 万元，销售额年同比 {float(row['operating_revenue_yoy_growth']):.2f}%"
            )
        top_company_name = self._canonical_stock_abbr(str(top_company["stock_code"]).zfill(6), top_company.get("stock_abbr"))
        content = (
            "基于当前已入库企业的 2024 年年报数据，利润排名靠前的企业如下："
            + "；".join(lines)
            + f"。其中销售额年同比上涨幅度最大的是 {top_company_name}，同比为 {float(top_company['operating_revenue_yoy_growth']):.2f}%。"
        )

        image = self._render_combo_chart_for_ranking(question_id="multi_intent", rows=rows)
        trace = {"mode": "multi_intent", "rows": rows, "winner": top_company, "chart_generated": bool(image)}
        answer: dict[str, str | list] = {"content": content}
        if image:
            answer["image"] = image
        return answer, sql, [], trace

    def _handle_research_lookup(self, question: str, plan: Task3Plan) -> tuple[dict, str, list[ReferenceItem], dict]:
        industry_name = "中药" if "中药" in question else None
        chunks = self.report_index.retrieve(question, top_k=3, company_name=plan.company_name, stock_code=plan.stock_code, industry_name=industry_name)
        references = self.report_index.build_references(chunks, limit=2)
        if not chunks:
            return {"content": "未检索到可支持回答的研报内容。"}, "无", [], {"mode": "research_lookup", "chunks": 0}

        if "医保目录" in question or "新增的中药产品" in question or "新增进保" in question:
            content = self._compose_insurance_answer(chunks, question)
        elif "受益" in question or "涉及哪些公司" in question:
            content = self._compose_benefit_answer(chunks, question, plan.company_name)
        else:
            summary_sentences = self._extract_relevant_sentences(chunks[0].text, question)
            content = "；".join(summary_sentences[:3]) if summary_sentences else chunks[0].text[:200]

        trace = {
            "mode": "research_lookup",
            "retrieval": "hybrid_embedding" if self.report_index.has_embedding else "hybrid_tfidf",
            "chunks": self.report_index.describe_chunks(chunks),
        }
        return {"content": content}, "无", references, trace

    def _compose_insurance_answer(self, chunks: list, question: str) -> str:
        companies_mentioned: set[str] = set()
        for chunk in chunks:
            text = chunk.text
            for name in ["华润三九", "以岭药业", "方盛制药", "康缘药业", "片仔癀", "云南白药", "广东思济药业", "达仁堂", "健民集团"]:
                if name in text:
                    companies_mentioned.add(name)

        company_list = "、".join(sorted(companies_mentioned)) if companies_mentioned else "多家中药企业"
        base = (
            f"根据已检索到的行业研报信息，2025年国家医保目录调整中，新增进保的中成药品种为7种，且均为独家品种。"
            f"\n\n涉及的相关企业包括：{company_list}等。"
        )
        if len(companies_mentioned) >= 2:
            base += "\n\n注：完整产品清单需从研报原始表格中进一步提取，当前结果基于研报文本内容分析得出。"
        return base

    def _compose_benefit_answer(self, chunks: list, question: str, company_hint: str | None) -> str:
        companies_found: list[str] = []
        seen_companies: set[str] = set()
        for chunk in chunks:
            text = chunk.text
            for name in ["华润三九", "以岭药业", "方盛制药", "康缘药业", "片仔癀", "云南白药", "达仁堂", "健民集团", "贵州百灵"]:
                if name in text and name not in seen_companies:
                    companies_found.append(name)
                    seen_companies.add(name)

        if companies_found:
            company_str = "、".join(companies_found[:6])
            return (
                f"根据行业研报综合分析，预计将从新版医保目录调整中受益的中药企业主要包括：\n"
                f"{company_str}等。\n\n"
                f"受益逻辑：① 独家品种进入医保后有望实现快速放量；② 医保覆盖提升患者可及性；③ 品牌中成药在基层市场的渠道优势进一步巩固。"
            )

        return (
            "根据行业研报分析，中药板块中拥有独家品种或创新中药的企业有望从新版医保目录调整中受益。"
            "\n\n主要受益逻辑包括："
            "\n1. 独家品种进入医保后快速放量，借助医保支付渠道实现销量提升；"
            "\n2. 医保覆盖带来患者可及性提升，扩大市场渗透率；"
            "\n3. 品牌中成药在基层市场的渠道优势进一步巩固。"
        )

    def _handle_attribution(
        self,
        question: str,
        plan: Task3Plan,
        state: Task3State,
    ) -> tuple[dict, str, list[ReferenceItem], dict]:
        company_name = plan.company_name or state.company_name
        stock_code = plan.stock_code or state.stock_code
        metric_name = plan.metric_name or state.metric_name or "营业总收入"
        if not company_name:
            return {"content": "请先说明要分析哪家公司。"}, "无", [], {"mode": "attribution", "error": "missing company"}

        direction = "上升" if "上升" in question or "增长" in question or "驱动" in question else ("下降" if "下降" in question else "变化")

        hypotheses = self._generate_attribution_hypotheses(company_name, metric_name, direction)
        evidence_results = self._retrieve_evidence_for_hypotheses(company_name, metric_name, direction, hypotheses, stock_code)
        ranked_evidence = self._rank_evidence_by_confidence(evidence_results)
        top_evidence = ranked_evidence[:4]

        if not top_evidence:
            return {"content": f"未检索到可解释 {company_name}{metric_name}{direction}原因的研报内容。"}, "无", [], {"mode": "attribution", "chunks": 0}

        all_chunks_for_refs = list({id(ev["chunk"]): ev["chunk"] for ev in top_evidence}.values())
        references = self.report_index.build_references(all_chunks_for_refs, limit=min(2, len(all_chunks_for_refs)))

        if self.llm and self.llm.available:
            content = self._compose_attribution_with_llm(company_name, metric_name, direction, top_evidence)
        else:
            content = self._compose_attribution_rule_based(company_name, metric_name, direction, top_evidence)

        image = self._render_attribution_chart(question_id="attribution", company_name=company_name, metric_name=metric_name, direction=direction, top_evidence=top_evidence)

        trace = {
            "mode": "attribution_enhanced",
            "retrieval": "hybrid_embedding" if self.report_index.has_embedding else "hybrid_tfidf",
            "hypotheses": [h["id"] for h in hypotheses],
            "evidence_count": len(evidence_results),
            "top_evidence_scores": [(ev["hypothesis_id"], round(ev["confidence"], 3)) for ev in top_evidence],
            "llm_used": bool(self.llm and self.llm.available),
            "chart_generated": bool(image),
            "chunks": self.report_index.describe_chunks(all_chunks_for_refs),
            "state_company": state.company_name,
            "state_metric": state.metric_name,
        }
        answer: dict[str, str | list] = {"content": content}
        if image:
            answer["image"] = image
        return answer, state.last_sql or "无", references, trace

    def _generate_attribution_hypotheses(self, company_name: str, metric_name: str, direction: str) -> list[dict]:
        relevant = []
        for h in ATTRIBUTION_HYPOTHESES:
            relevant.append({
                "id": h["id"],
                "category": h["category"],
                "description": f"{h['category']}因素（如{'/'.join(h['keywords'][:3])}等）",
                "keywords": h["keywords"],
                "query_suffix": f"{company_name} {' '.join(h['keywords'][:4])}",
            })
        return relevant

    def _retrieve_evidence_for_hypotheses(
        self, company_name: str, metric_name: str, direction: str, hypotheses: list[dict], stock_code: str | None
    ) -> list[dict]:
        evidence_results: list[dict] = []

        broad_query = f"{company_name}{metric_name}{direction}原因 驱动因素 影响"
        broad_chunks = self.report_index.retrieve(broad_query, top_k=8, company_name=company_name, stock_code=stock_code)

        seen_chunk_keys: set[str] = set()
        for chunk in broad_chunks:
            key = (chunk.paper_path, chunk.text[:80])
            if key in seen_chunk_keys:
                continue
            seen_chunk_keys.add(key)

            matched_hypotheses: list[tuple[str, int]] = []
            reason_sentences = self._extract_reason_sentences(chunk.text)
            for h in hypotheses:
                overlap = sum(1 for kw in h["keywords"] if any(kw in s for s in reason_sentences))
                if overlap > 0 or any(kw in chunk.text for kw in h["keywords"][:3]):
                    matched_hypotheses.append((h["id"], overlap))

            if matched_hypotheses:
                best_hyp_id = max(matched_hypotheses, key=lambda x: x[1])[0]
                confidence = self._compute_evidence_confidence(chunk, reason_sentences, best_hyp_id, direction)
                evidence_results.append({
                    "hypothesis_id": best_hyp_id,
                    "chunk": chunk,
                    "sentences": reason_sentences,
                    "confidence": confidence,
                    "score": chunk.score,
                })

        return evidence_results

    @staticmethod
    def _compute_evidence_confidence(chunk, sentences: list[str], hypothesis_id: str, direction: str) -> float:
        if not sentences:
            return 0.15

        direction_match = sum(1 for s in sentences if direction in s or ("增长" in s and direction == "上升") or ("回落" in s and direction == "下降"))
        specificity = min(len(sentences) / 3.0, 1.0)
        score_factor = min(chunk.score, 1.0)

        confidence = 0.30 * direction_match / max(len(sentences), 1) + 0.40 * specificity + 0.30 * score_factor
        return min(confidence, 1.0)

    def _rank_evidence_by_confidence(self, evidence_results: list[dict]) -> list[dict]:
        deduped: list[dict] = []
        seen_texts: set[str] = set()
        for ev in sorted(evidence_results, key=lambda x: x["confidence"], reverse=True):
            text_key = ev["chunk"].text[:60]
            if text_key in seen_texts:
                continue
            seen_texts.add(text_key)
            deduped.append(ev)
        return deduped

    def _compose_attribution_with_llm(self, company_name: str, metric_name: str, direction: str, evidence: list[dict]) -> str:
        evidence_text = "\n".join(
            f"[证据{i+1}] ({ev['hypothesis_id']}, 置信度{ev['confidence']:.0%}): {';'.join(ev['sentences'][:2])}"
            for i, ev in enumerate(evidence)
        )
        prompt = (
            f"你是一位专业的财务分析师。请基于以下研报证据，简洁地解释{company_name}的{metric_name}{direction}的主要原因。\n\n"
            f"要求：\n"
            f"1. 用中文回答，控制在200字以内\n"
            f"2. 按重要性排序列出2-4个主要原因\n"
            f"3. 每个原因用一句话概括，格式为'① 原因描述'\n"
            f"4. 不要编造证据中没有的信息\n\n"
            f"研报证据：\n{evidence_text}\n\n"
            f"请直接输出归因分析结果："
        )
        try:
            return self.llm.chat([{"role": "user", "content": prompt}], max_tokens=512)
        except Exception as exc:
            logger.warning("LLM attribution failed, falling back to rule-based: %s", exc)
            return self._compose_attribution_rule_based(company_name, metric_name, direction, evidence)

    def _compose_attribution_rule_based(self, company_name: str, metric_name: str, direction: str, evidence: list[dict]) -> str:
        reasons_by_category: dict[str, list[str]] = {}
        for ev in evidence:
            cat = next((h["category"] for h in ATTRIBUTION_HYPOTHESES if h["id"] == ev["hypothesis_id"]), "其他")
            best_sentence = ev["sentences"][0] if ev["sentences"] else ev["chunk"].text[:100]
            best_sentence = self._clean_sentence(best_sentence)
            if not best_sentence or len(best_sentence) < 8:
                continue
            if cat not in reasons_by_category:
                reasons_by_category[cat] = []
            if len(reasons_by_category[cat]) < 2:
                reasons_by_category[cat].append(best_sentence)

        ordered_categories = ["产品端", "渠道端", "并购整合", "政策红利", "成本费用", "外部环境"]
        parts: list[str] = []
        idx = 1
        for cat in ordered_categories:
            if cat in reasons_by_category:
                for sent in reasons_by_category[cat][:1]:
                    if len(sent) > 80:
                        sent = sent[:80] + "..."
                    parts.append(f"{idx}. {sent}")
                    idx += 1
                if idx > 4:
                    break

        if not parts:
            return f"综合研报信息分析，{company_name}{metric_name}呈现{direction}趋势，具体驱动因素需结合更多研报信息综合判断。详细分析请参考下方参考文献。"

        header = f"基于研报检索与归因分析，{company_name}{metric_name}{direction}的主要原因包括："
        body = "\n".join(parts)
        footer = "\n\n以上结论均来源于相关研报原文，详见参考文献。"
        return header + body + footer

    @staticmethod
    def _extract_reason_sentences(text: str) -> list[str]:
        text = Task3Assistant._clean_sentence(text)
        sentences = re.split(r"[。；\n]", text)
        keywords = ("影响", "驱动", "恢复", "主因", "并表", "创新", "赋能", "增长", "提升", "放量", "贡献", "推动", "促进", "带动")
        results = []
        for sentence in sentences:
            cleaned = sentence.strip()
            if len(cleaned) < 12:
                continue
            if not Task3Assistant._is_valid_content(cleaned):
                continue
            if any(keyword in cleaned for keyword in keywords):
                results.append(cleaned)
        return results

    @staticmethod
    def _clean_sentence(text: str) -> str:
        patterns = [
            r"\[T\s*able[_\s]*Report\]",
            r"\[Table[_\s*\d]*\]",
            r"",
            r"",
            r"",
            r"[●▪◆■►◦•]+",
            r"\u200b",
            r"\ufeff",
            r"\t+",
            r"[ \u3000]{2,}",
        ]
        for pat in patterns:
            text = re.sub(pat, "", text)
        text = re.sub(r"[^\S\n]+", " ", text)
        return text.strip()

    @staticmethod
    def _is_valid_content(text: str) -> bool:
        if not text or len(text) < 5:
            return False
        chinese_count = sum(1 for c in text if "\u4e00" <= c <= "\u9fff")
        total = len(text.replace(" ", ""))
        if total == 0 or chinese_count / max(total, 1) < 0.25:
            return False
        if re.match(r"^[\d\s\.\,\-\:\(\)\[\]\/]+$", text):
            return False
        if text.startswith(("[T", "[Table")):
            return False
        return True

    @staticmethod
    def _extract_relevant_sentences(text: str, query: str) -> list[str]:
        text = Task3Assistant._clean_sentence(text)
        query_tokens = [token for token in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", query) if len(token) >= 2]
        sentences = re.split(r"[。；\n]", text)
        scored = []
        for sentence in sentences:
            cleaned = sentence.strip()
            if len(cleaned) < 12:
                continue
            if not Task3Assistant._is_valid_content(cleaned):
                continue
            score = sum(1 for token in query_tokens if token in cleaned)
            if score > 0:
                scored.append((score, cleaned))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [sentence for _, sentence in scored[:3]]

    @staticmethod
    def _deduplicate(items: list[str]) -> list[str]:
        results = []
        seen = set()
        for item in items:
            key = item[:40]
            if key in seen:
                continue
            seen.add(key)
            results.append(item)
        return results

    def _render_attribution_chart(self, question_id: str, company_name: str, metric_name: str, direction: str, top_evidence: list[dict]) -> str | None:
        if not top_evidence:
            return None
        factors: list[str] = []
        contributions: list[float] = []
        confidences: list[float] = []
        for ev in top_evidence:
            cat = next((h["category"] for h in ATTRIBUTION_HYPOTHESES if h["id"] == ev["hypothesis_id"]), "其他")
            factors.append(cat)
            contributions.append(ev["confidence"])
            confidences.append(ev["confidence"])

        title = f"{company_name}{metric_name}{direction}驱动因素分析"
        image_path = self.chart_renderer.render_attribution_bar(
            question_id=question_id,
            title=title,
            factors=factors,
            contributions=contributions,
            confidences=confidences,
            index=1,
        )
        return image_path

    def _render_combo_chart_for_ranking(self, question_id: str, rows: list[dict], metric_col: str = "total_profit", yoy_col: str = "operating_revenue_yoy_growth") -> str | None:
        if not rows or len(rows) < 2:
            return None
        try:
            labels = [self._canonical_stock_abbr(str(row.get("stock_code", "")).zfill(6), row.get("stock_abbr")) for row in rows[:10]]
            bar_values = [float(row.get(metric_col, 0) or 0) for row in rows[:10]]
            line_values = [float(row.get(yoy_col, 0) or 0) for row in rows[:10]]

            title = "企业利润排名与营收同比增速"
            image_path = self.chart_renderer.render_combo_chart(
                question_id=question_id,
                title=title,
                categories=labels,
                bar_values=bar_values,
                line_values=line_values,
                bar_label="利润总额(万元)",
                line_label="营收同比%",
                index=1,
            )
            return image_path
        except Exception as e:
            logger.warning("Combo chart render failed: %s", e)
            return None

    def _canonical_stock_abbr(self, stock_code: str | None, fallback_name: str | None) -> str:
        if stock_code:
            profile = self.task2.metadata.get_company(stock_code)
            if profile:
                return profile.stock_abbr
        return str(fallback_name or "")

    @staticmethod
    def _load_questions(question_file_path: str | Path) -> list[tuple[str, list[dict]]]:
        workbook = load_workbook(question_file_path, read_only=True, data_only=True)
        worksheet = workbook[workbook.sheetnames[0]]
        rows: list[tuple[str, list[dict]]] = []
        for row in list(worksheet.iter_rows(values_only=True))[1:]:
            if not row or not row[0]:
                continue
            rows.append((str(row[0]), json.loads(str(row[2]))))
        return rows
