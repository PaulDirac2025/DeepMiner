from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from task2_assistant.config import Task2Config
from task3_assistant.config import Task3Config


TASK2_CHART_KEYWORDS = (
    "\u8d8b\u52bf",  # 趋势
    "\u53d8\u5316",  # 变化
    "\u7ed8\u56fe",  # 绘图
    "\u53ef\u89c6\u5316",  # 可视化
    "\u5bf9\u6bd4",  # 对比
    "\u6392\u540d",  # 排名
    "\u524d\u4e94",  # 前五
    "\u524d\u5341",  # 前十
)

TASK3_EVIDENCE_KEYWORDS = (
    "\u7814\u62a5",  # 研报
    "\u533b\u4fdd",  # 医保
    "\u76ee\u5f55",  # 目录
    "\u653f\u7b56",  # 政策
    "\u539f\u56e0",  # 原因
    "\u9a71\u52a8",  # 驱动
    "\u89e3\u91ca",  # 解释
    "\u53d7\u76ca",  # 受益
    "\u6765\u6e90",  # 来源
    "\u8bc1\u636e",  # 证据
)


def _load_rows(path: Path) -> tuple[list[str], list[tuple]]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook[workbook.sheetnames[0]]
    headers = [str(cell.value) for cell in worksheet[1]]
    rows = [row for row in worksheet.iter_rows(min_row=2, values_only=True) if row and row[0]]
    return headers, rows


def _safe_json_loads(value: object) -> tuple[bool, list[dict]]:
    try:
        payload = json.loads(str(value))
        if isinstance(payload, list):
            return True, payload
        return False, []
    except Exception:
        return False, []


def _join_questions(question_cell: object) -> str:
    ok, payload = _safe_json_loads(question_cell)
    if not ok:
        return str(question_cell or "")
    return " ".join(str(turn.get("Q", "")) for turn in payload if isinstance(turn, dict))


def _has_reference(answer_payload: list[dict]) -> bool:
    for turn in answer_payload:
        if not isinstance(turn, dict):
            continue
        answer = turn.get("A", {})
        if isinstance(answer, dict) and answer.get("references"):
            return True
    return False


