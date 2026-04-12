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


@dataclass
class Task2Config:
    project_root: Path
    stock_info_path: Path
    schema_info_path: Path
    question_file_path: Path
    task1_root: Path
    task1_extracted_data_path: Path
    task1_field_meta_path: Path
    task1_db_config_path: Path
    task1_sqlite_path: Path
    task1_sql_dump_path: Path
    result_dir: Path = field(default_factory=lambda: Path("result"))
    export_path: Path = field(default_factory=lambda: Path("result_2.xlsx"))
    mock_db_path: Path = field(default_factory=lambda: Path("artifacts") / "task2_mock.sqlite")
    imported_db_path: Path = field(default_factory=lambda: Path("artifacts") / "task1_imported.sqlite")
    imported_sql_dump_path: Path = field(default_factory=lambda: Path("artifacts") / "task1_imported.sql")
    example_library_path: Path = field(default_factory=lambda: Path("examples") / "task2_examples.json")
    available_years: tuple[int, int] = (2023, 2025)

    @classmethod
    def autodetect(cls, project_root: str | Path) -> "Task2Config":
        root = Path(project_root)
        data_dir = _first_existing_path(
            [
                root / "\u5168\u90e8\u6570\u636e" / "\u6b63\u5f0f\u6570\u636e",
                root / "\u793a\u4f8b\u6570\u636e",
            ]
        )
        task1_root = _first_existing_path(
            [
                root / "\u4efb\u52a11\u6210\u679c\u5168\u91cf",
                root / "\u4efb\u52a11\u6210\u679c",
            ]
        )

        task1_sqlite_path = _first_existing_path(
            [
                task1_root / "data" / "financial_report_full.sqlite",
                task1_root / "data" / "financial_report.sqlite",
            ]
        )
        task1_sql_dump_path = _first_existing_path(
            [
                task1_root / "data" / "financial_report_full.sql",
                task1_root / "data" / "financial_report.sql",
            ]
        )
        task1_field_meta_path = _first_existing_path(
            [
                task1_root / "data" / "field_meta.json",
                task1_root / "config" / "field_meta.json",
            ]
        )
        task1_db_config_path = _first_existing_path(
            [
                task1_root / "db_config.py",
                task1_root / "config" / "db_config.py",
            ]
        )

        return cls(
            project_root=root,
            stock_info_path=_find_attachment_file(data_dir, 1),
            schema_info_path=_find_attachment_file(data_dir, 3),
            question_file_path=_find_attachment_file(data_dir, 4),
            task1_root=task1_root,
            task1_extracted_data_path=task1_root / "data" / "processed" / "extracted_data.json",
            task1_field_meta_path=task1_field_meta_path,
            task1_db_config_path=task1_db_config_path,
            task1_sqlite_path=task1_sqlite_path,
            task1_sql_dump_path=task1_sql_dump_path,
            result_dir=root / "result",
            export_path=root / "result_2.xlsx",
            mock_db_path=root / "artifacts" / "task2_mock.sqlite",
            imported_db_path=root / "artifacts" / "task1_imported.sqlite",
            imported_sql_dump_path=root / "artifacts" / "task1_imported.sql",
            example_library_path=root / "examples" / "task2_examples.json",
            available_years=(2022, 2025),
        )
