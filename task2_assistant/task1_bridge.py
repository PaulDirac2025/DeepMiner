from __future__ import annotations

import json
import re
import shutil
import sqlite3
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

from .config import Task2Config
from .metadata import MetadataRepository


TABLE_PAYLOAD_MAP = {
    "core_performance_indicators_sheet": "core_performance",
    "balance_sheet": "balance_sheet",
    "cash_flow_sheet": "cash_flow",
    "income_sheet": "income_sheet",
}

YOY_FIELD_MAP = {
    "core_performance_indicators_sheet": {
        "operating_revenue_yoy_growth": "total_operating_revenue",
        "net_profit_yoy_growth": "net_profit_10k_yuan",
    },
    "balance_sheet": {
        "asset_total_assets_yoy_growth": "asset_total_assets",
        "liability_total_liabilities_yoy_growth": "liability_total_liabilities",
    },
    "cash_flow_sheet": {
        "net_cash_flow_yoy_growth": "net_cash_flow",
    },
    "income_sheet": {
        "operating_revenue_yoy_growth": "total_operating_revenue",
        "net_profit_yoy_growth": "net_profit",
    },
}


class Task1ArtifactBridge:
    def __init__(self, config: Task2Config) -> None:
        self.config = config
        self.task1_root = config.task1_root
        self.extracted_data_path = config.task1_extracted_data_path
        self.field_meta_path = config.task1_field_meta_path
        self.db_config_path = config.task1_db_config_path
        self.sqlite_path = config.task1_sqlite_path
        self.sql_dump_path = config.task1_sql_dump_path
        self.stock_alias_path = config.task1_root / "data" / "stock_alias.json"
        self._field_meta: dict | None = None
        self._payload: dict | None = None
        self._stock_alias_map: dict[str, str] | None = None

    def is_available(self) -> bool:
        return self.sqlite_path.exists() or (
            self.extracted_data_path.exists() and self.field_meta_path.exists()
        )

    def validate(self) -> dict[str, object]:
        if not self.is_available():
            return {
                "available": False,
                "missing_paths": [
                    str(path)
                    for path in (self.sqlite_path, self.extracted_data_path, self.field_meta_path)
                    if not path.exists()
                ],
            }
        report = {
            "available": True,
            "delivery_files": {
                "sqlite": str(self.sqlite_path) if self.sqlite_path.exists() else None,
                "sql_dump": str(self.sql_dump_path) if self.sql_dump_path.exists() else None,
                "extracted_data": str(self.extracted_data_path) if self.extracted_data_path.exists() else None,
            },
            "mysql_config_note": self._check_mysql_readonly(),
        }
        if self.sqlite_path.exists():
            report.update(self._validate_sqlite(self.sqlite_path))
        else:
            report.update(self._validate_json_payload())
        return report

    def build_sqlite(self, output_path: str | Path | None = None) -> Path:
        if not self.is_available():
            raise FileNotFoundError("任务一成果不存在，无法导入 SQLite。")

        db_path = Path(output_path) if output_path else self.config.imported_db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db_path = self._prepare_output_path(db_path)

        if self.sqlite_path.exists():
            shutil.copyfile(self.sqlite_path, db_path)
            self._normalize_company_names_in_sqlite(db_path)
        else:
            rows_by_table = self._build_rows_by_table()
            connection = sqlite3.connect(db_path)
            try:
                self._create_tables(connection)
                self._insert_rows(connection, rows_by_table)
                connection.commit()
            finally:
                connection.close()
        return db_path

    def export_sql_dump(
        self,
        sqlite_path: str | Path | None = None,
        output_path: str | Path | None = None,
    ) -> Path:
        sql_path = Path(output_path) if output_path else self.config.imported_sql_dump_path
        sql_path.parent.mkdir(parents=True, exist_ok=True)
        if sql_path.exists():
            sql_path.unlink()

        if self.sql_dump_path.exists():
            sql_text = self.sql_dump_path.read_text(encoding="utf-8", errors="replace")
            sql_text = self._normalize_company_names_in_sql_text(sql_text)
            sql_path.write_text(sql_text, encoding="utf-8")
            return sql_path

        db_path = Path(sqlite_path) if sqlite_path else self.build_sqlite(self.config.imported_db_path)
        connection = sqlite3.connect(db_path)
        try:
            dump_lines = list(connection.iterdump())
        finally:
            connection.close()

        sql_path.write_text("\n".join(dump_lines) + "\n", encoding="utf-8")
        return sql_path

    def _validate_sqlite(self, sqlite_path: Path) -> dict[str, object]:
        connection = sqlite3.connect(sqlite_path)
        connection.row_factory = sqlite3.Row
        try:
            tables = [
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
            ]
            row_counts = {
                table_name: connection.execute(f"SELECT COUNT(*) AS c FROM {table_name}").fetchone()["c"]
                for table_name in TABLE_PAYLOAD_MAP
            }
            duplicate_examples: list[dict[str, object]] = []
            for table_name in TABLE_PAYLOAD_MAP:
                rows = connection.execute(
                    f"""
                    SELECT stock_code, report_period, COUNT(*) AS count
                    FROM {table_name}
                    GROUP BY stock_code, report_period
                    HAVING COUNT(*) > 1
                    ORDER BY stock_code, report_period
                    """
                ).fetchall()
                duplicate_examples.extend(dict(row) | {"table_name": table_name} for row in rows)

            stock_codes = sorted(
                row["stock_code"]
                for row in connection.execute(
                    "SELECT DISTINCT stock_code FROM income_sheet ORDER BY stock_code"
                ).fetchall()
            )
            report_periods = sorted(
                row["report_period"]
                for row in connection.execute(
                    "SELECT DISTINCT report_period FROM income_sheet ORDER BY report_period"
                ).fetchall()
            )
            stock_abbr_mismatch = []
            for stock_code, expected_name in self._load_stock_alias_map().items():
                rows = connection.execute(
                    "SELECT DISTINCT stock_abbr FROM income_sheet WHERE stock_code = ?",
                    (stock_code,),
                ).fetchall()
                actual_names = [row["stock_abbr"] for row in rows if row["stock_abbr"] is not None]
                if not actual_names or expected_name not in actual_names:
                    stock_abbr_mismatch.append(
                        {
                            "stock_code": stock_code,
                            "expected_stock_abbr": expected_name,
                            "actual_stock_abbr_values": actual_names,
                        }
                    )

            field_coverage: dict[str, dict[str, int]] = {}
            for table_name, fields in {
                "core_performance_indicators_sheet": ["operating_revenue_yoy_growth", "net_profit_yoy_growth"],
                "balance_sheet": ["asset_liability_ratio"],
                "income_sheet": ["operating_revenue_yoy_growth", "net_profit_yoy_growth"],
            }.items():
                total = row_counts[table_name]
                field_coverage[table_name] = {
                    field_name: connection.execute(
                        f"SELECT COUNT(*) AS c FROM {table_name} WHERE {field_name} IS NOT NULL"
                    ).fetchone()["c"]
                    for field_name in fields
                }
                field_coverage[table_name]["_total"] = total

            suspicious_values = [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT stock_code, report_period, eps
                    FROM core_performance_indicators_sheet
                    WHERE eps IS NOT NULL AND ABS(eps) > 100
                    """
                ).fetchall()
            ]
            task2_sample = [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT total_profit
                    FROM income_sheet
                    WHERE stock_code = '600080' AND report_period = '2025Q3'
                    """
                ).fetchall()
            ]
        finally:
            connection.close()

        return {
            "source": "sqlite",
            "tables": tables,
            "row_counts": row_counts,
            "company_count": len(stock_codes),
            "stock_codes": stock_codes,
            "report_periods": report_periods,
            "duplicate_pair_count": len(duplicate_examples),
            "duplicate_examples": duplicate_examples[:12],
            "stock_abbr_mismatch": stock_abbr_mismatch,
            "field_coverage": field_coverage,
            "suspicious_values": suspicious_values,
            "task2_sample": task2_sample,
        }

    def _validate_json_payload(self) -> dict[str, object]:
        payload = self._load_payload()
        items = payload["success"]
        duplicate_counter = Counter(
            (item["file_info"].get("stock_code"), item["file_info"].get("report_period"))
            for item in items
        )
        duplicate_pairs = [
            {"stock_code": stock_code, "report_period": report_period, "count": count}
            for (stock_code, report_period), count in duplicate_counter.items()
            if count > 1
        ]
        duplicate_pairs.sort(key=lambda item: (item["stock_code"], item["report_period"]))

        missing_fields_by_table: dict[str, list[str]] = {}
        for table_name, payload_key in TABLE_PAYLOAD_MAP.items():
            table_fields = self._table_fields(table_name)
            present_fields = set()
            for item in items:
                present_fields.update(item.get(payload_key, {}).keys())
            missing_fields_by_table[table_name] = sorted(
                field_name for field_name in table_fields if field_name not in present_fields
            )

        return {
            "source": "json",
            "statistics": payload.get("statistics", {}),
            "company_count": len({item["file_info"].get("stock_code") for item in items}),
            "report_periods": sorted({item["file_info"].get("report_period") for item in items}),
            "duplicate_pair_count": len(duplicate_pairs),
            "duplicate_examples": duplicate_pairs[:12],
            "missing_fields_by_table": missing_fields_by_table,
            "suspicious_values": self._find_suspicious_values(items),
        }

    def _build_rows_by_table(self) -> dict[str, list[dict]]:
        payload = self._load_payload()
        items = payload["success"]
        rows_by_table: dict[str, list[dict]] = {table_name: [] for table_name in TABLE_PAYLOAD_MAP}

        for item in items:
            file_info = item.get("file_info", {})
            for table_name, payload_key in TABLE_PAYLOAD_MAP.items():
                row = self._build_row(table_name, item.get(payload_key, {}), file_info)
                rows_by_table[table_name].append(row)

        rows_by_table = {
            table_name: self._deduplicate_rows(table_name, rows)
            for table_name, rows in rows_by_table.items()
        }

        for table_name, rows in rows_by_table.items():
            self._derive_fields(table_name, rows)

        return rows_by_table

    def _build_row(self, table_name: str, source_row: dict, file_info: dict) -> dict:
        fields = self._table_fields(table_name)
        row = {field_name: None for field_name in fields}
        for field_name in fields:
            if field_name in source_row:
                row[field_name] = source_row.get(field_name)

        row["stock_code"] = self._normalize_stock_code(
            source_row.get("stock_code") or file_info.get("stock_code")
        )
        row["stock_abbr"] = source_row.get("stock_abbr") or file_info.get("stock_abbr")
        row["report_period"] = source_row.get("report_period") or file_info.get("report_period")
        row["report_year"] = source_row.get("report_year") or self._infer_report_year(row["report_period"])

        for field_name, value in list(row.items()):
            row[field_name] = self._normalize_field_value(table_name, field_name, value)

        if "source_report_path" not in row:
            row["source_report_path"] = source_row.get("source_report_path")
        if "source_report_type" not in row:
            row["source_report_type"] = source_row.get("source_report_type") or (
                "summary" if file_info.get("is_summary") else "report"
            )
        return row

    def _deduplicate_rows(self, table_name: str, rows: list[dict]) -> list[dict]:
        grouped: dict[tuple[str | None, str | None], list[dict]] = defaultdict(list)
        for row in rows:
            grouped[(row.get("stock_code"), row.get("report_period"))].append(row)

        deduplicated: list[dict] = []
        for key in sorted(grouped):
            candidates = grouped[key]
            candidates.sort(key=self._row_priority, reverse=True)
            deduplicated.append(candidates[0])
        return deduplicated

    @staticmethod
    def _row_priority(row: dict) -> tuple[int, int]:
        source_type = 1 if row.get("source_report_type") == "report" else 0
        non_null_count = sum(1 for value in row.values() if value is not None)
        return source_type, non_null_count

    def _derive_fields(self, table_name: str, rows: list[dict]) -> None:
        if table_name == "balance_sheet":
            for row in rows:
                if row.get("asset_liability_ratio") is None:
                    assets = self._as_float(row.get("asset_total_assets"))
                    liabilities = self._as_float(row.get("liability_total_liabilities"))
                    if assets and liabilities is not None:
                        row["asset_liability_ratio"] = round(liabilities / assets * 100, 2)

        grouped = {
            (row.get("stock_code"), self._period_suffix(row.get("report_period")), row.get("report_year")): row
            for row in rows
        }
        for row in rows:
            stock_code = row.get("stock_code")
            report_period = row.get("report_period")
            report_year = row.get("report_year")
            suffix = self._period_suffix(report_period)
            if stock_code is None or suffix is None or report_year is None:
                continue
            prev_row = grouped.get((stock_code, suffix, report_year - 1))
            if not prev_row:
                continue
            for target_field, base_field in YOY_FIELD_MAP.get(table_name, {}).items():
                if row.get(target_field) is not None:
                    continue
                current_value = self._as_float(row.get(base_field))
                previous_value = self._as_float(prev_row.get(base_field))
                if current_value is None or previous_value in (None, 0):
                    continue
                row[target_field] = round((current_value - previous_value) / abs(previous_value) * 100, 2)

    def _create_tables(self, connection: sqlite3.Connection) -> None:
        workbook = load_workbook(self.config.schema_info_path, read_only=True, data_only=True)
        table_name_map = {
            "核心业绩指标表": "core_performance_indicators_sheet",
            "资产负债表": "balance_sheet",
            "现金流量表": "cash_flow_sheet",
            "利润表": "income_sheet",
        }
        extra_columns = ["source_report_path TEXT", "source_report_type TEXT"]
        for sheet_name, table_name in table_name_map.items():
            worksheet = workbook[sheet_name]
            columns_sql: list[str] = []
            column_names: set[str] = set()
            for row in list(worksheet.iter_rows(values_only=True))[1:]:
                field_name, _, field_type, *_ = row
                if not field_name:
                    continue
                column_names.add(str(field_name))
                sqlite_type = self._map_mysql_type_to_sqlite(str(field_type))
                columns_sql.append(f"{field_name} {sqlite_type}")
            for extra in extra_columns:
                extra_name = extra.split()[0]
                if extra_name not in column_names:
                    columns_sql.append(extra)
            connection.execute(f"CREATE TABLE {table_name} ({', '.join(columns_sql)});")

    @staticmethod
    def _insert_rows(connection: sqlite3.Connection, rows_by_table: dict[str, list[dict]]) -> None:
        for table_name, rows in rows_by_table.items():
            if not rows:
                continue
            columns = list(rows[0].keys())
            placeholders = ", ".join("?" for _ in columns)
            sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
            connection.executemany(sql, [tuple(row.get(column) for column in columns) for row in rows])

    def _load_payload(self) -> dict:
        if self._payload is None:
            self._payload = json.loads(self.extracted_data_path.read_text(encoding="utf-8"))
        return self._payload

    def _load_field_meta(self) -> dict:
        if self._field_meta is None:
            self._field_meta = json.loads(self.field_meta_path.read_text(encoding="utf-8"))
        return self._field_meta

    def _load_stock_alias_map(self) -> dict[str, str]:
        if self._stock_alias_map is None:
            alias_map: dict[str, str] = {}
            try:
                metadata = MetadataRepository(self.config.stock_info_path, self.config.schema_info_path)
                alias_map = {
                    profile.stock_code: profile.stock_abbr
                    for profile in metadata.companies.values()
                    if profile.stock_code and profile.stock_abbr
                }
            except Exception:
                alias_map = {}

            if not alias_map and self.stock_alias_path.exists():
                rows = json.loads(self.stock_alias_path.read_text(encoding="utf-8"))
                alias_map = {
                    str(row["stock_code"]).zfill(6): str(row["stock_abbr"])
                    for row in rows
                    if row.get("stock_code") and row.get("stock_abbr")
                }
            self._stock_alias_map = alias_map
        return self._stock_alias_map

    def _table_fields(self, table_name: str) -> dict[str, dict]:
        return self._load_field_meta()["tables"][table_name]["fields"]

    def _normalize_company_names_in_sqlite(self, sqlite_path: Path) -> None:
        alias_map = self._load_stock_alias_map()
        if not alias_map:
            return
        connection = sqlite3.connect(sqlite_path)
        try:
            for table_name in TABLE_PAYLOAD_MAP:
                for stock_code, stock_abbr in alias_map.items():
                    connection.execute(
                        f"UPDATE {table_name} SET stock_abbr = ? WHERE stock_code = ?",
                        (stock_abbr, stock_code),
                    )
            connection.commit()
        finally:
            connection.close()

    def _normalize_company_names_in_sql_text(self, sql_text: str) -> str:
        alias_map = self._load_stock_alias_map()
        if not alias_map:
            return sql_text
        for stock_code, stock_abbr in alias_map.items():
            pattern = re.compile(
                rf"(\(\s*[^,]+,\s*'{re.escape(stock_code)}'\s*,\s*')([^']*)(')",
                re.MULTILINE,
            )
            sql_text = pattern.sub(rf"\1{stock_abbr}\3", sql_text)
        return sql_text

    def _normalize_field_value(self, table_name: str, field_name: str, value):
        if value is None:
            return None
        if field_name in {"stock_code", "stock_abbr", "report_period", "source_report_path", "source_report_type"}:
            return value
        if field_name == "report_year":
            return self._infer_report_year(value) if isinstance(value, str) else value

        field_meta = self._table_fields(table_name).get(field_name, {})
        if not field_meta.get("is_numeric"):
            return value
        numeric_value = self._as_float(value)
        if numeric_value is None:
            return None

        unit = field_meta.get("unit")
        if unit == "万元" and abs(numeric_value) >= 10_000_000:
            numeric_value /= 10_000.0
        if unit == "%" and abs(numeric_value) > 1_000:
            return None
        if unit == "元" and ("eps" in field_name or "per_share" in field_name) and abs(numeric_value) > 100:
            return None
        return round(numeric_value, 4 if field_name == "eps" else 2)

    def _find_suspicious_values(self, items: list[dict]) -> list[dict[str, object]]:
        suspicious: list[dict[str, object]] = []
        for item in items:
            file_info = item.get("file_info", {})
            stock_code = file_info.get("stock_code")
            report_period = file_info.get("report_period")
            eps = item.get("core_performance", {}).get("eps")
            if isinstance(eps, (int, float)) and abs(eps) > 100:
                suspicious.append(
                    {
                        "stock_code": stock_code,
                        "report_period": report_period,
                        "field": "eps",
                        "value": eps,
                    }
                )
            asset_ratio = item.get("balance_sheet", {}).get("asset_liability_ratio")
            if isinstance(asset_ratio, (int, float)) and abs(asset_ratio) > 100:
                suspicious.append(
                    {
                        "stock_code": stock_code,
                        "report_period": report_period,
                        "field": "asset_liability_ratio",
                        "value": asset_ratio,
                    }
                )
        return suspicious[:20]

    def _check_mysql_readonly(self) -> dict[str, object]:
        mysql_path = shutil.which("mysql")
        if not mysql_path:
            return {"available": False, "message": "未发现 mysql 客户端。"}
        if not self.db_config_path.exists():
            return {"available": False, "message": "未发现任务一数据库配置文件。"}

        namespace: dict[str, object] = {}
        exec(self.db_config_path.read_text(encoding="utf-8"), namespace)
        config = namespace.get("DB_CONFIG_READONLY")
        if not isinstance(config, dict):
            return {"available": False, "message": "未读取到 DB_CONFIG_READONLY。"}

        command = [
            mysql_path,
            "-h",
            str(config.get("host", "localhost")),
            "-P",
            str(config.get("port", 3306)),
            "-u",
            str(config.get("user", "")),
            f"-p{config.get('password', '')}",
            "-D",
            str(config.get("database", "")),
            "-N",
            "-e",
            "SHOW TABLES;",
        ]
        completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if completed.returncode != 0:
            return {
                "available": False,
                "message": completed.stderr.strip() or completed.stdout.strip() or "连接失败",
            }
        return {"available": True, "tables": [line.strip() for line in completed.stdout.splitlines() if line.strip()]}

    @staticmethod
    def _prepare_output_path(db_path: Path) -> Path:
        if not db_path.exists():
            return db_path
        try:
            db_path.unlink()
            return db_path
        except PermissionError:
            index = 1
            while True:
                candidate = db_path.with_name(f"{db_path.stem}_{index}{db_path.suffix}")
                if not candidate.exists():
                    return candidate
                index += 1

    @staticmethod
    def _map_mysql_type_to_sqlite(mysql_type: str) -> str:
        lowered = mysql_type.lower()
        if "int" in lowered:
            return "INTEGER"
        if any(token in lowered for token in ("decimal", "float", "double")):
            return "REAL"
        return "TEXT"

    @staticmethod
    def _normalize_stock_code(value) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text.zfill(6) if text.isdigit() else text

    @staticmethod
    def _infer_report_year(value) -> int | None:
        if value is None:
            return None
        text = str(value)
        return int(text[:4]) if len(text) >= 4 and text[:4].isdigit() else None

    @staticmethod
    def _period_suffix(report_period: str | None) -> str | None:
        if not report_period:
            return None
        if report_period.endswith("FY"):
            return "FY"
        if report_period.endswith("Q1"):
            return "Q1"
        if report_period.endswith("HY") or report_period.endswith("H1"):
            return "HY"
        if report_period.endswith("Q3"):
            return "Q3"
        return None

    @staticmethod
    def _as_float(value) -> float | None:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
