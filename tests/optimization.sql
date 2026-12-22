\set ON_ERROR_STOP on
REFRESH MATERIALIZED VIEW CONCURRENTLY carsharing.monthly_model_payments;
DO $$
BEGIN
 IF EXISTS (SELECT FROM carsharing.payments WHERE transaction_ref LIKE 'DASHA-BENCH-%') THEN
   RAISE EXCEPTION 'Тестовые платежи не откатились';
 END IF;
 IF (SELECT count(*) FROM carsharing.payments WHERE transaction_ref NOT LIKE 'demo-%') <> 67 THEN
   RAISE EXCEPTION 'Изменилось число исходных платежей';
 END IF;
 IF to_regclass('carsharing.idx_payments_paid_at') IS NULL THEN RAISE EXCEPTION 'Индекс отсутствует после отката'; END IF;
 IF EXISTS (
 WITH expected AS (
 SELECT date_trunc('month',p.paid_at AT TIME ZONE 'Europe/Moscow')::date AS payment_month,
 m.model_id,m.brand,m.model_name,count(DISTINCT p.rental_id) AS paid_rentals,
 count(*) AS payment_count,sum(p.amount_rub) AS paid_rub
 FROM carsharing.payments p JOIN carsharing.rentals r USING(rental_id)
 JOIN carsharing.cars c USING(car_id) JOIN carsharing.car_models m USING(model_id)
 GROUP BY 1,m.model_id,m.brand,m.model_name
 )
 (SELECT * FROM expected EXCEPT SELECT * FROM carsharing.monthly_model_payments)
 UNION ALL
 (SELECT * FROM carsharing.monthly_model_payments EXCEPT SELECT * FROM expected)
 ) THEN RAISE EXCEPTION 'Материализованный отчет не совпадает с платежами'; END IF;
END $$;
