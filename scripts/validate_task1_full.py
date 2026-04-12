from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

TABLES = (
    "core_performance_indicators_sheet",
    "balance_sheet",
    "cash_flow_sheet",
    "income_sheet",
)


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: dict[str, Any]


def find_db_path(project_root: Path, explicit: str | None) -> Path:
    if explicit:
        db = Path(explicit)
        if db.exists():
            return db
        raise FileNotFoundError(f"Database file not found: {db}")
    cands = list(project_root.rglob("financial_report_full.sqlite"))
    if not cands:
        raise FileNotFoundError("Cannot find financial_report_full.sqlite under project root.")
    return cands[0]


def find_attachment1_path(project_root: Path, explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None
    for p in project_root.rglob("*.xlsx"):
        esc = str(p).encode("unicode_escape").decode("ascii")
        if "\\u5168\\u90e8\\u6570\\u636e" in esc and "\\u6b63\\u5f0f\\u6570\\u636e" in esc and "\\u9644\\u4ef61" in esc:
            return p
    return None


def normalize_stock_code(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if re.fullmatch(r"\d+\.0", text):
        text = str(int(float(text)))
    if text.isdigit():
        text = text.zfill(6)
    return text


def load_attachment1_stock_codes(path: Path) -> set[str]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    codes: set[str] = set()
    for row in list(ws.iter_rows(values_only=True))[1:]:
        if not row or row[1] is None:
            continue
        codes.add(normalize_stock_code(row[1]))
    return {c for c in codes if c}


def run_validation(
    db_path: Path,
    attachment1_path: Path | None,
    expected_etl_version: str | None,
    yoy_threshold: float,
    tiny_profit_tolerance: int,
) -> tuple[bool, list[CheckResult]]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    results: list[CheckResult] = []

    # 1) table existence
    existing = {r["name"] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    missing_tables = [t for t in TABLES if t not in existing]
    results.append(
        CheckResult(
            name="table_existence",
            passed=len(missing_tables) == 0,
            detail={"missing_tables": missing_tables},
        )
    )

    # 2) row counts and uniqueness
    row_counts: dict[str, int] = {}
    dup_counts: dict[str, int] = {}
    for t in TABLES:
        row_counts[t] = cur.execute(f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
        dup_counts[t] = cur.execute(
            f"""
            SELECT COUNT(*) c FROM (
                SELECT stock_code, report_period, COUNT(*) k
                FROM {t}
                GROUP BY stock_code, report_period
                HAVING k > 1
            )
            """
        ).fetchone()["c"]

    row_values = list(row_counts.values())
    rows_consistent = len(set(row_values)) == 1 and all(v > 0 for v in row_values)
    results.append(CheckResult("row_count_consistency", rows_consistent, {"row_counts": row_counts}))
    results.append(CheckResult("unique_key_check", all(v == 0 for v in dup_counts.values()), {"dup_counts": dup_counts}))

    # 3) format checks
    bad_code_counts: dict[str, int] = {}
    bad_period_counts: dict[str, int] = {}
    for t in TABLES:
        bad_code_counts[t] = cur.execute(
            f"""
            SELECT COUNT(*) c
            FROM {t}
            WHERE stock_code IS NULL
               OR stock_code = ''
               OR stock_code NOT GLOB '[0-9][0-9][0-9][0-9][0-9][0-9]'
            """
        ).fetchone()["c"]
        bad_period_counts[t] = cur.execute(
            f"""
            SELECT COUNT(*) c
            FROM {t}
            WHERE report_period IS NULL
               OR NOT (
                   report_period GLOB '20??FY'
                OR report_period GLOB '20??Q1'
                OR report_period GLOB '20??HY'
                OR report_period GLOB '20??Q3'
               )
            """
        ).fetchone()["c"]

    results.append(CheckResult("stock_code_format", all(v == 0 for v in bad_code_counts.values()), {"bad_code_counts": bad_code_counts}))
    results.append(CheckResult("report_period_format", all(v == 0 for v in bad_period_counts.values()), {"bad_period_counts": bad_period_counts}))

    # 4) etl version and source path
    etl_missing: dict[str, int] = {}
    etl_mismatch: dict[str, int] = {}
    source_missing: dict[str, int] = {}
    for t in TABLES:
        etl_missing[t] = cur.execute(
            f"SELECT COUNT(*) c FROM {t} WHERE etl_version IS NULL OR TRIM(etl_version)=''"
        ).fetchone()["c"]
        source_missing[t] = cur.execute(
            f"SELECT COUNT(*) c FROM {t} WHERE source_report_path IS NULL OR TRIM(source_report_path)=''"
        ).fetchone()["c"]
        if expected_etl_version:
            etl_mismatch[t] = cur.execute(
                f"SELECT COUNT(*) c FROM {t} WHERE etl_version IS NOT NULL AND TRIM(etl_version)<>?",
                (expected_etl_version,),
            ).fetchone()["c"]
        else:
            etl_mismatch[t] = 0

    etl_ok = all(v == 0 for v in etl_missing.values()) and all(v == 0 for v in etl_mismatch.values())
    results.append(
        CheckResult(
            "etl_version_check",
            etl_ok,
            {"expected": expected_etl_version, "etl_missing": etl_missing, "etl_mismatch": etl_mismatch},
        )
    )
    results.append(CheckResult("source_path_check", all(v == 0 for v in source_missing.values()), {"source_missing": source_missing}))

    # 5) cross-table key set consistency
    keysets: dict[str, set[tuple[str, str]]] = {}
    for t in TABLES:
        keysets[t] = {(r["stock_code"], r["report_period"]) for r in cur.execute(f"SELECT stock_code, report_period FROM {t}").fetchall()}
    income_keys = keysets["income_sheet"]
    key_missing_vs_income = {t: len(income_keys - keysets[t]) for t in TABLES}
    key_extra_vs_income = {t: len(keysets[t] - income_keys) for t in TABLES}
    keys_ok = all(v == 0 for v in key_missing_vs_income.values()) and all(v == 0 for v in key_extra_vs_income.values())
    results.append(
        CheckResult(
            "cross_table_key_consistency",
            keys_ok,
            {"missing_vs_income": key_missing_vs_income, "extra_vs_income": key_extra_vs_income},
        )
    )

    # 6) cross-table value consistency (income vs core_perf)
    joined = cur.execute(
        """
        SELECT i.stock_code, i.report_period,
               i.total_operating_revenue rev_i,
               c.total_operating_revenue rev_c,
               i.net_profit np_i,
               c.net_profit_10k_yuan np_c
        FROM income_sheet i
        JOIN core_performance_indicators_sheet c
          ON i.stock_code = c.stock_code
         AND i.report_period = c.report_period
        """
    ).fetchall()
    revenue_mismatch = 0
    net_profit_mismatch = 0
    for r in joined:
        if r["rev_i"] is not None and r["rev_c"] is not None and abs(float(r["rev_i"]) - float(r["rev_c"])) > 1e-6:
            revenue_mismatch += 1
        if r["np_i"] is not None and r["np_c"] is not None and abs(float(r["np_i"]) - float(r["np_c"])) > 1e-6:
            net_profit_mismatch += 1
    results.append(
        CheckResult(
            "cross_table_value_consistency",
            revenue_mismatch == 0 and net_profit_mismatch == 0,
            {
                "joined_rows": len(joined),
                "revenue_mismatch": revenue_mismatch,
                "net_profit_mismatch": net_profit_mismatch,
            },
        )
    )

    # 7) outlier checks
    eps_outlier = cur.execute(
        "SELECT COUNT(*) c FROM core_performance_indicators_sheet WHERE eps IS NOT NULL AND ABS(eps) > 100"
    ).fetchone()["c"]
    alr_outlier = cur.execute(
        "SELECT COUNT(*) c FROM balance_sheet WHERE asset_liability_ratio IS NOT NULL AND (asset_liability_ratio < 0 OR asset_liability_ratio > 100)"
    ).fetchone()["c"]
    rev_tiny = cur.execute(
        "SELECT COUNT(*) c FROM income_sheet WHERE total_operating_revenue IS NOT NULL AND total_operating_revenue > 0 AND total_operating_revenue < 100"
    ).fetchone()["c"]
    outlier_ok = eps_outlier == 0 and alr_outlier == 0 and rev_tiny == 0
    results.append(
        CheckResult(
            "basic_outlier_check",
            outlier_ok,
            {"eps_abs_gt_100": eps_outlier, "asset_liability_ratio_out_of_range": alr_outlier, "revenue_lt_100w": rev_tiny},
        )
    )

    # 8) yoy reasonableness
    yoy_extreme = {}
    for f in ("operating_revenue_yoy_growth", "net_profit_yoy_growth"):
        yoy_extreme[f] = cur.execute(
            f"SELECT COUNT(*) c FROM income_sheet WHERE {f} IS NOT NULL AND ABS({f}) > ?",
            (yoy_threshold,),
        ).fetchone()["c"]
    yoy_ok = all(v <= 5 for v in yoy_extreme.values())
    results.append(
        CheckResult(
            "yoy_reasonableness",
            yoy_ok,
            {"threshold": yoy_threshold, "extreme_counts": yoy_extreme, "max_allowed_each": 5},
        )
    )

    # 9) tiny profit with very large revenue
    tiny_profit_large_revenue = cur.execute(
        """
        SELECT COUNT(*) c
        FROM income_sheet
        WHERE total_operating_revenue > 500000
          AND net_profit IS NOT NULL
          AND ABS(net_profit) < 100
        """
    ).fetchone()["c"]
    tiny_profit_ok = tiny_profit_large_revenue <= tiny_profit_tolerance
    results.append(
        CheckResult(
            "tiny_profit_with_large_revenue",
            tiny_profit_ok,
            {
                "count": tiny_profit_large_revenue,
                "max_allowed": tiny_profit_tolerance,
            },
        )
    )

    # 10) company coverage vs attachment1
    if attachment1_path and attachment1_path.exists():
        src_codes = load_attachment1_stock_codes(attachment1_path)
        db_codes_raw = {r["stock_code"] for r in cur.execute("SELECT DISTINCT stock_code FROM income_sheet").fetchall()}
        db_codes_norm = {normalize_stock_code(x) for x in db_codes_raw if normalize_stock_code(x)}
        src_codes_norm = {normalize_stock_code(x) for x in src_codes if normalize_stock_code(x)}
        missing = sorted(list(src_codes_norm - db_codes_norm))
        extra = sorted(list(db_codes_norm - src_codes_norm))
        results.append(
            CheckResult(
                "company_coverage_vs_attachment1",
                len(missing) == 0 and len(extra) == 0,
                {
                    "attachment1_count": len(src_codes_norm),
                    "db_count": len(db_codes_norm),
                    "missing_codes": missing[:30],
                    "extra_codes": extra[:30],
                },
            )
        )
    else:
        results.append(
            CheckResult(
                "company_coverage_vs_attachment1",
                False,
                {"error": "Attachment1 workbook not found. Please pass --attachment1-path."},
            )
        )

    conn.close()
    passed = all(item.passed for item in results)
    return passed, results


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate task1 full database and output PASS/FAIL.")
    parser.add_argument(
        "--project-root",
        default=str(Path(__file__).resolve().parents[1]),
        help="Project root path.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Path to financial_report_full.sqlite. If omitted, auto-discover.",
    )
    parser.add_argument(
        "--attachment1-path",
        default=None,
        help="Path to 附件1 workbook. If omitted, auto-discover under 全部数据/正式数据.",
    )
    parser.add_argument(
        "--expected-etl-version",
        default="v2.0",
        help="Expected etl_version value. Use empty string to skip strict value check.",
    )
    parser.add_argument(
        "--yoy-threshold",
        type=float,
        default=300.0,
        help="Absolute threshold for YoY extreme value count.",
    )
    parser.add_argument(
        "--tiny-profit-tolerance",
        type=int,
        default=2,
        help="Max allowed rows where revenue>500000 and abs(net_profit)<100.",
    )
    parser.add_argument(
        "--output-json",
        default=None,
        help="Optional output JSON path. Default: artifacts/task1_validation_report.json",
    )
    args = parser.parse_args()

    project_root = Path(args.project_root).resolve()
    db_path = find_db_path(project_root, args.db_path)
    attachment1_path = find_attachment1_path(project_root, args.attachment1_path)
    expected_etl_version = args.expected_etl_version.strip() or None

    passed, results = run_validation(
        db_path=db_path,
        attachment1_path=attachment1_path,
        expected_etl_version=expected_etl_version,
        yoy_threshold=args.yoy_threshold,
        tiny_profit_tolerance=args.tiny_profit_tolerance,
    )

    payload = {
        "pass": passed,
        "db_path": str(db_path),
        "attachment1_path": str(attachment1_path) if attachment1_path else None,
        "checks": [
            {"name": item.name, "passed": item.passed, "detail": item.detail}
            for item in results
        ],
    }

    output_path = Path(args.output_json) if args.output_json else project_root / "artifacts" / "task1_validation_report.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 72)
    print("TASK1 VALIDATION RESULT:", "PASS" if passed else "FAIL")
    print("DB:", db_path)
    print("REPORT:", output_path)
    print("=" * 72)
    for item in results:
        status = "PASS" if item.passed else "FAIL"
        print(f"[{status}] {item.name}")
        if not item.passed:
            print("  detail:", json.dumps(item.detail, ensure_ascii=False))
    print("=" * 72)

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
