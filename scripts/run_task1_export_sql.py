from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import Task1ArtifactBridge, Task2Config


def main() -> None:
    parser = argparse.ArgumentParser(description="Export task1 artifacts to a local SQL dump.")
    parser.add_argument(
        "--project-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Project root directory.",
    )
    parser.add_argument(
        "--sqlite-out",
        default=None,
        help="Optional output SQLite path.",
    )
    parser.add_argument(
        "--sql-out",
        default=None,
        help="Optional output SQL dump path.",
    )
    args = parser.parse_args()

    config = Task2Config.autodetect(args.project_root)
    bridge = Task1ArtifactBridge(config)
    sqlite_path = bridge.build_sqlite(args.sqlite_out or config.imported_db_path)
    sql_path = bridge.export_sql_dump(sqlite_path=sqlite_path, output_path=args.sql_out or config.imported_sql_dump_path)
    print(f"已生成本地 SQLite: {sqlite_path}")
    print(f"已生成 SQL dump: {sql_path}")


if __name__ == "__main__":
    main()
