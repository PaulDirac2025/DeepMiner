# 上市公司财报"智能问数"助手

## 项目简介

本项目是B类赛题 — 上市公司财报"智能问数"助手的完整实现，包含三个任务：

- **任务一**：数据层构建（PDF解析、数据清洗、数据库构建）
- **任务二**：结构化问答引擎（Text2SQL、图表渲染、多轮对话）
- **任务三**：增强检索与归因分析（研报检索、归因推理、高级可视化）

## 目录结构

```
2026B/
├── task2_assistant/          # 任务二核心代码
│   ├── assistant.py          # 主入口
│   ├── parser.py             # 问题解析
│   ├── sql_builder.py        # SQL生成
│   ├── charts.py             # 图表渲染
│   └── ...
├── task3_assistant/          # 任务三核心代码
│   ├── assistant.py          # 主入口
│   ├── report_index.py       # 研报检索引擎
│   ├── planner.py            # 多意图规划
│   └── ...
├── 任务1成果/                 # 任务一交付成果
│   ├── data/                 # 数据库文件
│   │   └── financial_report.sqlite
│   └── config/               # 配置文件
├── 示例数据/                  # 赛题提供的数据
│   ├── 附件1：中药上市公司基本信息.xlsx
│   ├── 附件4：问题汇总.xlsx   # 任务二问题
│   ├── 附件6：问题汇总.xlsx   # 任务三问题
│   └── 附件5：研报数据/       # 研报PDF
├── scripts/                   # 运行脚本
│   ├── run_task2_demo.py     # 任务二演示
│   ├── run_task3_demo.py     # 任务三演示
│   └── ...
├── docs/                      # 文档
├── examples/                  # 示例配置
├── frontend/public/mock_data/  # 前端Mock数据
├── result_2.xlsx             # 任务二输出结果
├── result_3.xlsx             # 任务三输出结果
├── 使用手册.md                # 完整使用手册
└── 前端对接需求说明.md         # 前端对接文档
```

## 快速开始

### 1. 环境准备

```bash
# 创建虚拟环境
python -m venv .venv
.\.venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 2. 运行任务二

```bash
python scripts/run_task2_demo.py
```

### 3. 运行任务三

```bash
python task3_export_run.py
```

## 详细文档

请参阅 [使用手册.md](使用手册.md) 获取完整的安装、配置和使用说明。

## 依赖说明

- Python 3.10+
- SQLite3
- openpyxl
- matplotlib
- sentence-transformers (任务三)
- httpx (LLM调用)

## 注意事项

1. 任务三需要下载 Sentence-BERT 模型（首次运行自动下载）
2. LLM功能需要配置API Key（见 `task3_export_run.py`）
3. 数据库路径使用相对路径，可在其他电脑复现
