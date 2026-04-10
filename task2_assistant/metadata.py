from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook

from .models import CompanyProfile, MetricDefinition


DEFAULT_METRIC_ALIASES: dict[str, tuple[str, tuple[str, ...]]] = {
    # === 核心业绩指标表 (core_performance_indicators_sheet) ===
    "eps": ("每股收益", ("每股收益", "eps", "EPS")),
    "total_operating_revenue": (
        "营业总收入",
        ("营业总收入", "营业收入", "主营业务收入", "主营收入", "销售额", "销售收入", "营收"),
    ),
    "operating_revenue_yoy_growth": (
        "营业总收入同比",
        ("营业收入同比", "营业总收入同比", "营收同比", "销售额同比", "销售额年同比", "主营业务收入同比", "营业收入年同比", "营收增长率"),
    ),
    "operating_revenue_qoq_growth": (
        "营业总收入环比",
        ("营业收入环比", "营业总收入环比", "营收环比", "销售额环比", "季度环比增长"),
    ),
    "net_profit_10k_yuan": (
        "净利润(万元)",
        ("归母净利润(万元)", "归属母公司净利润(万元)"),
    ),
    "net_profit_yoy_growth": ("净利润同比", ("净利润同比", "净利润年同比", "归母净利润同比", "利润同比", "净利润增长率")),
    "net_profit_qoq_growth": ("净利润环比", ("净利润环比", "净利润季度环比")),
    "net_asset_per_share": ("每股净资产", ("每股净资产", "每股净资", "净资产每股")),
    "roe": ("净资产收益率", ("净资产收益率", "roe", "ROE")),
    "operating_cf_per_share": ("每股经营现金流量", ("每股经营现金流量", "每股经营现金流")),
    "net_profit_excl_non_recurring": ("扣非净利润", ("扣非净利润", "扣除非经常性损益净利润", "扣非利润")),
    "net_profit_excl_non_recurring_yoy": ("扣非净利润同比", ("扣非净利润同比", "扣非净利润增长率")),
    "gross_profit_margin": ("销售毛利率", ("毛利率", "销售毛利率")),
    "net_profit_margin": ("销售净利率", ("净利率", "销售净利率")),
    "roe_weighted_excl_non_recurring": ("加权平均净资产收益率(扣非)", ("扣非净资产收益率", "扣非ROE", "加权平均扣非净资产收益率")),
    # === 资产负债表 (balance_sheet) ===
    "asset_cash_and_cash_equivalents": ("货币资金", ("货币资金", "现金及现金等价物", "现金")),
    "asset_accounts_receivable": ("应收账款", ("应收账款", "应收帐款")),
    "asset_inventory": ("存货", ("存货", "库存")),
    "asset_trading_financial_assets": ("交易性金融资产", ("交易性金融资产", "金融资产")),
    "asset_construction_in_progress": ("在建工程", ("在建工程",)),
    "asset_total_assets": ("总资产", ("总资产", "资产总额", "资产总计")),
    "asset_total_assets_yoy_growth": ("总资产同比", ("总资产同比", "总资产增长率", "资产总额同比")),
    "liability_accounts_payable": ("应付账款", ("应付账款", "应付帐款")),
    "liability_advance_from_customers": ("预收账款", ("预收账款", "预收款")),
    "liability_total_liabilities": ("总负债", ("总负债", "负债总额", "负债合计")),
    "liability_total_liabilities_yoy_growth": ("总负债同比", ("总负债同比", "总负债增长率")),
    "liability_contract_liabilities": ("合同负债", ("合同负债",)),
    "liability_short_term_loans": ("短期借款", ("短期借款",)),
    "asset_liability_ratio": ("资产负债率", ("资产负债率", "负债率")),
    "equity_unappropriated_profit": ("未分配利润", ("未分配利润",)),
    "equity_total_equity": ("股东权益合计", ("股东权益合计", "所有者权益合计", "净资产", "权益合计")),
    # === 现金流量表 (cash_flow_sheet) ===
    "net_cash_flow": ("净现金流", ("净现金流", "现金净流量", "现金及现金等价物净增加额")),
    "net_cash_flow_yoy_growth": ("净现金流同比", ("净现金流同比", "净现金流增长率")),
    "operating_cf_net_amount": ("经营性现金流净额", ("经营性现金流", "经营性现金流净额", "经营活动现金流净额")),
    "operating_cf_ratio_of_net_cf": ("经营性现金流净现金流占比", ("经营性现金流占比", "经营现金流占比")),
    "operating_cf_cash_from_sales": ("销售商品收到的现金", ("销售商品收到的现金", "销售收现")),
    "investing_cf_net_amount": ("投资性现金流净额", ("投资性现金流", "投资性现金流净额", "投资活动现金流净额")),
    "investing_cf_ratio_of_net_cf": ("投资性现金流净现金流占比", ("投资性现金流占比", "投资现金流占比")),
    "investing_cf_cash_for_investments": ("投资支付的现金", ("投资支付的现金",)),
    "investing_cf_cash_from_investment_recovery": ("收回投资收到的现金", ("收回投资收到的现金",)),
    "financing_cf_cash_from_borrowing": ("取得借款收到的现金", ("取得借款收到的现金", "借款收到的现金")),
    "financing_cf_cash_for_debt_repayment": ("偿还债务支付的现金", ("偿还债务支付的现金", "还债支付的现金")),
    "financing_cf_net_amount": ("融资性现金流净额", ("融资性现金流", "融资性现金流净额", "筹资活动现金流净额")),
    "financing_cf_ratio_of_net_cf": ("融资性现金流净现金流占比", ("融资性现金流占比", "筹资现金流占比")),
    # === 利润表 (income_sheet) ===
    "net_profit": ("净利润", ("净利润", "归母净利润", "归属母公司净利润")),
    "net_profit_yoy_growth": ("净利润同比", ("净利润同比", "净利润年同比", "归母净利润同比", "利润同比")),
    "other_income": ("其他收益", ("其他收益",)),
    "total_operating_revenue": (
        "营业总收入",
        ("营业总收入", "营业收入", "主营业务收入", "主营收入", "销售额", "销售收入", "营收"),
    ),
    "operating_revenue_yoy_growth": (
        "营业总收入同比",
        ("营业收入同比", "营业总收入同比", "营收同比", "销售额同比", "销售额年同比", "主营业务收入同比", "营业收入年同比"),
    ),
    "operating_expense_cost_of_sales": ("营业成本", ("营业成本", "营业支出", "主营业务成本")),
    "operating_expense_selling_expenses": ("销售费用", ("销售费用",)),
    "operating_expense_administrative_expenses": ("管理费用", ("管理费用",)),
    "operating_expense_financial_expenses": ("财务费用", ("财务费用",)),
    "operating_expense_rnd_expenses": ("研发费用", ("研发费用", "研发支出", "研究开发费用")),
    "operating_expense_taxes_and_surcharges": ("税金及附加", ("税金及附加",)),
    "total_operating_expenses": ("营业总支出", ("营业总支出", "总支出", "总成本费用")),
    "operating_profit": ("营业利润", ("营业利润",)),
    "total_profit": ("利润总额", ("利润总额", "总利润", "税前利润")),
    "asset_impairment_loss": ("资产减值损失", ("资产减值损失", "减值损失")),
    "credit_impairment_loss": ("信用减值损失", ("信用减值损失",)),
}


