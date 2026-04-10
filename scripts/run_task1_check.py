from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import Task1ArtifactBridge, Task2Config


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate task1 artifacts and integration readiness.")
    parser.add_argument(
        "--project-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="Project root directory.",
    )
    args = parser.parse_args()

    config = Task2Config.autodetect(args.project_root)
    bridge = Task1ArtifactBridge(config)
    report = bridge.validate()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if bridge.is_available():
        sqlite_db_path = bridge.build_sqlite(config.imported_db_path)
        print(f"已生成任务一导入库: {sqlite_db_path}")


if __name__ == "__main__":
    main()
