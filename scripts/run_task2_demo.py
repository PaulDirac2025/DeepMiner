from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import LLMClient, LLMConfig, MockDatabaseBuilder, Task1ArtifactBridge, Task2Assistant, Task2Config
from task2_assistant.database import MySQLCLIExecutor, MySQLConnectionConfig


def main() -> None:
    project_root_default = Path(__file__).resolve().parent.parent
    load_dotenv(project_root_default / ".env")

    parser = argparse.ArgumentParser(description="Run the Task2 assistant.")
    parser.add_argument(
        "--project-root",
        default=str(project_root_default),
        help="Project root directory.",
    )
    parser.add_argument(
        "--sqlite-db",
        default=None,
        help="Optional SQLite database path. If omitted, use task1 full artifact by default.",
    )
    parser.add_argument(
        "--db-mode",
        choices=("sqlite", "mysql", "mock"),
        default="sqlite",
        help="Database backend mode. Default is sqlite (real data).",
    )
    parser.add_argument("--mysql-host", default=os.getenv("TASK_DB_HOST", "localhost"))
    parser.add_argument("--mysql-port", type=int, default=int(os.getenv("TASK_DB_PORT", "3306")))
    parser.add_argument("--mysql-user", default=os.getenv("TASK_DB_USER", ""))
    parser.add_argument("--mysql-password", default=os.getenv("TASK_DB_PASSWORD", ""))
    parser.add_argument("--mysql-database", default=os.getenv("TASK_DB_NAME", "financial_report"))
    parser.add_argument(
        "--allow-mock",
        action="store_true",
        help="Allow fallback to mock database if task1 artifact is unavailable.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not execute SQL against database; only generate plans/SQL and export.",
    )
    args = parser.parse_args()

    config = Task2Config.autodetect(args.project_root)
    sqlite_db_path = args.sqlite_db
    executor = None

    if args.db_mode == "mysql":
        if not args.mysql_user:
            raise SystemExit("MySQL mode requires --mysql-user or env TASK_DB_USER.")
        executor = MySQLCLIExecutor(
            MySQLConnectionConfig(
                host=args.mysql_host,
                port=args.mysql_port,
                user=args.mysql_user,
                password=args.mysql_password,
                database=args.mysql_database,
            )
        )
        print(f"Database: mysql {args.mysql_user}@{args.mysql_host}:{args.mysql_port}/{args.mysql_database}")
    elif not args.dry_run:
        if args.db_mode == "mock":
            sqlite_db_path = str(MockDatabaseBuilder(config).build())
            print(f"Database: mock sqlite {sqlite_db_path}")
        elif not sqlite_db_path:
            task1_bridge = Task1ArtifactBridge(config)
            if task1_bridge.is_available():
                sqlite_db_path = str(task1_bridge.build_sqlite(config.imported_db_path))
                report = task1_bridge.validate()
                print(f"Database: task1 sqlite {sqlite_db_path}")
                print(
                    "Task1 check: "
                    f"source={report.get('source')}, duplicate_pairs={report.get('duplicate_pair_count', 0)}"
                )
            elif args.allow_mock:
                sqlite_db_path = str(MockDatabaseBuilder(config).build())
                print(f"Database: mock sqlite {sqlite_db_path}")
            else:
                raise SystemExit(
                    "Task1 real artifact not found. Refuse mock fallback by default. "
                    "Use --allow-mock to force mock mode."
                )
        else:
            db_path = Path(sqlite_db_path)
            if not db_path.exists():
                raise SystemExit(f"SQLite path not found: {db_path}")
            print(f"Database: sqlite {db_path}")

    llm = LLMClient(LLMConfig.from_env())
    print(f"LLM: {llm.config.model} @ {llm.config.base_url} (available={llm.available})")

    assistant = Task2Assistant(config=config, sqlite_db_path=sqlite_db_path, executor=executor, llm=llm)
    results = assistant.run_task2_file()
    print(f"Completed {len(results)} questions. Export: {config.export_path}")


if __name__ == "__main__":
    main()
