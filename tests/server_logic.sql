\set ON_ERROR_STOP on
BEGIN;
DO $$
DECLARE c bigint; u bigint; r bigint; mileage integer;
BEGIN
 SELECT car_id,odometer_km INTO c,mileage FROM carsharing.cars WHERE NOT EXISTS(SELECT 1 FROM carsharing.rentals r WHERE r.car_id=cars.car_id AND ended_at IS NULL) LIMIT 1;
 SELECT client_id INTO u FROM carsharing.clients WHERE NOT EXISTS(SELECT 1 FROM carsharing.rentals r WHERE r.client_id=clients.client_id AND ended_at IS NULL) LIMIT 1;
 IF c IS NULL OR u IS NULL THEN RAISE EXCEPTION 'Нужны свободные клиент и автомобиль'; END IF;
 UPDATE carsharing.cars SET service_status='maintenance' WHERE car_id=c;
 BEGIN PERFORM carsharing.start_rental(u,c); RAISE EXCEPTION 'Не отклонено обслуживание'; EXCEPTION WHEN check_violation THEN NULL; END;
 UPDATE carsharing.cars SET service_status='operational' WHERE car_id=c;
 UPDATE carsharing.clients SET license_issued=current_date-1000,license_expires=current_date-1 WHERE client_id=u;
 BEGIN PERFORM carsharing.start_rental(u,c); RAISE EXCEPTION 'Не отклонены просроченные права'; EXCEPTION WHEN check_violation THEN NULL; END;
 UPDATE carsharing.clients SET license_expires=current_date+1000 WHERE client_id=u;
 BEGIN
 INSERT INTO carsharing.rentals(client_id,car_id,started_at,start_odometer_km) VALUES(u,c,now(),mileage-1);
 RAISE EXCEPTION 'Не отклонено уменьшение пробега'; EXCEPTION WHEN check_violation THEN NULL; END;
 UPDATE carsharing.clients SET license_issued=current_date+1 WHERE client_id=u;
 BEGIN PERFORM carsharing.start_rental(u,c); RAISE EXCEPTION 'Не отклонены будущие права'; EXCEPTION WHEN check_violation THEN NULL; END;
 UPDATE carsharing.clients SET license_issued=current_date-1000 WHERE client_id=u;
 r:=carsharing.start_rental(u,c);
 BEGIN PERFORM carsharing.finish_rental(r,mileage-1); RAISE EXCEPTION 'Не отклонен конечный пробег'; EXCEPTION WHEN check_violation THEN NULL; END;
 IF (SELECT ended_at IS NOT NULL FROM carsharing.rentals WHERE rental_id=r) THEN RAISE EXCEPTION 'Нет отката ошибочного завершения'; END IF;
 BEGIN PERFORM carsharing.start_rental(u,c); RAISE EXCEPTION 'Не отклонена повторная аренда'; EXCEPTION WHEN unique_violation THEN NULL; END;
 PERFORM carsharing.finish_rental(r,mileage+10);
 IF (SELECT odometer_km FROM carsharing.cars WHERE car_id=c)<>mileage+10 THEN RAISE EXCEPTION 'Пробег не обновлен'; END IF;
 BEGIN UPDATE carsharing.rentals SET start_odometer_km=mileage+1 WHERE rental_id=r; RAISE EXCEPTION 'Не защищена история'; EXCEPTION WHEN check_violation THEN NULL; END;
 IF NOT EXISTS(SELECT 1 FROM carsharing.audit_log WHERE entity='rentals' AND new_row->>'rental_id'=r::text) OR NOT EXISTS(SELECT 1 FROM carsharing.audit_log WHERE entity='cars' AND new_row->>'car_id'=c::text) THEN RAISE EXCEPTION 'Нет аудита'; END IF;
END $$;
ROLLBACK;
