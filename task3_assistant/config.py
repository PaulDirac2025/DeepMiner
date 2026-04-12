from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


def _first_existing_path(candidates: list[Path]) -> Path:
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


def _find_attachment_file(data_dir: Path, attachment_no: int) -> Path:
    prefix = f"\u9644\u4ef6{attachment_no}"
    candidates = sorted(
        path
        for path in data_dir.iterdir()
        if path.is_file() and not path.name.startswith("~$") and path.name.startswith(prefix) and path.suffix.lower() == ".xlsx"
    )
    if candidates:
        return candidates[0]
    return data_dir / f"{prefix}.xlsx"


def _find_attachment_dir(data_dir: Path, attachment_no: int) -> Path:
    prefix = f"\u9644\u4ef6{attachment_no}"
    candidates = sorted(path for path in data_dir.iterdir() if path.is_dir() and path.name.startswith(prefix))
    if candidates:
        return candidates[0]
    return data_dir / prefix


def _find_child_by_keyword(directory: Path, keyword: str, expect_dir: bool) -> Path:
    keyword_lower = keyword.lower()
    candidates = sorted(
        path
        for path in directory.iterdir()
        if ((path.is_dir() if expect_dir else path.is_file()) and keyword_lower in path.name.lower())
    )
    if candidates:
        return candidates[0]
    return directory / keyword


@dataclass
class Task3Config:
    project_root: Path
    question_file_path: Path
    stock_report_meta_path: Path
    industry_report_meta_path: Path
    stock_report_dir: Path
    industry_report_dir: Path
    result_dir: Path = field(default_factory=lambda: Path("result"))
    export_path: Path = field(default_factory=lambda: Path("result_3.xlsx"))
    trace_dir: Path = field(default_factory=lambda: Path("artifacts") / "task3_traces")

    @classmethod
    def autodetect(cls, project_root: str | Path) -> "Task3Config":
        root = Path(project_root)
        data_dir = _first_existing_path(
            [
                root / "\u5168\u90e8\u6570\u636e" / "\u6b63\u5f0f\u6570\u636e",
                root / "\u793a\u4f8b\u6570\u636e",
            ]
        )
        research_dir = _find_attachment_dir(data_dir, 5)

        # Use escaped keywords to avoid encoding issues in source files.
        stock_meta_keyword = "\u4e2a\u80a1_\u7814\u62a5\u4fe1\u606f"
        industry_meta_keyword = "\u884c\u4e1a_\u7814\u62a5\u4fe1\u606f"
        stock_dir_keyword = "\u4e2a\u80a1\u7814\u62a5"
        industry_dir_keyword = "\u884c\u4e1a\u7814\u62a5"

        return cls(
            project_root=root,
            question_file_path=_find_attachment_file(data_dir, 6),
            stock_report_meta_path=_find_child_by_keyword(research_dir, stock_meta_keyword, expect_dir=False),
            industry_report_meta_path=_find_child_by_keyword(research_dir, industry_meta_keyword, expect_dir=False),
            stock_report_dir=_find_child_by_keyword(research_dir, stock_dir_keyword, expect_dir=True),
            industry_report_dir=_find_child_by_keyword(research_dir, industry_dir_keyword, expect_dir=True),
            result_dir=root / "result",
            export_path=root / "result_3.xlsx",
            trace_dir=root / "artifacts" / "task3_traces",
        )
