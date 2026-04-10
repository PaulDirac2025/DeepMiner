# 给 A 同学的接口对齐清单

## 目标

任务二和任务三都依赖任务一输出的结构化数据库。为避免后续联调反复返工，下面这些内容需要先冻结。

## 必须提供的数据库表

- `core_performance_indicators_sheet`
- `balance_sheet`
- `income_sheet`
- `cash_flow_sheet`

以上四张表的字段名必须与附件3一致，不要自行改名。

## 必须统一的数据字段

### 1. 公司标识

- `stock_code`
  - 类型：`varchar(20)`
  - 要求：统一保留前导零，例如 `000999`
  - 禁止：把股票代码当整数存储，否则会变成 `999`
- `stock_abbr`
  - 类型：`varchar(50)`
  - 要求：统一使用附件1中的 A 股简称
  - 示例：`华润三九`、`金花股份`

### 2. 报告期

- `report_period`
  - 类型：`varchar(20)`
  - 建议统一编码：
    - 第一季度：`2025Q1`
    - 半年度：`2025H1`
    - 第三季度：`2025Q3`
    - 年度：`2025FY`
- `report_year`
  - 类型：`int`
  - 直接存年份，例如 `2025`

### 3. 唯一键与去重规则

- 每张表至少满足：`stock_code + report_period` 唯一
- 如果同一公司同一报告期同时存在“报告”和“报告摘要”
  - 只能保留一条最终入库记录
  - 需要明确优先规则，建议：
    - 优先正式报告
    - 正式报告缺失时再用报告摘要
- 如果一条记录来自摘要补全或修正，要能追踪来源

## 强制新增的辅助字段

以下字段不是赛题附件3硬性要求，但联调时强烈建议提供：

- `source_report_path`
  - 原始 PDF 路径
  - 用于任务三归因追溯
- `source_report_type`
  - 建议取值：`report` / `summary`
- `etl_version`
  - 便于后续定位是哪个版本的解析结果
- `updated_at`
  - 记录入库时间

## 单位必须明确

附件3里不同字段单位并不统一，后续分析和文本生成会直接用到单位，所以需要给出一份字段单位表。

至少要明确这些字段：

- `net_cash_flow` 是 `元`
- 其余大量财务指标是 `万元`
- 各类同比、环比字段是 `%`
- `eps`、`net_asset_per_share`、`operating_cf_per_share` 是 `元`
- `roe`、`gross_profit_margin`、`net_profit_margin`、`asset_liability_ratio` 是 `%`

建议输出一个单独文件：

- `field_meta.json`
  - 字段名
  - 中文名
  - 单位
  - 所属表
  - 是否数值字段

## 必须提供的数据校验结果

任务一不是只给数据库，还需要给一份校验说明，至少包含：

- 是否存在缺失报告期
- 是否存在同一公司同一期重复记录
- 是否存在字段单位异常
- 是否存在明显 OCR/解析错误
- 是否完成跨表一致性检查

建议额外输出：

- `data_quality_report.md`

## 建议提供的中间映射文件

这些文件会直接给任务二和任务三使用：

- `stock_alias.csv`
  - `stock_code`
  - `stock_abbr`
  - `company_name`
  - 可选别名
- `period_norm.json`
  - 把“2025年第三季度”“2025三季报”“2025年前三季度”统一映射到 `2025Q3`
- `schema_catalog.json`
  - 四张表的字段目录

## 数据库连接接口

请明确以下信息：

- 数据库类型：`MySQL` 还是 `SQLite`
- 连接方式：
  - host
  - port
  - database
  - username
  - password
- 字符集是否统一为 `utf8mb4`
- 是否允许只读账号

建议单独提供一个只读账号，避免联调时误写入。

## 任务二联调时必须保证的 SQL 可用性

下面这些查询必须能直接执行成功：

```sql
SELECT total_profit
FROM income_sheet
WHERE stock_abbr = '金花股份' AND report_period = '2025Q3';
```

```sql
SELECT report_period, total_profit
FROM income_sheet
WHERE stock_abbr = '金花股份' AND report_year BETWEEN 2023 AND 2025
ORDER BY report_year, report_period;
```

```sql
SELECT report_period, total_operating_revenue
FROM income_sheet
WHERE stock_abbr = '华润三九'
ORDER BY report_year, report_period;
```

## 交付给我和 B 同学的最小包

最晚第一轮联调前，需要给到：

1. 四张结构化表
2. 字段单位表
3. 股票别名表
4. 报告期标准化规则
5. 去重规则说明
6. 一份只读数据库连接信息

## 当前最容易出问题的点

- `000999` 被写成 `999`
- 同一报告期“报告”和“报告摘要”重复入库
- `report_period` 编码不统一
- 货币单位混乱
- `stock_abbr` 与附件1不一致
- 表结构字段名与附件3不一致

这些问题不提前修掉，任务二的 SQL 生成和任务三的归因追溯都会反复返工。
