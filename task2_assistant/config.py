from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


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
        data_dir = root / "示例数据"
        task1_root = root / "任务1成果"
        return cls(
            project_root=root,
            stock_info_path=data_dir / "附件1：中药上市公司基本信息（截至到2025年12月22日）.xlsx",
            schema_info_path=data_dir / "附件3：数据库-表名及字段说明.xlsx",
            question_file_path=data_dir / "附件4：问题汇总.xlsx",
            task1_root=task1_root,
            task1_extracted_data_path=task1_root / "data" / "processed" / "extracted_data.json",
            task1_field_meta_path=task1_root / "config" / "field_meta.json",
            task1_db_config_path=task1_root / "config" / "db_config.py",
            task1_sqlite_path=task1_root / "data" / "financial_report.sqlite",
            task1_sql_dump_path=task1_root / "data" / "financial_report.sql",
            result_dir=root / "result",
            export_path=root / "result_2.xlsx",
            mock_db_path=root / "artifacts" / "task2_mock.sqlite",
            imported_db_path=root / "artifacts" / "task1_imported.sqlite",
            imported_sql_dump_path=root / "artifacts" / "task1_imported.sql",
            example_library_path=root / "examples" / "task2_examples.json",
        )
