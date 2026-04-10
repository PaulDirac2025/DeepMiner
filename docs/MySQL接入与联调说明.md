# MySQL接入与联调说明

## 结论

- 当前任务一成果已经包含可直接用于本地导入的 `financial_report.sql`
- 对于正式赛题的较大规模数据，后续以 MySQL 作为正式运行模式是合理的
- 当前任务二、任务三已经支持 `sqlite` 和 `mysql` 两种执行模式

## 推荐使用方式

开发联调阶段：

- 优先用 `SQLite`
- 原因是部署简单、改动快、回归方便

正式跑全量数据阶段：

- 切换到 `MySQL`
- 原因是更适合大规模数据、索引优化和后续扩展

## 任务一成果位置

- SQLite: `任务1成果/data/financial_report.sqlite`
- SQL dump: `任务1成果/data/financial_report.sql`

## 导入本地MySQL

先确认本机有 MySQL 服务和 `mysql` 命令行客户端。

执行：

```bash
python run_task1_import_mysql.py ^
  --project-root d:\desktop\competition\Taidi\2026B ^
  --mysql-host localhost ^
  --mysql-port 3306 ^
  --mysql-user 你的用户名 ^
  --mysql-password 你的密码 ^
  --mysql-database financial_report
```

也可以先设置环境变量再执行：

```bash
set TASK_DB_HOST=localhost
set TASK_DB_PORT=3306
set TASK_DB_USER=你的用户名
set TASK_DB_PASSWORD=你的密码
set TASK_DB_NAME=financial_report
python run_task1_import_mysql.py --project-root d:\desktop\competition\Taidi\2026B
```

## 验收SQL

导入成功后，至少先验证下面两条：

```sql
SELECT total_profit
FROM income_sheet
WHERE stock_abbr = '金花股份' AND report_period = '2025Q3';
```

```sql
SELECT report_period, total_operating_revenue
FROM core_performance_indicators_sheet
WHERE stock_abbr = '华润三九'
ORDER BY report_period;
```

## 任务二运行

SQLite模式：

```bash
python run_task2_demo.py --project-root d:\desktop\competition\Taidi\2026B
```

MySQL模式：

```bash
python run_task2_demo.py ^
  --project-root d:\desktop\competition\Taidi\2026B ^
  --db-mode mysql ^
  --mysql-host localhost ^
  --mysql-port 3306 ^
  --mysql-user 你的用户名 ^
  --mysql-password 你的密码 ^
  --mysql-database financial_report
```

任务二回归：

```bash
python run_task2_regression.py ^
  --project-root d:\desktop\competition\Taidi\2026B ^
  --db-mode mysql ^
  --mysql-host localhost ^
  --mysql-port 3306 ^
  --mysql-user 你的用户名 ^
  --mysql-password 你的密码 ^
  --mysql-database financial_report
```

## 任务三运行

MySQL模式：

```bash
python run_task3_demo.py ^
  --project-root d:\desktop\competition\Taidi\2026B ^
  --db-mode mysql ^
  --mysql-host localhost ^
  --mysql-port 3306 ^
  --mysql-user 你的用户名 ^
  --mysql-password 你的密码 ^
  --mysql-database financial_report
```

任务三回归：

```bash
python run_task3_regression.py ^
  --project-root d:\desktop\competition\Taidi\2026B ^
  --db-mode mysql ^
  --mysql-host localhost ^
  --mysql-port 3306 ^
  --mysql-user 你的用户名 ^
  --mysql-password 你的密码 ^
  --mysql-database financial_report
```

## 当前已完成的MySQL能力

- 任务一 SQL dump 自动导入本地 MySQL
- 任务二 demo 支持 MySQL 查询
- 任务三 demo 支持 MySQL 查询
- 任务二回归脚本支持 MySQL
- 任务三回归脚本支持 MySQL

## 当前仍需你完成的事

- 用你自己的 MySQL 账号把 `financial_report.sql` 导入本机
- 跑一遍任务二和任务三的 MySQL 模式
- 记录真实库下的报错样例，重点看：
  - 字段名是否与正式全量库完全一致
  - 大表查询是否需要索引
  - `report_period` 是否仍保持 `FY/Q1/HY/Q3`
  - 是否存在新增公司和新增报告期带来的词典扩展需求
