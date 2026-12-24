\set ON_ERROR_STOP on
REFRESH MATERIALIZED VIEW CONCURRENTLY carsharing.monthly_model_payments;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM carsharing.payments WHERE transaction_ref LIKE 'DASHA-BENCH-%') THEN
        RAISE EXCEPTION 'Платежи замера не откатились';
    END IF;

    IF (SELECT count(*) FROM carsharing.payments WHERE transaction_ref NOT LIKE 'demo-%') <> 67 THEN
        RAISE EXCEPTION 'Изменилось число исходных платежей';
    END IF;

    IF to_regclass('carsharing.idx_payments_paid_at') IS NULL THEN
        RAISE EXCEPTION 'Индекс отсутствует после отката';
    END IF;

    IF EXISTS (
        WITH expected AS (
            SELECT
                date_trunc('month', payment.paid_at AT TIME ZONE 'Europe/Moscow')::date
                    AS payment_month,
                model.model_id,
                model.brand,
                model.model_name,
                count(DISTINCT payment.rental_id) AS paid_rentals,
                count(*) AS payment_count,
                sum(payment.amount_rub) AS paid_rub
            FROM carsharing.payments AS payment
            JOIN carsharing.rentals USING (rental_id)
            JOIN carsharing.cars USING (car_id)
            JOIN carsharing.car_models AS model USING (model_id)
            GROUP BY 1, model.model_id, model.brand, model.model_name
        )
        (SELECT * FROM expected
         EXCEPT
         SELECT * FROM carsharing.monthly_model_payments)
        UNION ALL
        (SELECT * FROM carsharing.monthly_model_payments
         EXCEPT
         SELECT * FROM expected)
    ) THEN
        RAISE EXCEPTION 'Материализованный отчёт не совпадает с платежами';
    END IF;
END;
$$;
