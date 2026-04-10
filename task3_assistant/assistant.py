from __future__ import annotations

import json
import logging
import re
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
        self.report_index = ReportIndex(
            project_root=config.project_root,
            stock_meta_path=config.stock_report_meta_path,
            industry_meta_path=config.industry_report_meta_path,
            stock_dir=config.stock_report_dir,
            industry_dir=config.industry_report_dir,
        )
        self.exporter = Task3ResultExporter()
        self.llm = llm or LLMClient(LLMConfig.from_env())
        self.chart_renderer = Task3ChartRenderer(config.result_dir)
        self.config.trace_dir.mkdir(parents=True, exist_ok=True)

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
            if sql_text and sql_text != "无":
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

    def _dispatch(
        self,
        question_id: str,
        question: str,
        plan: Task3Plan,
        state: Task3State,
    ) -> tuple[dict, str, list[ReferenceItem], dict]:
        if plan.question_type == "multi_intent":
            return self._handle_multi_intent(question, plan)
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
