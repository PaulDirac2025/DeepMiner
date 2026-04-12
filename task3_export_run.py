from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))

from task2_assistant import Task1ArtifactBridge, Task2Config
from task2_assistant.llm_client import LLMClient, LLMConfig
from task3_assistant import Task3Assistant, Task3Config


def main() -> None:
    project_root = Path(".").resolve()
    load_dotenv(project_root / ".env")
    config = Task3Config.autodetect(project_root)
    task2_config = Task2Config.autodetect(project_root)
    bridge = Task1ArtifactBridge(task2_config)
    if not bridge.is_available():
        raise SystemExit("Task1 real artifact not found. Please provide task1 full output first.")

    sqlite_db_path = str(bridge.build_sqlite(task2_config.imported_db_path))
    llm = LLMClient(LLMConfig.from_env())
    print(f"LLM: {llm.config.model} @ {llm.config.base_url} (available={llm.available})")
    print(f"Database: task1 sqlite {sqlite_db_path}")
    print("Running full Task3 export...")

    assistant = Task3Assistant(config, sqlite_db_path=sqlite_db_path, llm=llm)
    results = assistant.run_task3_file()
    print(f"Export complete. {len(results)} conversations processed.")
    print(f"Output: {config.export_path}")
    if config.export_path.exists():
        print(f"File size: {config.export_path.stat().st_size / 1024:.1f} KB")


if __name__ == "__main__":
    main()
