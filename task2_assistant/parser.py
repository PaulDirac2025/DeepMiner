from __future__ import annotations

import json
import logging
import re

from .config import Task2Config
from .metadata import MetadataRepository
from .models import DialogueState, QueryPlan
from .prompting import build_query_plan_prompt

logger = logging.getLogger(__name__)


class QuestionParser:
    def __init__(self, metadata: MetadataRepository, config: Task2Config, llm=None) -> None:
        self.metadata = metadata
        self.config = config
        self.llm = llm
        self.company_aliases = sorted(metadata.company_aliases.items(), key=lambda item: len(item[0]), reverse=True)
        self.metric_aliases = self._build_metric_aliases()
        self._all_field_aliases = self._build_all_field_aliases()

    def parse(self, question: str, state: DialogueState | None = None) -> QueryPlan:
        normalized = self._normalize_text(question)
        plan = QueryPlan(raw_question=question, normalized_question=normalized)

        if self.llm and self.llm.available:
            try:
                return self._parse_with_llm(question, plan, state=state)
            except Exception as e:
                logger.warning("LLM parse failed, falling back to rules: %s", e)

        seen_abbrs: set[str] = set()
        for alias, profile in self.company_aliases:
            if alias and alias in normalized and profile.stock_abbr not in seen_abbrs:
                seen_abbrs.add(profile.stock_abbr)
                if not plan.company_name:
                    plan.company_name = profile.stock_abbr
                    plan.stock_code = profile.stock_code
                    plan.trace_notes.append(f"匹配公司={profile.stock_abbr}")
                elif not plan.compare_company_name:
                    plan.compare_company_name = profile.stock_abbr
                    plan.trace_notes.append(f"匹配对比公司={profile.stock_abbr}")
                    break

        metric = self._match_metric(normalized)
        if metric:
            plan.metric_name = metric.canonical_name
            plan.table_name = metric.table_name
            plan.metric_column = metric.column_name
            plan.trace_notes.append(f"匹配指标={metric.canonical_name}")
            plan.filter_condition = self._parse_filter_condition(normalized, plan.metric_column)

        extra_metrics = self._match_multiple_metrics(normalized, exclude=[plan.metric_column] if plan.metric_column else [])
        if extra_metrics:
            plan.metric_names = [plan.metric_name] + [m.canonical_name for m in extra_metrics]
            plan.metric_columns = [plan.metric_column] + [m.column_name for m in extra_metrics]
            plan.trace_notes.append(f"多指标={[m.canonical_name for m in extra_metrics]}")

        report_period, year_start, year_end = self._parse_period(normalized)
        plan.report_period = report_period
        plan.report_year = year_start if report_period and year_start == year_end else None
        plan.year_start = year_start
        plan.year_end = year_end
        if report_period:
            plan.trace_notes.append(f"匹配报告期={report_period}")
        elif year_start and year_end:
            plan.trace_notes.append(f"匹配年份范围={year_start}-{year_end}")

        plan.calc_type = self._detect_calc_type(normalized)
        if plan.calc_type:
            plan.trace_notes.append(f"计算类型={plan.calc_type}")

        plan.group_by = self._detect_group_by(normalized)
        if plan.group_by:
            plan.trace_notes.append(f"分组方式={plan.group_by}")

        plan.analysis_type = self._detect_analysis_type(normalized)
        if plan.analysis_type == "trend":
            plan.need_chart = True
            plan.chart_type = "折线图"
            if not plan.year_start or not plan.year_end:
                plan.year_start, plan.year_end = self.config.available_years
        elif plan.analysis_type == "ranking":
            plan.need_chart = True
            plan.chart_type = "柱状图"
            limit_match = re.search(r"前([一二两三四五六七八九十\d]+)", normalized)
            if limit_match:
                plan.rank_limit = self._parse_chinese_number(limit_match.group(1))
            if any(kw in normalized for kw in ("最低", "最小", "最少")):
                plan.rank_order = "ASC"
        elif plan.analysis_type == "comparison":
            plan.need_chart = True
            plan.chart_type = "柱状图"
        elif plan.analysis_type == "aggregation":
            if "平均" in normalized or "均值" in normalized:
                plan.aggregation_type = "avg"
            elif "合计" in normalized or "总计" in normalized or "汇总" in normalized:
                plan.aggregation_type = "sum"
            elif "最大" in normalized:
                plan.aggregation_type = "max"
                plan.need_chart = True
                plan.chart_type = "柱状图"
            elif "最小" in normalized:
                plan.aggregation_type = "min"
                plan.need_chart = True
                plan.chart_type = "柱状图"
        elif self._should_draw_chart(normalized):
            plan.need_chart = True
            plan.chart_type = self._infer_chart_type(normalized)

        if plan.need_chart and ("表格" in normalized or "列表" in normalized):
            plan.chart_type = "表格"

        return plan

    def _parse_with_llm(self, question: str, plan: QueryPlan, state: DialogueState | None = None) -> QueryPlan:
        if state is None:
            state = DialogueState()

        normalized = self._normalize_text(question)

        seen_abbrs: set[str] = set()
        for alias, profile in self.company_aliases:
            if alias and alias in normalized and profile.stock_abbr not in seen_abbrs:
                seen_abbrs.add(profile.stock_abbr)
                if not plan.company_name:
                    plan.company_name = profile.stock_abbr
                    plan.stock_code = profile.stock_code
                    plan.trace_notes.append(f"匹配公司={profile.stock_abbr}")
                elif not plan.compare_company_name:
                    plan.compare_company_name = profile.stock_abbr
                    plan.trace_notes.append(f"匹配对比公司={profile.stock_abbr}")
                    break

        metric = self._match_metric(normalized)
        if metric:
            plan.metric_name = metric.canonical_name
            plan.table_name = metric.table_name
            plan.metric_column = metric.column_name
            plan.trace_notes.append(f"匹配指标={metric.canonical_name}")
            plan.filter_condition = self._parse_filter_condition(normalized, plan.metric_column)

        extra_metrics = self._match_multiple_metrics(normalized, exclude=[plan.metric_column] if plan.metric_column else [])
        if extra_metrics:
            plan.metric_names = [plan.metric_name] + [m.canonical_name for m in extra_metrics]
            plan.metric_columns = [plan.metric_column] + [m.column_name for m in extra_metrics]
            plan.trace_notes.append(f"多指标={[m.canonical_name for m in extra_metrics]}")

        report_period, year_start, year_end = self._parse_period(normalized)
        plan.report_period = report_period
        plan.report_year = year_start if report_period and year_start == year_end else None
        plan.year_start = year_start
        plan.year_end = year_end
        if report_period:
            plan.trace_notes.append(f"匹配报告期={report_period}")
        elif year_start and year_end:
            plan.trace_notes.append(f"匹配年份范围={year_start}-{year_end}")

        plan.calc_type = self._detect_calc_type(normalized)
        if plan.calc_type:
            plan.trace_notes.append(f"计算类型={plan.calc_type}")

        plan.group_by = self._detect_group_by(normalized)
        if plan.group_by:
            plan.trace_notes.append(f"分组方式={plan.group_by}")

        plan.analysis_type = self._detect_analysis_type(normalized)
        if plan.analysis_type == "trend":
            plan.need_chart = True
            plan.chart_type = "折线图"
            if not plan.year_start or not plan.year_end:
                plan.year_start, plan.year_end = self.config.available_years
        elif plan.analysis_type == "ranking":
            plan.need_chart = True
            plan.chart_type = "柱状图"
            limit_match = re.search(r"前([一二两三四五六七八九十\d]+)", normalized)
            if limit_match:
                plan.rank_limit = self._parse_chinese_number(limit_match.group(1))
            if any(kw in normalized for kw in ("最低", "最小", "最少")):
                plan.rank_order = "ASC"
        elif plan.analysis_type == "comparison":
            plan.need_chart = True
            plan.chart_type = "柱状图"
            if not plan.compare_company_name and plan.company_name:
                plan.compare_company_name = self._extract_compare_from_text(normalized, plan.company_name)
                if plan.compare_company_name:
                    plan.trace_notes.append(f"文本提取对比公司={plan.compare_company_name}")
        elif plan.analysis_type == "aggregation":
            if "平均" in normalized or "均值" in normalized:
                plan.aggregation_type = "avg"
            elif "合计" in normalized or "总计" in normalized or "汇总" in normalized:
                plan.aggregation_type = "sum"
            elif "最大" in normalized:
                plan.aggregation_type = "max"
                plan.need_chart = True
                plan.chart_type = "柱状图"
            elif "最小" in normalized:
                plan.aggregation_type = "min"
                plan.need_chart = True
                plan.chart_type = "柱状图"
        elif self._should_draw_chart(normalized):
            plan.need_chart = True
            plan.chart_type = self._infer_chart_type(normalized)

        try:
            prompt = build_query_plan_prompt(question, state, self.metadata)
            result = self.llm.chat_json([{"role": "user", "content": prompt}])

            if not plan.company_name:
                company_raw = result.get("company_name") or result.get("company")
                if company_raw and company_raw not in ("missing_slots", "无", "null", "None", ""):
                    matched = self._match_company_fuzzy(company_raw)
                    if matched:
                        plan.company_name = matched.stock_abbr
                        plan.stock_code = matched.stock_code
                    else:
                        plan.company_name = company_raw
                    plan.trace_notes.append(f"LLM补公司={company_raw}")

            if plan.analysis_type == "comparison" and not plan.compare_company_name:
                compare_raw = result.get("compare_company_name")
                if compare_raw and compare_raw not in ("missing_slots", "无", "null", "None", ""):
                    matched = self._match_company_fuzzy(compare_raw)
                    if matched:
                        plan.compare_company_name = matched.stock_abbr
                    else:
                        plan.compare_company_name = compare_raw
                    plan.trace_notes.append(f"LLM补对比公司={compare_raw}")

            if not plan.metric_name:
                metric_raw = result.get("metric_name") or result.get("metric")
                if metric_raw:
                    matched = self._match_metric(metric_raw)
                    if matched:
                        plan.metric_name = matched.canonical_name
                        plan.table_name = matched.table_name
                        plan.metric_column = matched.column_name
                    else:
                        plan.metric_name = metric_raw
                    plan.trace_notes.append(f"LLM补指标={metric_raw}")

            if not plan.report_period:
                period_raw = result.get("report_period")
                if period_raw:
                    norm_period = self._normalize_llm_period(period_raw)
                    if norm_period:
                        plan.report_period = norm_period
                        plan.trace_notes.append(f"LLM补报告期={period_raw}→{norm_period}")

            if not plan.year_start or not plan.year_end:
                year_raw = result.get("report_year")
                if year_raw:
                    yr = int(year_raw)
                    if not plan.year_start:
                        plan.year_start = yr
                    if not plan.year_end:
                        plan.year_end = yr
                ys_raw = result.get("year_start")
                ye_raw = result.get("year_end")
                if ys_raw and not plan.year_start:
                    plan.year_start = int(ys_raw)
                if ye_raw and not plan.year_end:
                    plan.year_end = int(ye_raw)

            if plan.analysis_type == "single_value":
                analysis = result.get("analysis_type", "single_value")
                if analysis in ("trend", "comparison", "ranking", "aggregation"):
                    plan.analysis_type = analysis
                    plan.trace_notes.append(f"LLM补分析类型={analysis}")
                    if analysis == "trend":
                        plan.need_chart = True
                        plan.chart_type = "折线图"
                    elif analysis == "ranking":
                        plan.need_chart = True
                        plan.chart_type = "柱状图"
                    elif analysis == "comparison":
                        plan.need_chart = True
                        plan.chart_type = "柱状图"

            if plan.analysis_type == "ranking":
                if not plan.rank_limit:
                    rank_limit = result.get("rank_limit")
                    if rank_limit:
                        plan.rank_limit = int(rank_limit)
                rank_order = result.get("rank_order")
                if rank_order and rank_order.upper() in ("ASC", "DESC") and plan.rank_order == "DESC":
                    plan.rank_order = rank_order.upper()

            if plan.analysis_type == "aggregation" and not plan.aggregation_type:
                agg_type = result.get("aggregation_type")
                if agg_type in ("sum", "avg", "max", "min"):
                    plan.aggregation_type = agg_type

            if not plan.calc_type:
                calc_raw = result.get("calc_type")
                if calc_raw and calc_raw in ("yoy", "qoq", "growth"):
                    plan.calc_type = calc_raw
                    plan.trace_notes.append(f"LLM补计算类型={calc_raw}")

            if not plan.group_by:
                group_raw = result.get("group_by")
                if group_raw and group_raw in ("industry", "exchange", "stock_abbr"):
                    plan.group_by = group_raw
                    plan.trace_notes.append(f"LLM补分组={group_raw}")

        except Exception as e:
            logger.warning("LLM supplement failed, using rules only: %s", e)

        if plan.need_chart and (not plan.year_start or not plan.year_end):
            plan.year_start, plan.year_end = self.config.available_years
        if plan.need_chart and ("表格" in normalized or "列表" in normalized):
            plan.chart_type = "表格"

        return plan

    def _build_all_field_aliases(self) -> list[tuple[str, object]]:
        aliases = []
        for field_name, meta in self.metadata.fields.items():
            aliases.append((meta.chinese_label, field_name))
            aliases.append((field_name, field_name))
        aliases.sort(key=lambda item: len(item[0]), reverse=True)
        return aliases

    def _match_company_fuzzy(self, text: str):
        exact = self._match_company(text)
        if exact:
            return exact

        text_lower = text.lower().strip()
        candidates = []
        for alias, profile in self.company_aliases:
            alias_lower = alias.lower().strip()
            if text_lower in alias_lower or alias_lower in text_lower:
                candidates.append((len(alias), profile))
            elif profile.company_name and text_lower in profile.company_name.lower():
                candidates.append((len(profile.company_name), profile))

        if candidates:
            candidates.sort(key=lambda x: x[0])
            return candidates[0][1]

        for abbr, profile in self.metadata.companies.items():
            if any(c in abbr for c in text if len(c) > 1) or any(c in profile.company_name for c in text if len(c) > 1):
                return profile

        return None

    def _match_multiple_metrics(self, text: str, exclude: list[str] | None = None) -> list:
        exclude_set = set(exclude or [])
        found = []
        seen = set(exclude_set)

        conjunction_patterns = [
            r"(.{2,8})[和与及](.{2,8})",
            r"(.{2,8})[,，、](.{2,8})",
        ]

        for pattern in conjunction_patterns:
            matches = re.findall(pattern, text)
            for parts in matches:
                for part in parts:
                    part = part.strip()
                    if not part or part in seen:
                        continue
                    metric = self._match_metric(part)
                    if metric and metric.column_name not in seen:
                        found.append(metric)
                        seen.add(metric.column_name)

        for alias, metric in self.metric_aliases:
            if alias and alias in text and metric.column_name not in seen:
                found.append(metric)
                seen.add(metric.column_name)
                if len(found) >= 4:
                    break

        return found[:4]

    @staticmethod
    def _detect_calc_type(text: str) -> str | None:
        yoy_keywords = ("同比", "年同比", "同比增长", "同比变化", "yoy", "YOY")
        qoq_keywords = ("环比", "季度环比", "季环比", "环比增长", "环比变化", "qoq", "QOQ")
        growth_keywords = ("增速", "增长率", "增长率变化")

        if any(kw in text for kw in yoy_keywords):
            return "yoy"
        if any(kw in text for kw in qoq_keywords):
            return "qoq"
        if any(kw in text for kw in growth_keywords):
            return "growth"
        return None

    def _detect_group_by(self, text: str) -> str | None:
        industry_keywords = ("按行业", "各行业", "分行业", "行业分组", "行业内", "不同行业")
        exchange_keywords = ("按交易所", "各交易所", "上交所", "深交所", "交易所分组")
        company_keywords = ("各公司", "所有公司", "全部公司", "每家公司", "分企业")

        if any(kw in text for kw in industry_keywords):
            return "industry"
        if any(kw in text for kw in exchange_keywords):
            return "exchange"
        if any(kw in text for kw in company_keywords):
            return "stock_abbr"
        return None

    def _build_metric_aliases(self) -> list[tuple[str, object]]:
        aliases = []
        for metric in self.metadata.metrics.values():
            for alias in metric.aliases:
                aliases.append((alias, metric))
        aliases.sort(key=lambda item: len(item[0]), reverse=True)
        return aliases

    @staticmethod
    def _normalize_text(question: str) -> str:
        return (
            question.replace(" ", "")
            .replace("？", "?")
            .replace("，", ",")
            .replace("。", ".")
            .replace("（", "(")
            .replace("）", ")")
        )

    def _match_company(self, text: str):
        for alias, profile in self.company_aliases:
            if alias and alias in text:
                return profile
        return None

    def _match_metric(self, text: str):
        for alias, metric in self.metric_aliases:
            if alias and alias in text:
                return metric
        return None

    def _parse_period(self, text: str) -> tuple[str | None, int | None, int | None]:
        quarter_patterns = [
            (r"(\d{4})年?(第一季度|一季度|一季报)", "Q1"),
            (r"(\d{4})年?(半年度|半年报|中报|上半年)", "HY"),
            (r"(\d{4})年?(第三季度|三季度|三季报|前三季度)", "Q3"),
            (r"(\d{4})年?(年度|年报)", "FY"),
        ]
        for pattern, suffix in quarter_patterns:
            match = re.search(pattern, text)
            if match:
                year = int(match.group(1))
                return f"{year}{suffix}", year, year

        relative_year = self._parse_relative_year(text)
        if relative_year is not None:
            return f"{relative_year}FY", relative_year, relative_year

        near_match = re.search(r"近([一二两三四五六七八九十\d]+)年", text)
        if near_match:
            count = self._parse_chinese_number(near_match.group(1))
            end_year = self.config.available_years[1]
            return None, max(self.config.available_years[0], end_year - count + 1), end_year

        if any(keyword in text for keyword in ("近几年", "历年", "变化趋势", "趋势")):
            return None, self.config.available_years[0], self.config.available_years[1]

        year_match = re.search(r"(\d{4})年", text)
        if year_match and all(keyword not in text for keyword in ("趋势", "变化")):
            year = int(year_match.group(1))
            return f"{year}FY", year, year

        return None, None, None

    @staticmethod
    def _detect_analysis_type(text: str) -> str:
        trend_keywords = ("趋势", "变化", "近几年", "近三年", "历年", "可视化", "绘图", "画图", "折线图")
        if any(keyword in text for keyword in trend_keywords):
            return "trend"
        ranking_keywords = ("排名", "排行", "前十", "前五", "top", "TOP", "最高", "最低", "哪家", "哪些公司", "哪些企业")
        if any(keyword in text for keyword in ranking_keywords):
            return "ranking"
        comparison_keywords = ("对比", "比较", "相比", "差异", "谁高", "谁低", "哪个高", "哪个低", "哪个大", "哪个小", "和.*比", "与.*比")
        if any(keyword in text for keyword in comparison_keywords):
            return "comparison"
        aggregation_keywords = ("平均", "均值", "合计", "总计", "汇总", "整体", "行业", "所有公司", "全部公司", "各公司", "最大", "最小")
        if any(keyword in text for keyword in aggregation_keywords):
            return "aggregation"
        return "single_value"

    @staticmethod
    def _normalize_llm_period(raw: str) -> str | None:
        s = raw.strip()
        if re.match(r"\d{4}(Q1|HY|H1|Q3|FY)", s):
            return s
        patterns = [
            (r"(\d{4})年?(?:第)?一季[度报]?", r"\1Q1"),
            (r"(\d{4})年?(?:半年度|半年报|中报|上半年)", r"\1HY"),
            (r"(\d{4})年?(?:第)?三季[度报]?", r"\1Q3"),
            (r"(\d{4})年?(?:年度|年报|全年)", r"\1FY"),
        ]
        for pattern, replacement in patterns:
            m = re.search(pattern, s)
            if m:
                return re.sub(pattern, replacement, s)
        return None

    @staticmethod
    def _extract_compare_from_text(normalized: str, known_company: str) -> str | None:
        patterns = [
            rf"{re.escape(known_company)}和(.{{2,8}}?)(?:\d|对比|比较|相比|差异|谁|哪个)",
            rf"(.{{2,8}}?)和{re.escape(known_company)}(?:\d|对比|比较|相比|差异|谁|哪个)",
            rf"{re.escape(known_company)}与(.{{2,8}}?)(?:\d|对比|比较|相比|差异|谁|哪个)",
            rf"(.{{2,8}}?)与{re.escape(known_company)}(?:\d|对比|比较|相比|差异|谁|哪个)",
        ]
        for pattern in patterns:
            match = re.search(pattern, normalized)
            if match:
                candidate = match.group(1).strip()
                if candidate and not re.match(r"^[\d年季度月报]+$", candidate):
                    return candidate
        return None

    @staticmethod
    def _should_draw_chart(text: str) -> bool:
        return any(keyword in text for keyword in ("绘图", "画图", "图表", "可视化", "表格", "列表"))

    @staticmethod
    def _infer_chart_type(text: str) -> str:
        if "表格" in text or "列表" in text:
            return "表格"
        if "折线" in text or "趋势" in text:
            return "折线图"
        if "饼" in text or "占比" in text:
            return "饼图"
        return "柱状图"

    def _parse_relative_year(self, text: str) -> int | None:
        current_year = self.config.available_years[1]
        if "今年" in text:
            return current_year
        if "去年" in text:
            return current_year - 1
        if "前年" in text:
            return current_year - 2
        return None

    @staticmethod
    def _parse_chinese_number(text: str) -> int:
        if text.isdigit():
            return int(text)
        mapping = {
            "一": 1,
            "二": 2,
            "两": 2,
            "三": 3,
            "四": 4,
            "五": 5,
            "六": 6,
            "七": 7,
            "八": 8,
            "九": 9,
            "十": 10,
        }
        if text == "十":
            return 10
        if text.startswith("十"):
            return 10 + mapping.get(text[1:], 0)
        if text.endswith("十"):
            return mapping.get(text[0], 1) * 10
        if "十" in text:
            left, right = text.split("十", 1)
            return mapping.get(left, 1) * 10 + mapping.get(right, 0)
        return mapping.get(text, 3)

    @staticmethod
    def _parse_filter_condition(text: str, metric_column: str | None) -> str | None:
        if not metric_column:
            return None

        patterns = [
            (r"(?:超过|大于|高于|不少于|不低于|>=|大于等于)\s*([0-9]+(?:\.[0-9]+)?)(亿|万|千|百)?", ">="),
            (r"(?:小于|低于|不超过|<=|小于等于)\s*([0-9]+(?:\.[0-9]+)?)(亿|万|千|百)?", "<="),
        ]
        for pattern, op in patterns:
            match = re.search(pattern, text)
            if match:
                value = QuestionParser._scale_amount(float(match.group(1)), match.group(2))
                return f"{metric_column} {op} {value}"

        range_match = re.search(
            r"(?:介于|在)\s*([0-9]+(?:\.[0-9]+)?)(亿|万|千|百)?\s*(?:到|至|~|－|-|—|和)\s*([0-9]+(?:\.[0-9]+)?)(亿|万|千|百)?",
            text,
        )
        if range_match:
            start = QuestionParser._scale_amount(float(range_match.group(1)), range_match.group(2))
            end = QuestionParser._scale_amount(float(range_match.group(3)), range_match.group(4))
            if start > end:
                start, end = end, start
            return f"{metric_column} BETWEEN {start} AND {end}"

        return None

    @staticmethod
    def _scale_amount(value: float, unit: str | None) -> float:
        if not unit:
            return value
        unit = unit.strip()
        if unit == "亿":
            return value * 10000
        if unit == "万":
            return value
        if unit == "千":
            return value / 10
        if unit == "百":
            return value / 100
        return value
