from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import Task1ArtifactBridge, Task2Config


def main() -> None:
    parser = argparse.ArgumentParser(description="Import task1 SQL dump into local MySQL.")
    parser.add_argument(
        "--project-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Project root directory.",
    )
    parser.add_argument("--mysql-host", default=os.getenv("TASK_DB_HOST", "localhost"))
    parser.add_argument("--mysql-port", type=int, default=int(os.getenv("TASK_DB_PORT", "3306")))
    parser.add_argument("--mysql-user", default=os.getenv("TASK_DB_USER"))
    parser.add_argument("--mysql-password", default=os.getenv("TASK_DB_PASSWORD"))
    parser.add_argument("--mysql-database", default=os.getenv("TASK_DB_NAME", "financial_report"))
    parser.add_argument(
        "--sql-path",
        default=None,
        help="Optional SQL dump path. Defaults to task1 delivered dump.",
    )
    args = parser.parse_args()

    if not args.mysql_user:
        raise SystemExit("必须提供 --mysql-user 或设置环境变量 TASK_DB_USER")

    mysql_binary = shutil.which("mysql")
    if not mysql_binary:
        raise SystemExit("未找到 mysql 命令行客户端。")

    config = Task2Config.autodetect(args.project_root)
    bridge = Task1ArtifactBridge(config)
    sql_path = Path(args.sql_path) if args.sql_path else bridge.export_sql_dump(output_path=config.imported_sql_dump_path)
    if not sql_path.exists():
        raise SystemExit(f"SQL dump 不存在: {sql_path}")

    create_db_command = [
        mysql_binary,
        "--default-character-set=utf8mb4",
        "-h",
        args.mysql_host,
        "-P",
        str(args.mysql_port),
        "-u",
        args.mysql_user,
    ]
    if args.mysql_password:
        create_db_command.append(f"-p{args.mysql_password}")
    create_db_command.extend(
        [
            "-e",
            f"CREATE DATABASE IF NOT EXISTS `{args.mysql_database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;",
        ]
    )
    created = subprocess.run(create_db_command, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if created.returncode != 0:
        raise SystemExit(created.stderr.strip() or created.stdout.strip() or "创建数据库失败")

    import_command = [
        mysql_binary,
        "--default-character-set=utf8mb4",
        "-h",
        args.mysql_host,
        "-P",
        str(args.mysql_port),
        "-u",
        args.mysql_user,
    ]
    if args.mysql_password:
        import_command.append(f"-p{args.mysql_password}")
    import_command.extend(["-D", args.mysql_database])
    with sql_path.open("rb") as handle:
        imported = subprocess.run(import_command, stdin=handle, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if imported.returncode != 0:
        raise SystemExit(imported.stderr.strip() or imported.stdout.strip() or "导入 SQL dump 失败")

    print(
        "已导入 MySQL："
        f"{args.mysql_user}@{args.mysql_host}:{args.mysql_port}/{args.mysql_database}"
    )
    print(f"使用的 SQL dump: {sql_path}")


if __name__ == "__main__":
    main()
