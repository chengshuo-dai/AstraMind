# SQL Analysis Templates - Reconciliation and Difference Analysis

Use these examples when writing SQL for reconciliation, data comparison, exception detection, and summary reporting. Replace table and column names with the actual schema before executing.

## 1. Two-System Reconciliation

Compare system A and system B by ID, then flag missing records and amount differences.

```sql
SELECT
  COALESCE(a.id, b.id) AS id,
  a.amount AS system_a_amount,
  b.amount AS system_b_amount,
  CASE
    WHEN a.id IS NULL THEN 'missing_in_system_a'
    WHEN b.id IS NULL THEN 'missing_in_system_b'
    WHEN a.amount != b.amount THEN 'amount_mismatch'
    ELSE 'matched'
  END AS comparison_result,
  COALESCE(a.amount, 0) - COALESCE(b.amount, 0) AS amount_difference
FROM system_a a
FULL JOIN system_b b ON a.id = b.id
WHERE a.id IS NULL OR b.id IS NULL OR a.amount != b.amount
ORDER BY ABS(COALESCE(a.amount, 0) - COALESCE(b.amount, 0)) DESC;
```

## 2. Three-System Reconciliation

Normalize IDs from ERP, bank, and third-party sources before comparing amounts.

```sql
WITH erp_norm AS (
  SELECT *, CAST(substr(order_id, -2) AS INTEGER) AS seq FROM erp
),
bank_norm AS (
  SELECT *, CAST(regexp_extract(description, '\d+', 0) AS INTEGER) AS seq
  FROM bank
  WHERE description LIKE 'Sales income%'
)
SELECT
  COALESCE(e.seq, b.seq) AS sequence_id,
  e.order_id,
  e.customer_name,
  e.amount AS erp_amount,
  e.payment_method,
  b.income_amount AS bank_amount,
  b.transaction_date AS bank_date,
  CASE
    WHEN e.order_id IS NULL THEN 'missing_in_erp'
    WHEN b.income_amount IS NULL THEN 'missing_in_bank'
    WHEN e.amount != b.income_amount THEN 'amount_mismatch'
    ELSE 'matched'
  END AS comparison_result,
  COALESCE(e.amount, 0) - COALESCE(b.income_amount, 0) AS amount_difference
FROM erp_norm e
FULL JOIN bank_norm b ON e.seq = b.seq
WHERE e.order_id IS NULL OR b.income_amount IS NULL OR e.amount != b.income_amount
ORDER BY ABS(COALESCE(e.amount, 0) - COALESCE(b.income_amount, 0)) DESC;
```

## 3. Difference Summary

```sql
SELECT
  comparison_result,
  COUNT(*) AS record_count,
  ROUND(SUM(ABS(amount_difference)), 2) AS total_absolute_difference
FROM reconciliation_result
GROUP BY comparison_result
ORDER BY total_absolute_difference DESC;
```

## 4. Payment-Method Reconciliation

```sql
SELECT
  payment_method,
  COUNT(*) AS order_count,
  ROUND(SUM(erp_amount), 2) AS erp_total,
  ROUND(SUM(COALESCE(bank_amount, 0)), 2) AS bank_total,
  ROUND(SUM(amount_difference), 2) AS total_difference
FROM reconciliation_result
GROUP BY payment_method
ORDER BY total_difference DESC;
```

## 5. Third-Party Fee Check

```sql
SELECT
  merchant_order_id,
  amount,
  fee,
  net_received,
  ROUND(amount - fee, 2) AS expected_net_received,
  ROUND(net_received - (amount - fee), 2) AS difference
FROM third_party_payments
WHERE status = 'success'
  AND ROUND(net_received - (amount - fee), 2) != 0;
```

## 6. DuckDB Tips

```sql
-- Extract digits from text.
SELECT regexp_extract('Sales income123', '\d+', 0);

-- Take the last two characters.
SELECT substr('ORD-20260001', -2);

-- Convert text to an integer.
SELECT CAST('123' AS INTEGER);

-- Count records by category.
SELECT category, COUNT(*) AS record_count
FROM input_table
GROUP BY category
ORDER BY record_count DESC;
```
