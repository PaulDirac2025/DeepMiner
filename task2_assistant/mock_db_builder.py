from __future__ import annotations

import sqlite3
from pathlib import Path

from openpyxl import load_workbook

from .config import Task2Config
from .mock_data import MOCK_TABLE_ROWS


class MockDatabaseBuilder:
    def __init__(self, config: Task2Config) -> None:
        self.config = config

    def build(self, output_path: str | Path | None = None) -> Path:
        db_path = Path(output_path) if output_path else self.config.mock_db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db_path = self._prepare_output_path(db_path)

        connection = sqlite3.connect(db_path)
        try:
            self._create_tables(connection)
            self._insert_rows(connection)
            connection.commit()
        finally:
            connection.close()
        return db_path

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

    def _create_tables(self, connection: sqlite3.Connection) -> None:
        workbook = load_workbook(self.config.schema_info_path, read_only=True, data_only=True)
        table_name_map = {
            "核心业绩指标表": "core_performance_indicators_sheet",
            "资产负债表": "balance_sheet",
            "现金流量表": "cash_flow_sheet",
            "利润表": "income_sheet",
        }
        for sheet_name, table_name in table_name_map.items():
            worksheet = workbook[sheet_name]
            columns_sql: list[str] = []
            for row in list(worksheet.iter_rows(values_only=True))[1:]:
                field_name, _, field_type, *_ = row
                if not field_name:
                    continue
                sqlite_type = self._map_mysql_type_to_sqlite(str(field_type))
                columns_sql.append(f"{field_name} {sqlite_type}")
            connection.execute(f"CREATE TABLE {table_name} ({', '.join(columns_sql)});")

    def _insert_rows(self, connection: sqlite3.Connection) -> None:
        for table_name, rows in MOCK_TABLE_ROWS.items():
            if not rows:
                continue
            columns = list(rows[0].keys())
            placeholders = ", ".join("?" for _ in columns)
            sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
            connection.executemany(sql, [tuple(row.get(column) for column in columns) for row in rows])

    @staticmethod
    def _map_mysql_type_to_sqlite(mysql_type: str) -> str:
        lowered = mysql_type.lower()
        if "int" in lowered:
            return "INTEGER"
        if any(token in lowered for token in ("decimal", "float", "double")):
            return "REAL"
        return "TEXT"
