-- Правила применяются и при прямых SQL-запросах.
CREATE OR REPLACE FUNCTION carsharing.validate_rental()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    vehicle carsharing.cars;
    license_issued_on date;
    license_expires_on date;
    rental_date date;
BEGIN
    SELECT *
    INTO vehicle
    FROM carsharing.cars
    WHERE car_id = NEW.car_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Автомобиль не найден'
            USING ERRCODE = '23503', CONSTRAINT = 'fk_rentals_car';
    END IF;

    SELECT license_issued, license_expires
    INTO license_issued_on, license_expires_on
    FROM carsharing.clients
    WHERE client_id = NEW.client_id
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Клиент не найден'
            USING ERRCODE = '23503', CONSTRAINT = 'fk_rentals_client';
    END IF;

    IF TG_OP = 'INSERT' THEN
        IF vehicle.service_status <> 'operational' THEN
            RAISE EXCEPTION 'Автомобиль недоступен'
                USING ERRCODE = '23514', CONSTRAINT = 'rental_car_operational';
        END IF;

        rental_date := (NEW.started_at AT TIME ZONE 'Europe/Moscow')::date;
        IF rental_date NOT BETWEEN license_issued_on AND license_expires_on THEN
            RAISE EXCEPTION 'Водительское удостоверение не действует на дату аренды'
                USING ERRCODE = '23514';
        END IF;

        IF NEW.start_odometer_km < vehicle.odometer_km THEN
            RAISE EXCEPTION 'Пробег не может уменьшаться' USING ERRCODE = '23514';
        END IF;
    ELSIF OLD.ended_at IS NOT NULL
       OR (NEW.client_id, NEW.car_id, NEW.started_at, NEW.start_odometer_km)
          IS DISTINCT FROM
          (OLD.client_id, OLD.car_id, OLD.started_at, OLD.start_odometer_km) THEN
        RAISE EXCEPTION 'Историю аренды менять нельзя' USING ERRCODE = '23514';
    END IF;

    IF NEW.ended_at IS NOT NULL THEN
        IF NEW.end_odometer_km < vehicle.odometer_km THEN
            RAISE EXCEPTION 'Пробег не может уменьшаться' USING ERRCODE = '23514';
        END IF;

        UPDATE carsharing.cars
        SET odometer_km = NEW.end_odometer_km
        WHERE car_id = NEW.car_id
          AND odometer_km IS DISTINCT FROM NEW.end_odometer_km;
    END IF;

    RETURN NEW;
END;
$$;

-- У машины может быть только одна запись о текущем месте стоянки.
-- Завершённые стоянки остаются в истории.
CREATE UNIQUE INDEX uq_location_events_active_car
    ON carsharing.car_location_events (car_id)
    WHERE departed_at IS NULL;
