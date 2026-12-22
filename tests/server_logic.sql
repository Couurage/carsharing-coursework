\set ON_ERROR_STOP on
BEGIN;

DO $$
DECLARE
    test_car_id bigint;
    test_client_id bigint;
    test_rental_id bigint;
    initial_odometer integer;
    today_in_moscow date := (clock_timestamp() AT TIME ZONE 'Europe/Moscow')::date;
BEGIN
    SELECT car.car_id, car.odometer_km
    INTO STRICT test_car_id, initial_odometer
    FROM carsharing.cars AS car
    WHERE car.odometer_km > 0
      AND NOT EXISTS (
          SELECT 1
          FROM carsharing.rentals AS rental
          WHERE rental.car_id = car.car_id AND rental.ended_at IS NULL
      )
    ORDER BY car.car_id
    LIMIT 1;

    SELECT client.client_id
    INTO STRICT test_client_id
    FROM carsharing.clients AS client
    WHERE NOT EXISTS (
        SELECT 1
        FROM carsharing.rentals AS rental
        WHERE rental.client_id = client.client_id AND rental.ended_at IS NULL
    )
    ORDER BY client.client_id
    LIMIT 1;

    UPDATE carsharing.cars
    SET service_status = 'maintenance'
    WHERE car_id = test_car_id;

    BEGIN
        PERFORM carsharing.start_rental(test_client_id, test_car_id);
        RAISE EXCEPTION 'Автомобиль в обслуживании выдан в аренду';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    UPDATE carsharing.cars
    SET service_status = 'operational'
    WHERE car_id = test_car_id;

    UPDATE carsharing.clients
    SET license_issued = today_in_moscow - 1000,
        license_expires = today_in_moscow - 1
    WHERE client_id = test_client_id;

    BEGIN
        PERFORM carsharing.start_rental(test_client_id, test_car_id);
        RAISE EXCEPTION 'Аренда разрешена с просроченными правами';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    UPDATE carsharing.clients
    SET license_issued = today_in_moscow + 1,
        license_expires = today_in_moscow + 1000
    WHERE client_id = test_client_id;

    BEGIN
        PERFORM carsharing.start_rental(test_client_id, test_car_id);
        RAISE EXCEPTION 'Аренда разрешена до даты выдачи прав';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    UPDATE carsharing.clients
    SET license_issued = today_in_moscow - 1000
    WHERE client_id = test_client_id;

    BEGIN
        INSERT INTO carsharing.rentals (client_id, car_id, started_at, start_odometer_km)
        VALUES (test_client_id, test_car_id, clock_timestamp(), initial_odometer - 1);

        RAISE EXCEPTION 'Начальный пробег меньше текущего не отклонён';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    test_rental_id := carsharing.start_rental(test_client_id, test_car_id);

    BEGIN
        PERFORM carsharing.finish_rental(test_rental_id, initial_odometer - 1);
        RAISE EXCEPTION 'Конечный пробег меньше начального не отклонён';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM carsharing.rentals
        WHERE rental_id = test_rental_id
          AND ended_at IS NULL
          AND end_odometer_km IS NULL
    ) THEN
        RAISE EXCEPTION 'После ошибочного завершения аренда должна оставаться активной';
    END IF;

    BEGIN
        PERFORM carsharing.start_rental(test_client_id, test_car_id);
        RAISE EXCEPTION 'Повторная активная аренда не отклонена';
    EXCEPTION WHEN unique_violation THEN
        NULL;
    END;

    UPDATE carsharing.cars
    SET odometer_km = initial_odometer + 20
    WHERE car_id = test_car_id;

    BEGIN
        PERFORM carsharing.finish_rental(test_rental_id, initial_odometer + 10);
        RAISE EXCEPTION 'Конечный пробег меньше текущего пробега машины не отклонён';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    UPDATE carsharing.cars
    SET odometer_km = initial_odometer
    WHERE car_id = test_car_id;

    PERFORM carsharing.finish_rental(test_rental_id, initial_odometer + 10);

    IF (SELECT odometer_km FROM carsharing.cars WHERE car_id = test_car_id)
       IS DISTINCT FROM initial_odometer + 10 THEN
        RAISE EXCEPTION 'Пробег автомобиля не обновлён';
    END IF;

    BEGIN
        UPDATE carsharing.rentals
        SET start_odometer_km = initial_odometer + 1
        WHERE rental_id = test_rental_id;

        RAISE EXCEPTION 'Завершённую аренду удалось изменить';
    EXCEPTION WHEN check_violation THEN
        NULL;
    END;

    IF NOT EXISTS (
        SELECT 1
        FROM carsharing.audit_log
        WHERE entity = 'rentals'
          AND operation = 'UPDATE'
          AND new_row ->> 'rental_id' = test_rental_id::text
          AND old_row ->> 'ended_at' IS NULL
          AND new_row ->> 'ended_at' IS NOT NULL
    ) OR NOT EXISTS (
        SELECT 1
        FROM carsharing.audit_log
        WHERE entity = 'cars'
          AND operation = 'UPDATE'
          AND new_row ->> 'car_id' = test_car_id::text
          AND old_row ->> 'odometer_km' = initial_odometer::text
          AND new_row ->> 'odometer_km' = (initial_odometer + 10)::text
    ) THEN
        RAISE EXCEPTION 'Нет аудита завершения аренды или изменения пробега';
    END IF;
END;
$$;

ROLLBACK;
