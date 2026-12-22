\set ON_ERROR_STOP on
-- Только тестовая БД: данные и индекс откатываются.
BEGIN;
SET LOCAL TIME ZONE 'UTC';

SELECT json_build_object(
    'baseline_payments', count(*),
    'baseline_rows', count(*) FILTER (
        WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00'
    )
) FROM carsharing.payments;

INSERT INTO carsharing.payments (rental_id, amount_rub, paid_at, payment_method, transaction_ref)
SELECT (SELECT min(rental_id) FROM carsharing.rentals), 100,
       timestamptz '2026-01-01 00:00:00+00' + ((g-1)%365)*interval '1 day' + ((g-1)/365)*interval '1 second',
       'card', 'DASHA-BENCH-' || g
FROM generate_series(1, 200000) AS g;

SELECT json_build_object(
    'measure_payments', count(*),
    'measure_rows', count(*) FILTER (
        WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00'
    )
) FROM carsharing.payments;

DROP INDEX carsharing.idx_payments_paid_at;
ANALYZE carsharing.payments;
-- \g повторяет предыдущий запрос.
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
\g
\g
CREATE INDEX idx_payments_paid_at ON carsharing.payments(paid_at);
ANALYZE carsharing.payments;
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
\g
\g
ROLLBACK;

SELECT json_build_object('remaining_payments', count(*)) FROM carsharing.payments;
REFRESH MATERIALIZED VIEW CONCURRENTLY carsharing.monthly_model_payments;
