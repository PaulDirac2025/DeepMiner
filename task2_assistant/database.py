from __future__ import annotations

import csv
import io
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .models import ExecutionResult


@dataclass(frozen=True)
class MySQLConnectionConfig:
    host: str
    port: int
    user: str
    password: str | None
    database: str
    charset: str = "utf8mb4"
    mysql_binary: str | None = None


class SQLiteExecutor:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def execute(self, sql: str) -> ExecutionResult:
        if not sql or sql == "无":
            return ExecutionResult(error="未生成可执行 SQL", executed_sql=sql)
        if not self.db_path.exists():
            return ExecutionResult(error=f"数据库文件不存在: {self.db_path}", executed_sql=sql)
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        try:
            cursor = connection.execute(sql)
            rows = [dict(row) for row in cursor.fetchall()]
            columns = [column[0] for column in cursor.description] if cursor.description else []
            return ExecutionResult(rows=rows, columns=columns, executed_sql=sql)
        except sqlite3.DatabaseError as exc:
            return ExecutionResult(error=str(exc), executed_sql=sql)
        finally:
            connection.close()


class MySQLCLIExecutor:
    def __init__(self, config: MySQLConnectionConfig) -> None:
        self.config = config
        self.mysql_binary = config.mysql_binary or shutil.which("mysql")

    def execute(self, sql: str) -> ExecutionResult:
        if not sql or sql == "无":
            return ExecutionResult(error="未生成可执行 SQL", executed_sql=sql)
        if not self.mysql_binary:
            return ExecutionResult(error="未找到 mysql 命令行客户端。", executed_sql=sql)

        command = [
            self.mysql_binary,
            "--default-character-set=" + self.config.charset,
            "--batch",
            "--raw",
            "-h",
            self.config.host,
            "-P",
            str(self.config.port),
            "-u",
            self.config.user,
        ]
        if self.config.password:
            command.append(f"-p{self.config.password}")
        command.extend(["-D", self.config.database, "-e", sql])

        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if completed.returncode != 0:
            message = completed.stderr.strip() or completed.stdout.strip() or "MySQL 执行失败"
            return ExecutionResult(error=message, executed_sql=sql)

        stdout = completed.stdout.strip()
        if not stdout:
            return ExecutionResult(rows=[], columns=[], executed_sql=sql)

        reader = csv.reader(io.StringIO(stdout), delimiter="\t")
        records = list(reader)
        if not records:
            return ExecutionResult(rows=[], columns=[], executed_sql=sql)

        columns = records[0]
        rows = [
            {
                column: (None if value == "NULL" else value)
                for column, value in zip(columns, record)
            }
            for record in records[1:]
        ]
        return ExecutionResult(rows=rows, columns=columns, executed_sql=sql)


class DryRunExecutor:
    def execute(self, sql: str) -> ExecutionResult:
        return ExecutionResult(rows=[], columns=[], dry_run=True, executed_sql=sql)
