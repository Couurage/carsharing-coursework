\set ON_ERROR_STOP on
-- Только в отдельной тестовой БД: откат восстанавливает индекс.
BEGIN;
DROP INDEX carsharing.idx_payments_paid_at;
ANALYZE carsharing.payments;
\echo BEFORE
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01' AND paid_at < '2026-01-02';
CREATE INDEX idx_payments_paid_at ON carsharing.payments(paid_at);
\echo AFTER
EXPLAIN (ANALYZE, BUFFERS) SELECT * FROM carsharing.payments WHERE paid_at >= '2026-01-01' AND paid_at < '2026-01-02';
ROLLBACK;
REFRESH MATERIALIZED VIEW CONCURRENTLY carsharing.monthly_model_payments;
