from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import LLMClient, LLMConfig, Task2Config
from task2_assistant.database import MySQLCLIExecutor, MySQLConnectionConfig
from task2_assistant.regression import Task2RegressionRunner


def main() -> None:
    parser = argparse.ArgumentParser(description="Run task2 regression cases on the mock database.")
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

    config = Task2Config.autodetect(args.project_root)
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
    llm = LLMClient(LLMConfig(
        api_key=os.getenv("LLM_API_KEY", "sk-XhuYJnyjvDHwnltBSU7CQQ"),
        base_url=os.getenv("LLM_BASE_URL", "https://llmapi.paratera.com/v1"),
        model=os.getenv("LLM_MODEL", "GLM-4-Flash"),
        timeout=float(os.getenv("LLM_TIMEOUT", "30")),
    ))
    summary = Task2RegressionRunner(config, sqlite_db_path=args.sqlite_db, executor=executor, llm=llm).run()
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
