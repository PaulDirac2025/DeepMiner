# 上市公司财报智能问数助手 - 前端项目

本目录包含 DeepMiner 项目的前端可视化界面，采用 React + Vite + Tailwind CSS 技术栈开发。

## 项目介绍

这是一个面向上市公司财报的智能问答平台前端，用户可以通过自然语言提问，系统自动从数据库和研报库中检索答案，并以图表、卡片等形式展示结果。

## 技术栈

| 技术 | 版本 | 说明 |
|------|------|------|
| React | 18.x | UI 框架 |
| Vite | 8.x | 构建工具 |
| Tailwind CSS | 4.x | 原子化 CSS |
| Lucide React | latest | 图标库 |
| react-markdown | latest | Markdown 渲染 |
| clsx | latest | 条件类名 |
| tailwind-merge | latest | Tailwind 类名合并 |

## 快速开始

### 环境要求

- Node.js >= 16.x
- npm >= 8.x

### 安装依赖

```bash
npm install
```

### 启动开发服务器

```bash
npm run dev
```

访问 http://localhost:5173/

### 构建生产版本

```bash
npm run build
```

### 预览生产版本

```bash
npm run preview
```

## 项目结构

```
frontend/
├── src/
│   ├── components/          # React 组件目录
│   │   ├── Sidebar.jsx     # 左侧问题列表侧边栏
│   │   ├── ChatArea.jsx    # 主对话区域容器
│   │   ├── Message.jsx     # 消息组件（用户/助手）
│   │   ├── ImageGallery.jsx # 图片画廊组件
│   │   ├── ReferenceCard.jsx # 参考文献卡片组件
│   │   ├── SQLPanel.jsx    # SQL 折叠面板组件
│   │   └── QuestionTypeBadge.jsx # 问题类型标签组件
│   ├── mock_data/           # Mock 数据目录
│   │   ├── mock_data.json  # 对话 Mock 数据
│   │   └── images/         # 图表图片资源
│   ├── utils/              # 工具函数
│   │   └── cn.js           # 类名合并工具
│   ├── App.jsx             # 主应用组件
│   └── index.css           # 全局样式（Tailwind）
├── public/                 # 静态资源目录
├── index.html              # HTML 入口
├── package.json            # 项目配置
├── vite.config.js          # Vite 配置
├── tailwind.config.js      # Tailwind 配置
└── postcss.config.js       # PostCSS 配置
```

## 核心组件

### 1. Sidebar - 问题列表侧边栏

**功能**：展示所有问题 ID 和问题摘要，支持点击切换对话

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `conversations` | array | 对话列表数据 |
| `selectedId` | string | 当前选中的问题 ID |
| `onSelect` | function | 选择问题时的回调函数 |

**特性**：
- 显示问题 ID（如 B2001）
- 截断显示问题摘要（最多50字符）
- 显示每轮对话的轮数
- 选中状态高亮显示

### 2. ChatArea - 主对话区域

**功能**：展示当前选中对话的所有消息

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `conversation` | object | 当前对话对象 |

**特性**：
- 显示问题 ID 和类型标签
- 按顺序展示每一轮对话
- 底部展示 SQL 折叠面板

### 3. Message - 消息组件

**功能**：渲染单条消息（用户消息或助手消息）

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `role` | string | 角色：`user` 或 `assistant` |
| `content` | string | 消息内容（Markdown 格式） |
| `image` | string\|array | 图表路径 |
| `references` | array | 参考文献列表 |

**特性**：
- 用户消息：蓝色背景，右对齐
- 助手消息：白色背景，左对齐
- 支持 Markdown 渲染（段落、列表、加粗）
- 自动渲染图片和参考文献

### 4. ImageGallery - 图片画廊

**功能**：展示图表图片，支持点击放大

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `images` | string\|array | 图片路径或路径数组 |

**特性**：
- 支持单图和多图展示
- 点击图片打开 Lightbox 全屏预览
- 支持键盘导航（← → 切换，Esc 关闭）
- 多图时显示当前索引（1/3）

### 5. ReferenceCard - 参考文献卡片

**功能**：展示研报来源信息

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `reference` | object | 参考文献对象 |

**引用对象结构**：
```javascript
{
  paper_name: "研报完整标题",
  title: "匹配段落标题",
  paper_path: "PDF 文件路径",
  text: "引用具体内容",
  paper_image: "图表描述"
}
```

