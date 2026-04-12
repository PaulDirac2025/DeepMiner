from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import Task1ArtifactBridge, Task2Config
from task2_assistant.database import MySQLCLIExecutor, MySQLConnectionConfig
from task3_assistant.config import Task3Config
from task3_assistant.regression import Task3RegressionRunner


def main() -> None:
    project_root_default = Path(__file__).resolve().parent.parent
    load_dotenv(project_root_default / ".env")

    parser = argparse.ArgumentParser(description="Run task3 hard regression cases.")
    parser.add_argument("--project-root", default=str(project_root_default), help="Project root directory.")
    parser.add_argument("--case-file", default="examples/task3_hard_cases.json", help="Case library path.")
    parser.add_argument("--sqlite-db", default=None, help="Optional SQLite database path.")
    parser.add_argument(
        "--db-mode",
        choices=("sqlite", "mysql"),
        default="sqlite",
        help="Database backend mode. Default is sqlite (real data).",
    )
    parser.add_argument("--mysql-host", default=os.getenv("TASK_DB_HOST", "localhost"))
    parser.add_argument("--mysql-port", type=int, default=int(os.getenv("TASK_DB_PORT", "3306")))
    parser.add_argument("--mysql-user", default=os.getenv("TASK_DB_USER", ""))
    parser.add_argument("--mysql-password", default=os.getenv("TASK_DB_PASSWORD", ""))
    parser.add_argument("--mysql-database", default=os.getenv("TASK_DB_NAME", "financial_report"))
    args = parser.parse_args()

    config = Task3Config.autodetect(args.project_root)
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
    elif not sqlite_db_path:
        task2_config = Task2Config.autodetect(args.project_root)
        bridge = Task1ArtifactBridge(task2_config)
        if not bridge.is_available():
            raise SystemExit("Task1 real artifact not found.")
        sqlite_db_path = str(bridge.build_sqlite(task2_config.imported_db_path))

    case_path = Path(args.project_root) / args.case_file
    summary = Task3RegressionRunner(config, sqlite_db_path=sqlite_db_path, executor=executor).run(case_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if summary["passed"] < summary["total"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
