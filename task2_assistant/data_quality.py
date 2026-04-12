"""
Data Quality Manager - 数据质量管理模块
负责检测、清洗和标注异常数据
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class DataQualityReport:
    is_reliable: bool
    confidence: float  # 0.0 - 1.0
    warnings: list[str]
    suggested_value: Any = None
    original_value: Any = None


class DataQualityManager:
    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._cache: dict[str, Any] = {}
        self._load_thresholds()

    def _load_thresholds(self):
        self.thresholds = {
            'total_operating_revenue': {
                'min_reasonable': 1000,      # 最小合理营收（万元）
                'max_reasonable': 50000000,   # 最大合理营收（万元，500亿）
                'typical_range': (10000, 3000000),  # 典型范围：1亿-300亿
            },
            'net_profit': {
                'min_reasonable': -1000000,  # 允许亏损
                'max_reasonable': 10000000,   # 最大合理利润（1000亿）
                'typical_range': (1000, 1000000),
            },
            'net_profit_10k_yuan': {
                'min_reasonable': -1000000,
                'max_reasonable': 10000000,
                'typical_range': (1000, 1000000),
            },
            'total_assets': {
                'min_reasonable': 1000,
                'max_reasonable': 100000000,
                'typical_range': (10000, 5000000),
            },
            'roe': {
                'min_reasonable': -100,
                'max_reasonable': 200,
                'typical_range': (0, 30),
            },
            'asset_liability_ratio': {
                'min_reasonable': 0,
                'max_reasonable': 200,
                'typical_range': (10, 80),
            },
        }

    def check_value(self, table: str, column: str, value: Any,
                    company: str = None, period: str = None) -> DataQualityReport:
        if value is None:
            return DataQualityReport(
                is_reliable=False,
                confidence=0.0,
                warnings=["数据为空"]
            )

        try:
            numeric_value = float(value)
        except (ValueError, TypeError):
            return DataQualityReport(
                is_reliable=True,
                confidence=0.8,
                warnings=["非数值类型"],
                original_value=value
            )

        threshold = self.thresholds.get(column)
        if not threshold:
            return DataQualityReport(
                is_reliable=True,
                confidence=0.9,
                warnings=[],
                original_value=value
            )

        warnings = []
        is_reliable = True
        confidence = 1.0

        if numeric_value < threshold['min_reasonable']:
            warnings.append(f"数值异常偏小 ({numeric_value:.2f} < {threshold['min_reasonable']})")
            is_reliable = False
            confidence = 0.2
        elif numeric_value > threshold['max_reasonable']:
            warnings.append(f"数值异常偏大 ({numeric_value:.2f} > {threshold['max_reasonable']})")
            confidence = 0.6

        typical_min, typical_max = threshold['typical_range']
        if not (typical_min <= numeric_value <= typical_max):
            if is_reliable:
                warnings.append(f"数值偏离典型范围 [{typical_min:,}, {typical_max:,}]")
                confidence = 0.7

        if column in ['total_operating_revenue', 'net_profit', 'net_profit_10k_yuan',
                      'total_operating_expenses', 'operating_profit', 'total_profit']:
            if 0 < numeric_value < 10000 and company:
                suspicious = self._check_if_suspiciously_small(table, column, company, period)
                if suspicious:
                    warnings.append("⚠️ 数值疑似单位错误（可能是元而非万元）")
                    is_reliable = False
                    confidence = 0.1
                    suggested_value = numeric_value * 10000

        return DataQualityReport(
            is_reliable=is_reliable,
            confidence=confidence,
            warnings=warnings,
            suggested_value=suggested_value if not is_reliable and 'suggested_value' in dir() else None,
            original_value=value
        )

    def _check_if_suspiciously_small(self, table: str, column: str,
                                     company: str, period: str = None) -> bool:
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            query = f"""
                SELECT AVG({column}), COUNT(*)
                FROM {table}
                WHERE stock_abbr = ?
                  AND {column} IS NOT NULL
                  AND {column} > 0
            """
            params = [company]

            if period:
                year = period[:4]
                query += " AND report_year = ?"
                params.append(int(year))

            cursor.execute(query, params)
            result = cursor.fetchone()
            conn.close()

            if result and result[1] >= 3:
                avg_value = result[0]
                current_avg = 10000
                return avg_value > current_avg * 10

            return False
        except Exception:
            return False

    def get_company_typical_range(self, company: str, column: str) -> tuple[float, float]:
        cache_key = f"{company}_{column}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            tables_to_check = [
                'core_performance_indicators_sheet',
                'income_sheet',
                'balance_sheet'
            ]

            for table in tables_to_check:
                try:
                    cursor.execute(f"""
                        SELECT MIN({column}), MAX({column}), AVG({column})
                        FROM {table}
                        WHERE stock_abbr = ?
                          AND {column} IS NOT NULL
                          AND {column} > 0
                    """, (company,))
                    result = cursor.fetchone()
                    if result and result[0] is not None:
                        min_val, max_val, avg_val = result
                        if min_val > 10000:
                            range_val = (min_val * 0.5, max_val * 1.5)
                            self._cache[cache_key] = range_val
                            conn.close()
                            return range_val
                except Exception:
                    continue

            conn.close()
            return (0, float('inf'))
        except Exception:
            return (0, float('inf'))

    def get_best_source_table(self, metric: str) -> str:
        metric_table_mapping = {
            'total_operating_revenue': 'core_performance_indicators_sheet',
            'net_profit': 'core_performance_indicators_sheet',
            'net_profit_10k_yuan': 'core_performance_indicators_sheet',
            'eps': 'core_performance_indicators_sheet',
            'roe': 'core_performance_indicators_sheet',
            'gross_profit_margin': 'core_performance_indicators_sheet',
            'net_profit_margin': 'core_performance_indicators_sheet',
            'operating_revenue_yoy_growth': 'core_performance_indicators_sheet',
            'net_profit_yoy_growth': 'core_performance_indicators_sheet',
            'asset_total_assets': 'balance_sheet',
            'liability_total_liabilities': 'balance_sheet',
            'asset_liability_ratio': 'balance_sheet',
            'operating_cf_net_amount': 'cash_flow_sheet',
            'investing_cf_net_amount': 'cash_flow_sheet',
            'financing_cf_net_amount': 'cash_flow_sheet',
            'total_profit': 'income_sheet',
            'operating_profit': 'income_sheet',
            'operating_expense_selling_expenses': 'income_sheet',
        }

        return metric_table_mapping.get(metric, 'core_performance_indicators_sheet')

    def cross_validate(self, company: str, period: str,
                       primary_table: str, primary_column: str,
                       primary_value: float) -> dict[str, Any]:
        validation_result = {
            'is_consistent': True,
            'discrepancies': [],
            'recommended_value': primary_value,
            'confidence': 1.0
        }

        alternative_sources = []

        if primary_column == 'total_operating_revenue':
            alternative_sources = [
                ('income_sheet', 'total_operating_revenue'),
            ]
        elif primary_column in ['net_profit', 'net_profit_10k_yuan']:
            alternative_sources = [
                ('income_sheet', 'net_profit'),
            ]

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            for alt_table, alt_col in alternative_sources:
                try:
                    cursor.execute(f"""
                        SELECT {alt_col}
                        FROM {alt_table}
                        WHERE stock_abbr = ? AND report_period = ?
                    """, (company, period))
                    result = cursor.fetchone()
                    if result and result[0] is not None:
                        alt_value = float(result[0])
                        if abs(alt_value - primary_value) > max(abs(primary_value) * 0.1, 1000):
                            validation_result['is_consistent'] = False
                            validation_result['discrepancies'].append({
                                'table': alt_table,
                                'column': alt_col,
                                'value': alt_value,
                                'difference_pct': ((alt_value - primary_value) / primary_value) * 100
                            })
                except Exception:
                    continue

            conn.close()
        except Exception:
            pass

        if validation_result['discrepancies']:
            values = [primary_value] + [d['value'] for d in validation_result['discrepancies']]
            values = [v for v in values if v > 10000]
            if values:
                validation_result['recommended_value'] = max(values)
                validation_result['confidence'] = 0.6

        return validation_result
