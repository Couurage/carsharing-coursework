\set ON_ERROR_STOP on
-- Только тестовая БД. Данные и перестроение индекса откатываются.
BEGIN;
SET LOCAL TIME ZONE 'UTC';
INSERT INTO carsharing.payments(rental_id,amount_rub,paid_at,payment_method,transaction_ref)
SELECT (SELECT min(rental_id) FROM carsharing.rentals),100,
       timestamptz '2026-01-01 00:00:00+00' + ((g-1)%365)*interval '1 day' + ((g-1)/365)*interval '1 second',
       'card','DASHA-BENCH-'||g
FROM generate_series(1,200000) AS g;
DROP INDEX carsharing.idx_payments_paid_at;
ANALYZE carsharing.payments;
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
CREATE INDEX idx_payments_paid_at ON carsharing.payments(paid_at);
ANALYZE carsharing.payments;
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01+00' AND paid_at < '2026-01-02+00';
ROLLBACK;
REFRESH MATERIALIZED VIEW CONCURRENTLY carsharing.monthly_model_payments;