### 6. SQLPanel - SQL 折叠面板

**功能**：展示 SQL 查询语句，支持展开/收起

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `sql` | string\|null | SQL 语句 |

**特性**：
- 默认收起状态
- 点击展开显示完整 SQL
- 深色背景 + 绿色高亮文字
- 无 SQL 时显示 "—"

### 7. QuestionTypeBadge - 问题类型标签

**功能**：显示问题类型标签

**Props**：
| 属性 | 类型 | 说明 |
|------|------|------|
| `type` | string | 问题类型标识 |

**类型与颜色**：
| 类型 | 标签 | 颜色 |
|------|------|------|
| `structured` | 结构化查询 | 蓝色 |
| `multi_intent` | 多意图查询 | 紫色 |
| `research_lookup` | 研报检索 | 绿色 |
| `attribution` | 归因分析 | 橙色 |
| `attribution_enhanced` | 归因分析(增强) | 橙色 |
| `unknown` | 未知类型 | 灰色 |

## Mock 数据

### 数据位置

Mock 数据位于 `src/mock_data/mock_data.json`

### 数据结构

```javascript
{
  conversations: [
    {
      question_id: "B2001",           // 问题 ID
      question_type: "multi_intent",  // 问题类型
      sql: "SELECT ...",              // SQL 语句（可能为 null）
      turns: [                        // 对话轮次
        {
          turn_index: 1,             // 轮次索引
          question: "用户问题",        // 用户提问
          answer: {                   // 助手回答
            content: "回答内容",      // Markdown 文本
            image: "./result/xxx.jpg", // 图片路径
            references: []           // 参考文献列表
          }
        }
      ]
    }
  ]
}
```

### 示例问题

| ID | 类型 | 说明 |
|----|------|------|
| B2001 | multi_intent | 多意图查询：查询利润最高的 TOP10 企业及年同比 |
| B2002 | research_lookup | 研报检索：查询国家医保目录新增中药产品 |
| B2003 | structured | 结构化查询：华润三九近三年主营业务收入趋势 |

## 样式说明

### Tailwind CSS

本项目使用 Tailwind CSS 4，通过 `@import "tailwindcss"` 导入。

### 条件类名

使用 `clsx` 和 `tailwind-merge` 合并类名：

```javascript
import { cn } from './utils/cn';

cn('px-2 py-1', isActive && 'bg-blue-600 text-white');
```

### 全屏布局

使用 `h-screen flex` 实现全屏左右布局：
- 左侧固定宽度 320px（问题列表）
- 右侧自适应（对话区域）

## 扩展指南

### 添加新组件

1. 在 `src/components/` 目录下创建新组件
2. 组件使用函数式组件 + React hooks
3. 样式使用 Tailwind CSS 类名
4. 在需要的地方 import 并使用

### 修改问题类型

编辑 `src/components/QuestionTypeBadge.jsx` 中的 `typeConfig` 对象：

```javascript
const typeConfig = {
  structured: { label: '结构化查询', color: 'bg-blue-100 text-blue-800' },
  // 添加新类型...
};
```

### 自定义 Markdown 渲染

编辑 `src/components/Message.jsx` 中的 ReactMarkdown `components` 属性：

```javascript
<ReactMarkdown
  components={{
    p: ({ children }) => <p className="mb-2">{children}</p>,
    ul: ({ children }) => <ul className="list-disc list-inside">{children}</ul>,
    // 添加更多自定义渲染规则...
  }}
>
  {content}
</ReactMarkdown>
```

## 常见问题

### Q: 图片无法显示？

检查 `src/mock_data/images/` 目录是否存在且包含图片文件，以及 `ImageGallery.jsx` 中的路径映射是否正确。

### Q: Tailwind 样式不生效？

确保 `postcss.config.js` 配置正确使用 `@tailwindcss/postcss`。

### Q: 如何添加新的对话数据？

将新对话添加到 `src/mock_data/mock_data.json` 的 `conversations` 数组中。

## 后续优化方向

- [ ] 接入真实后端 API，实现实时问答
- [ ] 添加用户认证和会话管理
- [ ] 实现 Trace 推理过程展示面板
- [ ] 支持 PDF 和图片导出功能
- [ ] 添加暗色模式主题切换
- [ ] 实现搜索和筛选功能
- [ ] 添加移动端适配
- [ ] 集成 ECharts 实现动态图表

## 许可证

MIT License
