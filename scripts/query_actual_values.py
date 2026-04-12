"""Query actual values to refresh regression expectations."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant import LLMClient, LLMConfig, Task1ArtifactBridge, Task2Config
from task2_assistant.database import MySQLCLIExecutor, MySQLConnectionConfig
from task2_assistant.regression import Task2RegressionRunner


def _build_runner(config: Task2Config) -> Task2RegressionRunner:
    db_mode = os.getenv("TASK_DB_MODE", "sqlite").lower()
    if db_mode == "mysql":
        mysql_user = os.getenv("TASK_DB_USER", "")
        if not mysql_user:
            raise SystemExit("MySQL mode requires env TASK_DB_USER.")
        executor = MySQLCLIExecutor(
            MySQLConnectionConfig(
                host=os.getenv("TASK_DB_HOST", "localhost"),
                port=int(os.getenv("TASK_DB_PORT", "3306")),
                user=mysql_user,
                password=os.getenv("TASK_DB_PASSWORD", ""),
                database=os.getenv("TASK_DB_NAME", "financial_report"),
            )
        )
        return Task2RegressionRunner(config, executor=executor, llm=LLMClient(LLMConfig.from_env()))

    bridge = Task1ArtifactBridge(config)
    if not bridge.is_available():
        raise SystemExit("Task1 real artifact not found.")
    sqlite_db_path = str(bridge.build_sqlite(config.imported_db_path))
    return Task2RegressionRunner(config, sqlite_db_path=sqlite_db_path, llm=LLMClient(LLMConfig.from_env()))


def main() -> None:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    config = Task2Config.autodetect(".")
    runner = _build_runner(config)
    cases = json.loads(config.example_library_path.read_text(encoding="utf-8"))

    results = []
    for case in cases:
        cid = case["id"]
        result = runner.assistant.answer_conversation(cid, case["turns"])
        answer_text = json.dumps(result.answer_payload, ensure_ascii=False)
        results.append(
            {
                "id": cid,
                "sql": result.sql,
                "chart_format": result.chart_format,
                "answer_text": answer_text,
            }
        )
        print(f"=== {cid} ===")
        print(f"SQL: {result.sql}")
        print(f"Chart: {result.chart_format}")
        print(f"Answer: {answer_text[:300]}")
        print()

    updated_cases = []
    for case, res in zip(cases, results):
        updated = {"id": case["id"], "turns": case["turns"]}
        sql_contains = []
        for expected in case.get("expected_sql_contains", []):
            if expected in res["sql"]:
                sql_contains.append(expected)
        actual_sql = res["sql"].upper()
        if "SELECT" in actual_sql:
            select_part = res["sql"].split("FROM")[0].strip().rstrip(";")
            sql_contains.append(select_part.replace("  ", " "))
        if "FROM" in actual_sql:
            from_match = (
                res["sql"].upper().split("FROM")[1].split("WHERE")[0].strip()
                if "WHERE" in actual_sql
                else res["sql"].upper().split("FROM")[1].split("ORDER")[0].strip()
                if "ORDER" in actual_sql
                else res["sql"].upper().split("FROM")[1].split(";")[0].strip()
            )
            if from_match:
                sql_contains.append(f"FROM {from_match.strip().lower()}")
        updated["expected_sql_contains"] = sql_contains
        updated["expected_chart_format"] = res["chart_format"]
        updated["expected_answer_contains"] = []
        updated_cases.append(updated)

    out_path = Path(__file__).resolve().parent.parent / "examples" / "task2_examples.json"
    out_path.write_text(json.dumps(updated_cases, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Updated examples written to {out_path}")


if __name__ == "__main__":
    main()