def _has_image(answer_payload: list[dict]) -> bool:
    for turn in answer_payload:
        if not isinstance(turn, dict):
            continue
        answer = turn.get("A", {})
        if isinstance(answer, dict) and answer.get("image"):
            return True
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Quality gate for Task2/Task3 exported results.")
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--result2", default="result_2.xlsx")
    parser.add_argument("--result3", default="result_3.xlsx")
    parser.add_argument("--strict", action="store_true", help="Enable stricter thresholds.")
    args = parser.parse_args()

    root = Path(args.project_root)
    result2_path = (root / args.result2).resolve()
    result3_path = (root / args.result3).resolve()

    if not result2_path.exists() or not result3_path.exists():
        raise SystemExit("Missing result files. Please run task2/task3 export first.")

    task2_config = Task2Config.autodetect(root)
    task3_config = Task3Config.autodetect(root)

    _, task2_questions = _load_rows(task2_config.question_file_path)
    _, task3_questions = _load_rows(task3_config.question_file_path)
    _, task2_results = _load_rows(result2_path)
    _, task3_results = _load_rows(result3_path)

    task2_question_count = len(task2_questions)
    task3_question_count = len(task3_questions)

    task2_sql_nonempty = 0
    task2_answer_json_ok = 0
    task2_chart_required = 0
    task2_chart_hit = 0

    for row in task2_results:
        question_text = _join_questions(row[1])
        sql_text = str(row[2] or "").strip()
        chart_type = str(row[3] or "").strip()
        answer_ok, _ = _safe_json_loads(row[4])

        if sql_text not in ("", "\u65e0"):
            task2_sql_nonempty += 1
        if answer_ok:
            task2_answer_json_ok += 1
        if any(keyword in question_text for keyword in TASK2_CHART_KEYWORDS):
            task2_chart_required += 1
            if chart_type not in ("", "\u65e0"):
                task2_chart_hit += 1

    task3_sql_nonempty = 0
    task3_answer_json_ok = 0
    task3_ref_required = 0
    task3_ref_hit = 0
    task3_image_count = 0

    result_question_ids: list[str] = []
    for row in task3_results:
        question_id = str(row[0])
        question_text = _join_questions(row[1])
        sql_text = str(row[2] or "").strip()
        answer_ok, answer_payload = _safe_json_loads(row[3])
        has_ref = _has_reference(answer_payload)
        has_image = _has_image(answer_payload)

        result_question_ids.append(question_id)
        if sql_text not in ("", "\u65e0"):
            task3_sql_nonempty += 1
        if answer_ok:
            task3_answer_json_ok += 1
        if has_image:
            task3_image_count += 1
        if any(keyword in question_text for keyword in TASK3_EVIDENCE_KEYWORDS):
            task3_ref_required += 1
            if has_ref:
                task3_ref_hit += 1

    trace_files = 0
    for question_id in result_question_ids:
        trace_path = task3_config.trace_dir / f"{question_id}.json"
        if trace_path.exists():
            trace_files += 1

    def ratio(num: int, den: int) -> float:
        return round((num / den) if den else 1.0, 4)

    metrics = {
        "task2": {
            "question_count": task2_question_count,
            "result_count": len(task2_results),
            "row_coverage": ratio(len(task2_results), task2_question_count),
            "sql_nonempty_rate": ratio(task2_sql_nonempty, len(task2_results)),
            "answer_json_valid_rate": ratio(task2_answer_json_ok, len(task2_results)),
            "chart_required_count": task2_chart_required,
            "chart_required_hit_rate": ratio(task2_chart_hit, task2_chart_required),
        },
        "task3": {
            "question_count": task3_question_count,
            "result_count": len(task3_results),
            "row_coverage": ratio(len(task3_results), task3_question_count),
            "sql_nonempty_rate": ratio(task3_sql_nonempty, len(task3_results)),
            "answer_json_valid_rate": ratio(task3_answer_json_ok, len(task3_results)),
            "evidence_required_count": task3_ref_required,
            "evidence_reference_hit_rate": ratio(task3_ref_hit, task3_ref_required),
            "image_coverage_rate": ratio(task3_image_count, len(task3_results)),
            "trace_file_coverage": ratio(trace_files, len(task3_results)),
        },
    }

    if args.strict:
        thresholds = {
            "task2_row_coverage": 1.0,
            "task2_sql_nonempty_rate": 0.65,
            "task2_answer_json_valid_rate": 1.0,
            "task2_chart_required_hit_rate": 0.85,
            "task3_row_coverage": 1.0,
            "task3_sql_nonempty_rate": 0.55,
            "task3_answer_json_valid_rate": 1.0,
            "task3_evidence_reference_hit_rate": 0.85,
            "task3_trace_file_coverage": 0.98,
        }
    else:
        thresholds = {
            "task2_row_coverage": 1.0,
            "task2_sql_nonempty_rate": 0.55,
            "task2_answer_json_valid_rate": 1.0,
            "task2_chart_required_hit_rate": 0.75,
            "task3_row_coverage": 1.0,
            "task3_sql_nonempty_rate": 0.45,
            "task3_answer_json_valid_rate": 1.0,
            "task3_evidence_reference_hit_rate": 0.75,
            "task3_trace_file_coverage": 0.95,
        }

    checks = {
        "task2_row_coverage": metrics["task2"]["row_coverage"] >= thresholds["task2_row_coverage"],
        "task2_sql_nonempty_rate": metrics["task2"]["sql_nonempty_rate"] >= thresholds["task2_sql_nonempty_rate"],
        "task2_answer_json_valid_rate": metrics["task2"]["answer_json_valid_rate"] >= thresholds["task2_answer_json_valid_rate"],
        "task2_chart_required_hit_rate": metrics["task2"]["chart_required_hit_rate"] >= thresholds["task2_chart_required_hit_rate"],
        "task3_row_coverage": metrics["task3"]["row_coverage"] >= thresholds["task3_row_coverage"],
        "task3_sql_nonempty_rate": metrics["task3"]["sql_nonempty_rate"] >= thresholds["task3_sql_nonempty_rate"],
        "task3_answer_json_valid_rate": metrics["task3"]["answer_json_valid_rate"] >= thresholds["task3_answer_json_valid_rate"],
        "task3_evidence_reference_hit_rate": metrics["task3"]["evidence_reference_hit_rate"] >= thresholds["task3_evidence_reference_hit_rate"],
        "task3_trace_file_coverage": metrics["task3"]["trace_file_coverage"] >= thresholds["task3_trace_file_coverage"],
    }

    summary = {
        "pass": all(checks.values()),
        "thresholds": thresholds,
        "checks": checks,
        "metrics": metrics,
        "result_files": {
            "task2": str(result2_path),
            "task3": str(result3_path),
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if not summary["pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