@dataclass(frozen=True)
class FieldMeta:
    field_name: str
    chinese_label: str
    table_name: str
    unit: str


class MetadataRepository:
    def __init__(self, stock_info_path: Path, schema_info_path: Path) -> None:
        self.stock_info_path = stock_info_path
        self.schema_info_path = schema_info_path
        self.table_names = (
            "core_performance_indicators_sheet",
            "balance_sheet",
            "cash_flow_sheet",
            "income_sheet",
        )
        self.companies = self._load_companies()
        self.company_aliases = self._build_company_aliases()
        self.fields, self.fields_by_table = self._load_schema_fields()
        self.metrics = self._build_metric_catalog()
        self.dynamic_field_aliases = self._build_dynamic_field_aliases()

    def _load_companies(self) -> dict[str, CompanyProfile]:
        workbook = load_workbook(self.stock_info_path, read_only=True, data_only=True)
        worksheet = workbook[workbook.sheetnames[0]]
        rows = list(worksheet.iter_rows(values_only=True))
        result: dict[str, CompanyProfile] = {}
        for row in rows[1:]:
            if not row or row[1] is None:
                continue
            raw_code = row[1]
            if isinstance(raw_code, (int, float)):
                stock_code = str(int(raw_code)).zfill(6)
            else:
                stock_code = str(raw_code).strip()
                if stock_code.isdigit():
                    stock_code = stock_code.zfill(6)
            profile = CompanyProfile(
                stock_code=stock_code,
                stock_abbr=str(row[2]).strip(),
                company_name=str(row[3]).strip(),
                industry=str(row[5]).strip(),
                exchange=str(row[6]).strip(),
            )
            result[profile.stock_abbr] = profile
        return result

    def _build_company_aliases(self) -> dict[str, CompanyProfile]:
        aliases: dict[str, CompanyProfile] = {}
        for profile in self.companies.values():
            aliases[profile.stock_abbr] = profile
            aliases[profile.company_name] = profile
            aliases[profile.stock_code] = profile
        return aliases

    def supplement_companies_from_db(self, db_path: str | Path) -> int:
        import sqlite3
        conn = sqlite3.connect(str(db_path))
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT stock_abbr, stock_code FROM income_sheet")
            rows = cursor.fetchall()
            added = 0
            for stock_abbr, stock_code in rows:
                if stock_abbr and stock_abbr not in self.companies:
                    profile = CompanyProfile(
                        stock_code=str(stock_code).zfill(6) if stock_code else "",
                        stock_abbr=stock_abbr,
                        company_name=stock_abbr,
                        industry="",
                        exchange="",
                    )
                    self.companies[stock_abbr] = profile
                    self.company_aliases[stock_abbr] = profile
                    if stock_code:
                        self.company_aliases[str(stock_code).zfill(6)] = profile
                    added += 1
            return added
        finally:
            conn.close()

    def _load_schema_fields(self) -> tuple[dict[str, FieldMeta], dict[str, dict[str, FieldMeta]]]:
        workbook = load_workbook(self.schema_info_path, read_only=True, data_only=True)
        table_name_map = {
            "核心业绩指标表": "core_performance_indicators_sheet",
            "资产负债表": "balance_sheet",
            "现金流量表": "cash_flow_sheet",
            "利润表": "income_sheet",
        }
        fields: dict[str, FieldMeta] = {}
        fields_by_table: dict[str, dict[str, FieldMeta]] = {table: {} for table in table_name_map.values()}
        for sheet_name, table_name in table_name_map.items():
            worksheet = workbook[sheet_name]
            for row in list(worksheet.iter_rows(values_only=True))[1:]:
                field_name = row[0]
                label = row[1]
                if not field_name or not label:
                    continue
                meta = FieldMeta(
                    field_name=str(field_name),
                    chinese_label=str(label),
                    table_name=table_name,
                    unit=self._extract_unit(str(label)),
                )
                fields[str(field_name)] = meta
                fields_by_table[table_name][str(field_name)] = meta
        return fields, fields_by_table

    def _build_metric_catalog(self) -> dict[str, MetricDefinition]:
        metrics: dict[str, MetricDefinition] = {}
        for field_name, (canonical_name, aliases) in DEFAULT_METRIC_ALIASES.items():
            if field_name not in self.fields:
                continue
            meta = self.fields[field_name]
            metrics[field_name] = MetricDefinition(
                canonical_name=canonical_name,
                aliases=aliases,
                table_name=meta.table_name,
                column_name=field_name,
                chinese_label=meta.chinese_label,
                unit=meta.unit,
            )
        for field_name, meta in self.fields.items():
            if field_name not in metrics:
                dynamic_aliases = self._generate_field_aliases(field_name, meta)
                metrics[field_name] = MetricDefinition(
                    canonical_name=meta.chinese_label or field_name,
                    aliases=dynamic_aliases,
                    table_name=meta.table_name,
                    column_name=field_name,
                    chinese_label=meta.chinese_label,
                    unit=meta.unit,
                )
        return metrics

    def _generate_field_aliases(self, field_name: str, meta: FieldMeta) -> tuple[str, ...]:
        aliases = [meta.chinese_label, field_name]
        label = meta.chinese_label or ""
        clean_label = re.sub(r"[（(].*?[）)]", "", label).strip()
        if clean_label and clean_label != label:
            aliases.append(clean_label)
        short_forms = [
            label.replace("净额", "").replace("净额", ""),
            label.replace("合计", ""),
            label.replace("总额", ""),
        ]
        for sf in short_forms:
            if sf and sf != label and len(sf) >= 2:
                aliases.append(sf)
        return tuple(a for a in aliases if a)[:8]

    def _build_dynamic_field_aliases(self) -> list[tuple[str, object]]:
        aliases = []
        for metric in self.metrics.values():
            for alias in metric.aliases:
                if alias and len(alias) >= 2:
                    aliases.append((alias, metric))
        aliases.sort(key=lambda item: len(item[0]), reverse=True)
        return aliases

    def match_field_fuzzy(self, text: str) -> MetricDefinition | None:
        text_clean = re.sub(r"[（(].*?[）)]", "", text).strip()
        for alias, metric in self.dynamic_field_aliases:
            if alias == text_clean or alias in text_clean or text_clean in alias:
                return metric
        best_match = None
        best_score = 0
        for field_name, meta in self.fields.items():
            score = self._similarity(text_clean, meta.chinese_label)
            if score > best_score and score > 0.4:
                best_score = score
                best_match = MetricDefinition(
                    canonical_name=meta.chinese_label or field_name,
                    aliases=(meta.chinese_label, field_name),
                    table_name=meta.table_name,
                    column_name=field_name,
                    chinese_label=meta.chinese_label,
                    unit=meta.unit,
                )
        return best_match

    @staticmethod
    def _similarity(s1: str, s2: str) -> float:
        if not s1 or not s2:
            return 0.0
        s1, s2 = s1.lower(), s2.lower()
        if s1 in s2 or s2 in s1:
            return max(len(s1), len(s2)) / min(len(s1), len(s2))
        common = sum(1 for c in s1 if c in s2)
        return common / max(len(s1), len(s2))

    def discover_tables(self, schema_info_path: Path | None = None) -> list[str]:
        path = schema_info_path or self.schema_info_path
        try:
            workbook = load_workbook(path, read_only=True, data_only=True)
            tables = []
            for sheet_name in workbook.sheetnames:
                mapping_key = sheet_name.strip()
                known_map = {
                    "核心业绩指标表": "core_performance_indicators_sheet",
                    "资产负债表": "balance_sheet",
                    "现金流量表": "cash_flow_sheet",
                    "利润表": "income_sheet",
                }
                if mapping_key in known_map:
                    tables.append(known_map[mapping_key])
                else:
                    safe_name = re.sub(r"[^\w]", "_", mapping_key).lower().rstrip("_") + "_sheet"
                    tables.append(safe_name)
            return tables
        except Exception:
            return list(self.table_names)

    def get_all_metrics_for_table(self, table_name: str) -> list[MetricDefinition]:
        return [m for m in self.metrics.values() if m.table_name == table_name]

    def get_company(self, alias: str) -> CompanyProfile | None:
        return self.company_aliases.get(alias)

    def get_metric(self, field_name: str) -> MetricDefinition | None:
        return self.metrics.get(field_name)

    def get_table_columns(self, table_name: str) -> list[str]:
        return list(self.fields_by_table.get(table_name, {}).keys())

    @staticmethod
    def _extract_unit(label: str) -> str:
        match = re.search(r"[（(](.*?)[）)]", label)
        return match.group(1) if match else ""