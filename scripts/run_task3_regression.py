from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant.database import MySQLCLIExecutor, MySQLConnectionConfig
from task3_assistant.config import Task3Config
from task3_assistant.regression import Task3RegressionRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Run task3 regression cases.")
    parser.add_argument(
        "--project-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Project root directory.",
    )
    parser.add_argument(
        "--sqlite-db",
        default=None,
        help="Optional SQLite database path.",
    )
    parser.add_argument(
        "--db-mode",
        choices=("sqlite", "mysql"),
        default="mysql",
        help="Database backend mode.",
    )
    parser.add_argument("--mysql-host", default=os.getenv("TASK_DB_HOST", "localhost"))
    parser.add_argument("--mysql-port", type=int, default=int(os.getenv("TASK_DB_PORT", "3306")))
    parser.add_argument("--mysql-user", default=os.getenv("TASK_DB_USER", "reader"))
    parser.add_argument("--mysql-password", default=os.getenv("TASK_DB_PASSWORD", "reader123"))
    parser.add_argument("--mysql-database", default=os.getenv("TASK_DB_NAME", "financial_report"))
    args = parser.parse_args()

    config = Task3Config.autodetect(args.project_root)
    executor = None
    if args.db_mode == "mysql":
        if not args.mysql_user:
            raise SystemExit("mysql 模式下必须提供 --mysql-user 或设置环境变量 TASK_DB_USER")
        executor = MySQLCLIExecutor(
            MySQLConnectionConfig(
                host=args.mysql_host,
                port=args.mysql_port,
                user=args.mysql_user,
                password=args.mysql_password,
                database=args.mysql_database,
            )
        )
    summary = Task3RegressionRunner(config, sqlite_db_path=args.sqlite_db, executor=executor).run(
        Path(args.project_root) / "examples" / "task3_examples.json"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
