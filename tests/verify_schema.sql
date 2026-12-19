\set ON_ERROR_STOP on

DO $$
DECLARE
    table_count integer;
BEGIN
    SELECT count(*)
    INTO table_count
    FROM information_schema.tables
    WHERE table_schema = 'carsharing'
      AND table_type = 'BASE TABLE';

    IF table_count < 11 THEN
        RAISE EXCEPTION 'expected at least 11 tables, got %', table_count;
    END IF;
END $$;

SELECT count(*) AS clients FROM carsharing.clients;
SELECT count(*) AS cars FROM carsharing.cars;
SELECT count(*) AS rentals FROM carsharing.rentals;
SELECT count(*) AS payments FROM carsharing.payments;
SELECT count(*) AS available_cars FROM carsharing.available_cars;
SELECT count(*) AS maintenance_queue FROM carsharing.maintenance_queue;
