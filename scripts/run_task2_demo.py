from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import LLMClient, LLMConfig, MockDatabaseBuilder, Task1ArtifactBridge, Task2Assistant, Task2Config
from task2_assistant.database import MySQLCLIExecutor, MySQLConnectionConfig


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the task2 MVP assistant.")
    parser.add_argument(
        "--project-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Project root directory.",
    )
    parser.add_argument(
        "--sqlite-db",
        default=None,
        help="Optional SQLite database path converted from task1 output.",
    )
    parser.add_argument(
        "--db-mode",
        choices=("sqlite", "mysql", "mock"),
        default="mysql",
        help="Database backend mode.",
    )
    parser.add_argument("--mysql-host", default=os.getenv("TASK_DB_HOST", "localhost"))
    parser.add_argument("--mysql-port", type=int, default=int(os.getenv("TASK_DB_PORT", "3306")))
    parser.add_argument("--mysql-user", default=os.getenv("TASK_DB_USER", "reader"))
    parser.add_argument("--mysql-password", default=os.getenv("TASK_DB_PASSWORD", "reader123"))
    parser.add_argument("--mysql-database", default=os.getenv("TASK_DB_NAME", "financial_report"))
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not use any database. Only generate query plans, SQL and export files.",
    )
    args = parser.parse_args()

    config = Task2Config.autodetect(args.project_root)
    sqlite_db_path = args.sqlite_db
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
        print(
            "已启用 MySQL 模式："
            f"{args.mysql_user}@{args.mysql_host}:{args.mysql_port}/{args.mysql_database}"
        )
    elif not sqlite_db_path and not args.dry_run and args.db_mode == "sqlite":
        task1_bridge = Task1ArtifactBridge(config)
        if task1_bridge.is_available():
            sqlite_db_path = str(task1_bridge.build_sqlite(config.imported_db_path))
            report = task1_bridge.validate()
            print(f"已从任务一成果导入 SQLite: {sqlite_db_path}")
            print(
                "任务一检查："
                f"source={report.get('source')}，"
                f"duplicate_pairs={report.get('duplicate_pair_count', 0)}"
            )
        else:
            sqlite_db_path = str(MockDatabaseBuilder(config).build())
            print(f"已生成开发用 mock 数据库: {sqlite_db_path}")
    elif args.db_mode == "mock" and not args.dry_run:
        sqlite_db_path = str(MockDatabaseBuilder(config).build())
        print(f"已生成开发用 mock 数据库: {sqlite_db_path}")

    llm = LLMClient(LLMConfig(
        api_key=os.getenv("LLM_API_KEY", "sk-XhuYJnyjvDHwnltBSU7CQQ"),
        base_url=os.getenv("LLM_BASE_URL", "https://llmapi.paratera.com/v1"),
        model=os.getenv("LLM_MODEL", "GLM-4-Plus"),
    ))
    print(f"LLM: {llm.config.model} @ {llm.config.base_url} (available={llm.available})")

    assistant = Task2Assistant(config=config, sqlite_db_path=sqlite_db_path, executor=executor, llm=llm)
    results = assistant.run_task2_file()
    print(f"已处理 {len(results)} 个问题，结果已导出到 {config.export_path}")


if __name__ == "__main__":
    main()
