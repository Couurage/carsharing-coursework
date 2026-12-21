-- Правила применяются и при прямых SQL-запросах.
CREATE FUNCTION carsharing.validate_rental() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE vehicle carsharing.cars; expiry date; issued date;
BEGIN
 SELECT * INTO vehicle FROM carsharing.cars WHERE car_id=NEW.car_id FOR UPDATE;
 SELECT license_expires, license_issued INTO expiry, issued FROM carsharing.clients WHERE client_id=NEW.client_id FOR UPDATE;
 IF TG_OP='INSERT' THEN
  IF vehicle.service_status <> 'operational' THEN
   RAISE EXCEPTION 'Автомобиль недоступен' USING ERRCODE='23514';
  END IF;
  IF (NEW.started_at AT TIME ZONE 'Europe/Moscow')::date NOT BETWEEN issued AND expiry THEN
   RAISE EXCEPTION 'Водительское удостоверение не действует на дату аренды' USING ERRCODE='23514';
  END IF;
  IF NEW.start_odometer_km < vehicle.odometer_km THEN
   RAISE EXCEPTION 'Пробег не может уменьшаться' USING ERRCODE='23514';
  END IF;
 ELSE
  IF OLD.ended_at IS NOT NULL OR (NEW.client_id,NEW.car_id,NEW.started_at,NEW.start_odometer_km) IS DISTINCT FROM (OLD.client_id,OLD.car_id,OLD.started_at,OLD.start_odometer_km) THEN
   RAISE EXCEPTION 'Историю аренды менять нельзя' USING ERRCODE='23514';
  END IF;
 END IF;
 IF NEW.ended_at IS NOT NULL THEN
  UPDATE carsharing.cars SET odometer_km=greatest(odometer_km,NEW.end_odometer_km) WHERE car_id=NEW.car_id;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER rental_rules BEFORE INSERT OR UPDATE ON carsharing.rentals FOR EACH ROW EXECUTE FUNCTION carsharing.validate_rental();

CREATE FUNCTION carsharing.start_rental(p_client bigint,p_car bigint) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE result bigint;
BEGIN
 INSERT INTO carsharing.rentals(client_id,car_id,started_at,start_odometer_km)
 SELECT p_client,car_id,clock_timestamp(),odometer_km FROM carsharing.cars WHERE car_id=p_car FOR UPDATE
 RETURNING rental_id INTO result;
 IF result IS NULL THEN RAISE EXCEPTION 'Автомобиль не найден'; END IF;
 RETURN result;
END $$;
CREATE FUNCTION carsharing.finish_rental(p_rental bigint,p_odometer integer) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 UPDATE carsharing.rentals SET ended_at=clock_timestamp(),end_odometer_km=p_odometer WHERE rental_id=p_rental AND ended_at IS NULL;
 IF NOT FOUND THEN RAISE EXCEPTION 'Активная аренда не найдена'; END IF;
END $$;
CREATE TABLE carsharing.audit_log (
 audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 changed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 actor text NOT NULL DEFAULT session_user,
 entity text NOT NULL, operation text NOT NULL,
 old_row jsonb, new_row jsonb
);
CREATE FUNCTION carsharing.audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 INSERT INTO carsharing.audit_log(entity,operation,old_row,new_row)
 VALUES(TG_TABLE_NAME,TG_OP,CASE WHEN TG_OP<>'INSERT' THEN to_jsonb(OLD) END,CASE WHEN TG_OP<>'DELETE' THEN to_jsonb(NEW) END);
 RETURN NULL;
END $$;
CREATE TRIGGER audit_cars AFTER INSERT OR UPDATE OR DELETE ON carsharing.cars FOR EACH ROW EXECUTE FUNCTION carsharing.audit_change();
CREATE TRIGGER audit_rentals AFTER INSERT OR UPDATE OR DELETE ON carsharing.rentals FOR EACH ROW EXECUTE FUNCTION carsharing.audit_change();
