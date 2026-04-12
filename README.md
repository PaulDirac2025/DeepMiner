# DeepMiner - 上市公司财报智能问数助手

> **赛题**: B类 — 上市公司财报"智能问数"助手 (2026B)
>
> **项目简介**: 面向中药上市公司的财务报告智能问答系统，支持自然语言查询、数据可视化、研报检索和归因分析
>
> **技术栈**: Python + FastAPI + React + SQLite/MySQL + LLM + Sentence-BERT

---

## 📋 目录

- [✨ 功能特性](#-功能特性)
- [🏗️ 系统架构](#️-系统架构)
- [📁 项目结构](#-项目结构)
- [🚀 快速开始](#-快速开始)
- [📦 三任务说明](#-三任务说明)
- [🔌 API 接口](#-api-接口)
- [🎨 前端界面](#-前端界面)
- [📚 文档索引](#-文档索引)
- [💾 提交物](#-提交物)
- [⚙️ 配置说明](#️-配置说明)
- [🔧 开发指南](#-开发指南)

---

## ✨ 功能特性

### 核心能力

| 功能 | 说明 |
|------|------|
| 🤖 **智能问答** | 自然语言问题解析，自动识别问题类型和意图 |
| 📊 **数据可视化** | 自动生成趋势图、柱状图、饼图、瀑布图、组合图 |
| 🔍 **研报检索** | BM25 + Sentence-BERT 混合检索，支持行业/个股研报 |
| 📈 **归因分析** | 多维度原因分析，量化各因素贡献度 |
| 💬 **多轮对话** | 支持连续追问，保留上下文关联 |
| 📝 **引用来源** | 展示研报出处，支持点击查看详情 |

### 问题类型支持

| 类型 | 标识 | 示例问题 |
|------|------|----------|
| 结构化查询 | `structured` | "云南白药2023年的净利润是多少？" |
| 多意图查询 | `multi_intent` | "2024年利润最高的top10企业是哪些？利润和销售额年同比是多少？" |
| 研报检索 | `research_lookup` | "国家医保目录新增的中药产品有哪些？" |
| 归因分析 | `attribution` | "为什么华润三九2024年净利润大幅增长？" |

---

## 🏗️ 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                     前端界面 (React)                         │
│              http://localhost:5173                           │
├─────────────────────────────────────────────────────────────┤
│                  后端 API 服务 (FastAPI)                     │
│              http://localhost:8000                           │
├───────────┬─────────────────────┬───────────────────────────┤
│ 任务一     │      任务二          │        任务三             │
│ 数据层构建 │   结构化问答引擎     │   增强检索与归因分析       │
│ ──────────│─────────────────────│───────────────────────────│
│ PDF解析   │ Text2SQL            │ 研报智能检索               │
│ 数据清洗   │ 图表渲染            │ 归因推理                   │
│ 数据库构建 │ 多轮对话            │ 高级可视化                 │
│ 质量审核   │ 结果导出            │ 多意图规划                 │
└───────────┴─────────────────────┴───────────────────────────┘
         ↓                    ↓                    ↓
   financial_report      result_2.xlsx        result_3.xlsx
      .sqlite              (Excel)               (Excel)
```

**依赖链**: 任务一 → 任务二 → 任务三（下游复用上游成果）

---

## 📁 项目结构

```
2026B/
│
├── 📂 task2_assistant/              # ★ 任务二：结构化问答引擎
│   ├── assistant.py                 # 主控制器：问题处理流水线
│   ├── parser.py                    # 自然语言解析器
│   ├── sql_builder.py               # SQL模板构建器
│   ├── sql_repair.py                # SQL修复引擎
│   ├── formatter.py                 # 结果格式化
│   ├── charts.py                    # 图表渲染器
│   ├── dialogue.py                  # 对话状态管理器
│   ├── database.py                  # 数据库执行器
│   ├── exporter.py                  # Excel导出器
│   └── ...                          # 其他模块
│
├── 📂 task3_assistant/              # ★ 任务三：增强检索与归因分析
│   ├── assistant.py                 # 主控制器：问题路由+归因推理
│   ├── planner.py                   # 多意图规划器
│   ├── report_index.py              # 研报索引引擎
│   ├── charts.py                    # 图表渲染器（瀑布/组合图）
│   └── ...                          # 其他模块
│
├── 📂 frontend/                     # ★ 前端可视化界面 (React + Vite)
│   ├── src/
│   │   ├── components/              # UI组件
│   │   │   ├── ChatArea.jsx         # 聊天区域
│   │   │   ├── Message.jsx          # 消息组件
│   │   │   ├── QuestionInput.jsx    # 输入框
│   │   │   ├── SQLPanel.jsx         # SQL面板
│   │   │   ├── ImageGallery.jsx     # 图片展示
│   │   │   └── ReferenceCard.jsx    # 引用卡片
│   │   ├── App.jsx                  # 主应用
│   │   └── main.jsx                 # 入口文件
│   ├── package.json
│   └── vite.config.js
│
├── 📂 任务1成果全量/                # ★ 任务一交付成果
│   ├── data/
│   │   ├── financial_report.sqlite  # SQLite数据库
│   │   └── financial_report.sql     # SQL dump文件
│   ├── field_meta.json             # 字段元数据
│   ├── db_config.py                 # 数据库配置
│   ├── 交付说明.md                   # 详细文档
│   └── 验收结果摘要.md               # 验收结果
│
├── 📂 全部数据/                      # 原始数据集
│   └── 正式数据/
│       ├── 附件1：中药上市公司基本信息.xlsx
│       └── 附件2：财务报告/           # PDF财报（深交所）
│
├── 📂 docs/                         # 项目文档
│   ├── B题-上市公司财报"智能问数"助手.pdf  # 赛题说明
│   ├── Text2SQL指导.pptx            # 技术指导
│   ├── MySQL接入与联调说明.md        # 数据库配置
│   ├── 并行云超算部署流程.md         # 部署指南
│   └── ...
│
├── 📂 scripts/                      # 运行脚本
│   ├── run_task2_demo.py            # 任务二演示
│   ├── run_task3_demo.py            # 任务三演示
│   ├── run_task2_regression.py      # 任务二回归测试
│   ├── run_task3_regression.py      # 任务三回归测试
│   ├── setup_mysql.py               # MySQL初始化
│   └── validate_task1_full.py       # 任务一验证
│
├── 📂 examples/                     # 示例数据
│   ├── task2_examples.json          # 任务二示例
│   ├── task3_examples.json          # 任务三示例
│   └── task3_hard_cases.json        # 困难案例
│
├── 📂 artifacts/                    # 运行时缓存
│   ├── runtime_conversations.json   # 对话记录
│   └── task3_chunks_cache.json      # 向量缓存
│
├── 📂 submission_no_paper_20260412/ # ★ 提交物（2026-04-12）
│   ├── 必交_任务二/result_2.xlsx
│   ├── 必交_任务三/result_3.xlsx
│   └── 建议附上_任务一成果/
│
├── 📂 DAIL-SQL/                     # 参考代码（DAIL-SQL框架）
│
├── 📄 backend_server.py             # 后端API服务器入口
├── 📄 requirements.txt              # Python依赖
├── 📄 .env.example                  # 环境变量模板
├── 📄 .env                          # 环境变量配置（含API密钥）
├── 📄 使用手册.md                    # 完整使用手册（详细版）
├── 📄 前端对接需求说明.md             # 前端开发指南
├── 📄 result_2.xlsx                 # 任务二输出结果
├── 📄 result_3.xlsx                 # 任务三输出结果
└── 📄 LICENSE                       # 许可证
```

---

## 🚀 快速开始

### 环境要求

- **Python**: 3.10+
- **Node.js**: 18+ （前端开发需要）
- **操作系统**: Windows 10+/Linux/macOS

### 1. 克隆项目

```bash
git clone <repository-url>
cd 2026B
```

### 2. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env，填入你的 API 密钥
# LLM_API_KEY=your_api_key_here
```

### 3. 安装后端依赖

```bash
# 创建虚拟环境（推荐）
python -m venv .venv

# 激活虚拟环境
# Windows:
.\.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 4. 启动服务

#### 方式一：分别启动后端和前端

**启动后端 API 服务**：
```bash
python backend_server.py
```
服务地址: http://localhost:8000
API文档: http://localhost:8000/docs

**启动前端界面**：
```bash
cd frontend
npm install
npm run dev
```
前端地址: http://localhost:5173

#### 方式二：仅运行任务脚本（无需前端）

```bash
# 运行任务二演示
python scripts/run_task2_demo.py

# 运行任务三演示
python scripts/run_task3_demo.py
```

---

## 📦 三任务说明

### 任务一：数据层构建 📊

**目标**: 从PDF财务报告中提取结构化数据，构建数据库

**输入**:
- 中药上市公司PDF年报/季报（深交所）
- 公司基本信息Excel

**输出**:
- `任务1成果全量/data/financial_report.sqlite` - SQLite数据库
- `任务1成果全量/data/financial_report.sql` - SQL dump文件
- 包含4张表：资产负债表、利润表现金流量表、股东权益变动表

**验证**:
```bash
python scripts/validate_task1_full.py
```

**详细文档**: [任务1成果全量/交付说明.md](任务1成果全量/交付说明.md)

---

### 任务二：结构化问答引擎 💬

**目标**: 将自然语言问题转换为SQL查询，返回数据图表

**核心能力**:
- 公司名称识别与标准化
- 财务指标提取（营收、利润、现金流等）
- 时间周期解析（年度、季度、同比等）
- SQL生成与执行
- 图表自动渲染（折线图、柱状图、饼图、表格）
- 多轮对话上下文管理

**运行示例**:
```bash
python scripts/run_task2_demo.py
```

**回归测试**:
```bash
python scripts/run_task2_regression.py
```

**输出文件**: `result_2.xlsx`

**核心代码**: [task2_assistant/](task2_assistant/)

---

### 任务三：增强检索与归因分析 🔍

**目标**: 研报智能检索 + 归因推理分析

**核心能力**:
- **研报检索**: BM25关键词 + Sentence-BERT语义检索
- **归因分析**: 假设驱动推理，多维度贡献度量化
- **高级可视化**: 瀑布图、组合图、归因贡献条形图
- **引用管理**: 研报来源追溯与展示

**运行示例**:
```bash
python task3_export_run.py
# 或
python scripts/run_task3_demo.py
```

**困难案例测试**:
```bash
python scripts/run_task3_hard_regression.py
```

**输出文件**: `result_3.xlsx`

**核心代码**: [task3_assistant/](task3_assistant/)

**注意**: 首次运行需下载Sentence-BERT模型（约400MB）

---

## 🔌 API 接口

后端基于 FastAPI 提供 RESTful API，启动后访问 http://localhost:8000/docs 查看交互式文档。

### 核心接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/chat` | 发送问题，获取回答 |
| GET | `/api/conversations` | 获取所有会话列表 |
| GET | `/api/conversations/{id}` | 获取指定会话详情 |
| DELETE | `/api/conversations/{id}` | 删除指定会话 |
| GET | `/api/images/{filename}` | 获取生成的图表图片 |

### 请求示例

```bash
curl -X POST "http://localhost:8000/api/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "question": "云南白药2023年的净利润是多少？",
    "conversation_id": null
  }'
```

### 响应格式

```json
{
  "answer": {
    "content": "云南白药2023年净利润为40.54亿元...",
    "image": "/api/images/chart_xxx.png",
    "sql": "SELECT ...",
    "question_type": "structured",
    "references": []
  },
  "conversation_id": "uuid-string"
}
```

---

## 🎨 前端界面

### 技术栈

- **框架**: React 18 + Vite 8
- **样式**: Tailwind CSS 4
- **图标**: Lucide React
- **Markdown**: react-markdown
- **工具库**: clsx + tailwind-merge

### 主要组件

| 组件 | 文件 | 功能 |
|------|------|------|
| ChatArea | [ChatArea.jsx](frontend/src/components/ChatArea.jsx) | 聊天主区域 |
| Message | [Message.jsx](frontend/src/components/Message.jsx) | 单条消息展示 |
| QuestionInput | [QuestionInput.jsx](frontend/src/components/QuestionInput.jsx) | 问题输入框 |
| SQLPanel | [SQLPanel.jsx](frontend/src/components/SQLPanel.jsx) | SQL语句展示 |
| ImageGallery | [ImageGallery.jsx](frontend/src/components/ImageGallery.jsx) | 图表图片展示 |
| ReferenceCard | [ReferenceCard.jsx](frontend/src/components/ReferenceCard.jsx) | 研报引用卡片 |
| Sidebar | [Sidebar.jsx](frontend/src/components/Sidebar.jsx) | 侧边栏导航 |

### 启动前端

```bash
cd frontend
npm install
npm run dev
```

访问: http://localhost:5173

### Mock 数据开发

前端可使用静态 Mock数据进行独立开发：

```bash
# Mock数据位置
frontend/public/mock_data/mock_data.json

# 包含3个完整对话示例，覆盖所有问题类型
```

详见: [前端对接需求说明.md](前端对接需求说明.md)

---

## 📚 文档索引

| 文档 | 路径 | 说明 |
|------|------|------|
| **完整使用手册** | [使用手册.md](使用手册.md) | ⭐ 最详细的操作指南，涵盖安装、配置、运行、调试 |
| **前端对接说明** | [前端对接需求说明.md](前端对接需求说明.md) | 前端开发同学必读，含Mock数据说明 |
| **任务一交付说明** | [任务1成果全量/交付说明.md](任务1成果全量/交付说明.md) | 数据库构建细节与验证结果 |
| **MySQL配置指南** | [docs/MySQL接入与联调说明.md](docs/MySQL接入与联调说明.md) | SQLite迁移到MySQL的步骤 |
| **部署指南** | [docs/并行云超算部署流程.md](docs/并行云超算部署流程.md) | 云平台部署说明 |
| **赛题原文** | [docs/B题-上市公司财报"智能问数"助手.pdf](docs/B题-上市公司财报"智能问数"助手.pdf) | 竞赛题目要求 |

---

## 💾 提交物

### 最新提交（2026-04-12）

位置: `submission_no_paper_20260412/`

| 文件 | 说明 |
|------|------|
| `必交_任务二/result_2.xlsx` | 任务二输出结果（结构化问答） |
| `必交_任务三/result_3.xlsx` | 任务三输出结果（检索+归因） |
| `建议附上_任务一成果/` | 任务一数据库及文档 |

### 根目录输出文件

- `result_2.xlsx` - 任务二最新结果
- `result_3.xlsx` - 任务三最新结果
- `submission_no_paper_20260412.zip` - 打包的提交文件

---

## ⚙️ 配置说明

### 环境变量 (.env)

```bash
# LLM 配置（必需）
LLM_BASE_URL=https://llmapi.paratera.com/v1
LLM_API_KEY=your_api_key_here
LLM_MODEL=GLM-4-Flash
LLM_TEMPERATURE=0.1
LLM_MAX_TOKENS=1024
LLM_TIMEOUT=30

# 数据库配置（可选，默认SQLite）
TASK_DB_MODE=sqlite
# TASK_DB_HOST=localhost
# TASK_DB_PORT=3306
# TASK_DB_USER=root
# TASK_DB_PASSWORD=
# TASK_DB_NAME=financial_report

# 性能调优
PRELOAD_TASK3_INDEX=1
# TASK3_DISABLE_EMBEDDING=1  # 可选：禁用嵌入模型加速启动
```

### 配置模板

查看 [.env.example](.env.example) 获取所有可用配置项。

---

## 🔧 开发指南

### 依赖安装

**Python后端**:
```bash
pip install -r requirements.txt
```

主要依赖:
- fastapi, uvicorn - Web框架
- openpyxl, pandas - 数据处理
- matplotlib - 图表渲染
- sentence-transformers - 句子嵌入（任务三）
- httpx - HTTP客户端
- pypdf - PDF处理

**Node.js前端**:
```bash
cd frontend
npm install
```

### 代码规范

- Python遵循PEP 8
- React使用函数式组件 + Hooks
- 使用ESLint进行代码检查

### 常用命令

```bash
# 任务二演示
python scripts/run_task2_demo.py

# 任务三演示
python task3_export_run.py

# 回归测试
python scripts/run_task2_regression.py
python scripts/run_task3_regression.py

# 任务一验证
python scripts/validate_task1_full.py

# 启动API服务
python backend_server.py

# 前端开发
cd frontend && npm run dev

# 前端构建
cd frontend && npm run build
```

---

## 📊 技术栈总览

| 层次 | 技术 | 用途 |
|------|------|------|
| **前端** | React 18 + Vite + Tailwind CSS | 用户界面 |
| **后端** | FastAPI + Uvicorn | API服务 |
| **数据库** | SQLite / MySQL | 财务数据存储 |
| **NLP** | 规则引擎 + LLM(GLM-4-Flash) | 问题理解与SQL生成 |
| **检索** | BM25 + Sentence-BERT | 研报混合检索 |
| **可视化** | Matplotlib | 图表渲染 |
| **导出** | openpyxl | Excel输出 |

---

## ⚠️ 注意事项

1. **API密钥安全**: `.env`文件包含敏感信息，切勿提交到Git仓库（已在`.gitignore`中排除）

2. **首次运行任务三**: 需要下载Sentence-BERT模型（约400MB），请确保网络畅通

3. **数据库路径**: 默认使用相对路径，建议在项目根目录运行脚本

4. **端口占用**:
   - 后端默认端口: 8000
   - 前端默认端口: 5173
   - 如有冲突可在配置文件中修改

5. **Python版本**: 要求3.10+，推荐使用虚拟环境

6. **LLM调用**: 需要有效的API密钥，配置在`.env`文件的`LLM_API_KEY`字段

---

## 📄 许可证

本项目采用 MIT 许可证 - 查看 [LICENSE](LICENSE) 文件了解详情

---

## 👥 团队与致谢

本项目为 **2026年泰迪杯数据挖掘挑战赛** B类赛题参赛作品。

**赛题名称**: 上市公司财报"智能问数"助手

**完成日期**: 2026年4月

---

## 📞 支持

如有问题，请参考以下资源：

1. 查看[使用手册.md](使用手册.md)获取详细操作指南
2. 访问API文档: http://localhost:8000/docs（启动后端后）
3. 查看任务特定的README:
   - [Backend_README.md](Backend_README.md) - 后端详细说明
   - [frontend/README.md](frontend/README.md) - 前端说明

---

> **最后更新**: 2026-04-12
>
> **文档版本**: v2.0
