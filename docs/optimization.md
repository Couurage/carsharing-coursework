# Оптимизация запросов

- `idx_payments_paid_at` ускоряет выборку платежей за период.
- `uq_monthly_model_payments` позволяет обновлять материализованное представление через `REFRESH MATERIALIZED VIEW CONCURRENTLY`.

## Замеры

На отдельной тестовой БД PostgreSQL 17 со всеми миграциями:

```sh
export DATABASE_URL='postgresql:///carsharing_test'
python3 scripts/benchmark.py
psql "$DATABASE_URL" -X -v ON_ERROR_STOP=1 -f tests/optimization.sql
```

Скрипт добавляет 200 000 тестовых платежей, трижды выполняет `EXPLAIN (ANALYZE, BUFFERS)` до и после создания индекса и откатывает тестовые данные. В исходном замере на выборке из 548 строк медианное время составило 4,608 мс без индекса и 0,114 мс с индексом. Это локальный замер с прогретыми данными.

Новые замеры сохраняются в `benchmark-results/` (можно задать `--output-dir`). Исторические планы и результаты: [benchmark-plans.json](results/benchmark-plans.json), [benchmark-summary.md](results/benchmark-summary.md). После добавления платежей материализованное представление нужно обновлять явно.
