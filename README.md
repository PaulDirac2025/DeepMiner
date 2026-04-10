# DeepMiner - 上市公司财报智能问数助手

DeepMiner 是一个上市公司财报智能问答平台，用户输入自然语言问题，系统自动解析问题意图，从数据库和研报库中检索答案，生成文字回答、数据图表和引用来源。

## 项目概述

本项目包含两个主要部分：

| 目录 | 说明 |
|------|------|
| `frontend/` | React + Vite 前端可视化界面 |
| `frontend_mock/` | 前端开发所需的 Mock 数据和示例图表 |

## 功能特性

### 核心功能

- **智能问答解析**：自动识别用户问题类型（结构化查询、研报检索、归因分析）
- **多轮对话支持**：支持连续追问，保留上下文关联
- **数据可视化**：自动生成趋势图、柱状图、组合图等图表
- **参考文献引用**：展示研报来源，支持点击查看详情

### 问题类型

| 类型 | 标识 | 说明 |
|------|------|------|
| 结构化查询 | `structured` | 从数据库提取财务数据，生成趋势图表 |
| 多意图查询 | `multi_intent` | 同时查询多个指标，生成组合图表 |
| 研报检索 | `research_lookup` | 从行业研报中检索相关信息 |
| 归因分析 | `attribution` | 分析指标变化的原因和贡献因素 |

## 技术栈

### 前端

- **框架**：React 18 + Vite 8
- **样式**：Tailwind CSS 4
- **图标**：Lucide React
- **Markdown**：react-markdown
- **工具库**：clsx + tailwind-merge

### 后端数据格式

- **主数据文件**：`result_3.xlsx`（所有问题的回答数据）
- **Mock 数据**：`frontend_mock/mock_data.json`
- **图表图片**：`result/*.jpg`（后端自动生成）

## 快速开始

### 前端开发

```bash
cd frontend
npm install
npm run dev
```

访问 http://localhost:5173/

### Mock 数据结构

```json
{
  "conversations": [
    {
      "question_id": "B2001",
      "question_type": "multi_intent",
      "sql": "SELECT ...",
      "turns": [
        {
          "turn_index": 1,
          "question": "用户问题",
          "answer": {
            "content": "助手回答（Markdown格式）",
            "image": "./result/xxx.jpg",
            "references": [
              {
                "paper_name": "研报名称",
                "title": "标题",
                "paper_path": "PDF路径",
                "text": "引用内容"
              }
            ]
          }
        }
      ]
    }
  ]
}
```

## 目录结构

```
DeepMiner/
├── frontend/                    # 前端项目
│   ├── src/
│   │   ├── components/          # React 组件
│   │   │   ├── Sidebar.jsx      # 左侧问题列表
│   │   │   ├── ChatArea.jsx     # 主对话区域
│   │   │   ├── Message.jsx      # 消息组件
│   │   │   ├── ImageGallery.jsx # 图片画廊
│   │   │   ├── ReferenceCard.jsx# 参考文献卡片
│   │   │   ├── SQLPanel.jsx     # SQL折叠面板
│   │   │   └── QuestionTypeBadge.jsx # 问题类型标签
│   │   ├── mock_data/           # Mock数据
│   │   │   ├── mock_data.json  # 对话数据
│   │   │   └── images/          # 图表图片
│   │   ├── utils/
│   │   │   └── cn.js            # Tailwind类名合并
│   │   ├── App.jsx              # 主应用
│   │   └── index.css            # 全局样式
│   ├── public/
│   └── package.json
├── frontend_mock/              # 前端开发素材包
│   ├── mock_data.json          # Mock数据
│   └── images/                  # 示例图表
├── result_3.xlsx               # 后端输出数据
└── result/                     # 后端生成的图表
```

## 接口数据结构

### Answer 对象字段说明

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `content` | string | ✅ | 回答正文（Markdown格式） |
| `image` | string \| string[] | 可选 | 图表路径，多意图查询可能为数组 |
| `references` | array | 可选 | 参考文献列表 |

### Reference 对象字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `paper_name` | string | 研报完整标题 |
| `title` | string | 匹配段落标题 |
| `paper_path` | string | PDF文件路径 |
| `text` | string | 引用具体内容 |
| `paper_image` | string | 研报中的图表描述 |

## 组件说明

### Sidebar - 问题列表侧边栏

- 展示所有问题ID和问题摘要
- 显示每轮对话的轮数
- 点击切换当前对话

### ChatArea - 主对话区域

- 按顺序展示多轮对话（Q→A）
- 显示问题类型标签
- 底部展示SQL面板

### Message - 消息组件

- 用户消息：蓝色背景，右对齐
- 助手消息：白色背景，左对齐
- 支持Markdown渲染
- 集成图片画廊和参考文献卡片

### ImageGallery - 图片画廊

- 支持单图和多图展示
- 点击放大（Lightbox）
- 键盘导航（←→切换，Esc关闭）

### ReferenceCard - 参考文献卡片

- 展示研报名称和标题
- 显示引用内容摘要
- 提供来源路径信息

### SQLPanel - SQL折叠面板

- 可展开/收起
- 语法高亮（绿色文字）
- 无SQL时显示"—"

### QuestionTypeBadge - 问题类型标签

| 类型 | 颜色 |
|------|------|
| structured | 蓝色 |
| multi_intent | 紫色 |
| research_lookup | 绿色 |
| attribution | 橙色 |

## 开发指南

### 添加新的问题类型

在 `QuestionTypeBadge.jsx` 中添加新的类型配置：

```jsx
const typeConfig = {
  // ... existing types
  new_type: { label: '新类型', color: 'bg-pink-100 text-pink-800' }
};
```

### 自定义Markdown渲染

在 `Message.jsx` 的 ReactMarkdown 组件中扩展：

```jsx
<ReactMarkdown
  components={{
    p: ({ children }) => <p className="mb-2">{children}</p>,
    // 添加更多自定义渲染
  }}
>
  {content}
</ReactMarkdown>
```

## 后续扩展建议

- [ ] 添加实时问答功能（对接后端API）
- [ ] 实现 Trace 推理过程面板
- [ ] 添加 PDF/图片导出功能
- [ ] 支持暗色模式
- [ ] 添加搜索和筛选功能

## 许可证

MIT License
