# 任务一返工验收 SQL 清单

> 目的：用于验收 `任务1成果全量` 是否可作为任务二/三稳定底座。
> 适用库：`financial_report_full.sqlite` / MySQL 导入后的同结构库。

## 使用说明

- 执行顺序按下文从 1 到 11。
- 每条 SQL 后都写了“通过标准”。
- 任一“硬性项”不通过，判定为 **返工未通过**。

---

## 1. 表完整性（硬性项）

```sql
SELECT name
FROM sqlite_master
WHERE type='table'
  AND name IN (
    'core_performance_indicators_sheet',
    'balance_sheet',
    'cash_flow_sheet',
    'income_sheet'
  )
ORDER BY name;
```

通过标准：
- 必须返回 4 张目标表。

---

## 2. 记录数一致性（硬性项）

```sql
SELECT 'core_performance_indicators_sheet' AS table_name, COUNT(*) AS cnt FROM core_performance_indicators_sheet
UNION ALL
SELECT 'balance_sheet', COUNT(*) FROM balance_sheet
UNION ALL
SELECT 'cash_flow_sheet', COUNT(*) FROM cash_flow_sheet
UNION ALL
SELECT 'income_sheet', COUNT(*) FROM income_sheet;
```

通过标准：
- 4 表记录数应一致。
- 不应为 0。

---

## 3. 唯一键去重（硬性项）

```sql
SELECT 'core_performance_indicators_sheet' AS table_name, COUNT(*) AS dup_cnt
FROM (
  SELECT stock_code, report_period, COUNT(*) c
  FROM core_performance_indicators_sheet
  GROUP BY stock_code, report_period
  HAVING COUNT(*) > 1
)
UNION ALL
SELECT 'balance_sheet', COUNT(*)
FROM (
  SELECT stock_code, report_period, COUNT(*) c
  FROM balance_sheet
  GROUP BY stock_code, report_period
  HAVING COUNT(*) > 1
)
UNION ALL
SELECT 'cash_flow_sheet', COUNT(*)
FROM (
  SELECT stock_code, report_period, COUNT(*) c
  FROM cash_flow_sheet
  GROUP BY stock_code, report_period
  HAVING COUNT(*) > 1
)
UNION ALL
SELECT 'income_sheet', COUNT(*)
FROM (
  SELECT stock_code, report_period, COUNT(*) c
  FROM income_sheet
  GROUP BY stock_code, report_period
  HAVING COUNT(*) > 1
);
```

通过标准：
- 4 表 `dup_cnt` 必须全为 0。

---

## 4. 股票代码格式（硬性项）

```sql
SELECT 'income_sheet' AS table_name, COUNT(*) AS bad_code_cnt
FROM income_sheet
WHERE stock_code IS NULL
   OR stock_code = ''
   OR stock_code NOT GLOB '[0-9][0-9][0-9][0-9][0-9][0-9]';
```

通过标准：
- `bad_code_cnt = 0`。
- 必须是 6 位字符串（保留前导零），不得出现 `600085.0` 这类格式。

---

## 5. 报告期格式（硬性项）

```sql
SELECT 'income_sheet' AS table_name, COUNT(*) AS bad_period_cnt
FROM income_sheet
WHERE report_period IS NULL
   OR NOT (
       report_period GLOB '20??FY'
    OR report_period GLOB '20??Q1'
    OR report_period GLOB '20??HY'
    OR report_period GLOB '20??Q3'
   );
```

通过标准：
- `bad_period_cnt = 0`。

---

## 6. etl_version 完整性（硬性项）

```sql
SELECT 'income_sheet' AS table_name, COUNT(*) AS missing_etl
FROM income_sheet
WHERE etl_version IS NULL OR TRIM(etl_version) = '';
```

通过标准：
- `missing_etl = 0`。
- 建议统一为 `v2.x` 并写入 4 表全量记录。

---

## 7. 来源路径可追溯性（硬性项）

```sql
SELECT 'income_sheet' AS table_name, COUNT(*) AS missing_source
FROM income_sheet
WHERE source_report_path IS NULL OR TRIM(source_report_path) = '';
```

通过标准：
- `missing_source = 0`。
- 不建议写 A 同学机器绝对路径（如 `E:\...`），建议改为项目相对路径。

---

## 8. 四表键集合一致性（硬性项）

```sql
SELECT COUNT(*) AS missing_in_core
FROM (
  SELECT i.stock_code, i.report_period
  FROM income_sheet i
  LEFT JOIN core_performance_indicators_sheet c
    ON i.stock_code = c.stock_code
   AND i.report_period = c.report_period
  WHERE c.stock_code IS NULL
);
```

通过标准：
- `missing_in_core = 0`。
- 对 `balance_sheet`、`cash_flow_sheet` 同样检查应为 0。

---

## 9. 表间关键字段一致性（硬性项）

```sql
SELECT COUNT(*) AS revenue_mismatch_cnt
FROM income_sheet i
JOIN core_performance_indicators_sheet c
  ON i.stock_code = c.stock_code
 AND i.report_period = c.report_period
WHERE i.total_operating_revenue IS NOT NULL
  AND c.total_operating_revenue IS NOT NULL
  AND ABS(i.total_operating_revenue - c.total_operating_revenue) > 1e-6;
```

```sql
SELECT COUNT(*) AS net_profit_mismatch_cnt
FROM income_sheet i
JOIN core_performance_indicators_sheet c
  ON i.stock_code = c.stock_code
 AND i.report_period = c.report_period
WHERE i.net_profit IS NOT NULL
  AND c.net_profit_10k_yuan IS NOT NULL
  AND ABS(i.net_profit - c.net_profit_10k_yuan) > 1e-6;
```

通过标准：
- 两项 mismatch 都应为 0（或提供明确口径差异说明）。

---

## 10. 异常值（硬性项）

```sql
SELECT COUNT(*) AS eps_outlier_cnt
FROM core_performance_indicators_sheet
WHERE eps IS NOT NULL AND ABS(eps) > 100;
```

```sql
SELECT COUNT(*) AS alr_outlier_cnt
FROM balance_sheet
WHERE asset_liability_ratio IS NOT NULL
  AND (asset_liability_ratio < 0 OR asset_liability_ratio > 100);
```

通过标准：
- 两项都应为 0。

---

## 11. 业务合理性抽查（建议项，超阈值建议返工）

```sql
SELECT COUNT(*) AS tiny_profit_with_large_revenue_cnt
FROM income_sheet
WHERE total_operating_revenue > 500000
  AND net_profit IS NOT NULL
  AND ABS(net_profit) < 100;
```

```sql
SELECT COUNT(*) AS extreme_net_profit_yoy_cnt
FROM income_sheet
WHERE net_profit_yoy_growth IS NOT NULL
  AND ABS(net_profit_yoy_growth) > 300;
```

通过建议：
- `tiny_profit_with_large_revenue_cnt` 应接近 0（建议 <= 2，需人工复核）。
- `extreme_net_profit_yoy_cnt` 建议 <= 5；超过阈值应回溯原文或置 NULL。

---

## 最终判定规则

- 满足 1~10 全部通过：**返工通过**。
- 1~10 任一失败：**返工未通过**。
- 第 11 项若超阈值：建议“有条件通过”（必须附异常解释清单），否则按未通过处理。
