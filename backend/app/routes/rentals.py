from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..db import get_connection

router = APIRouter(prefix='/rentals', tags=['rentals'])


class RentalCreate(BaseModel):
    client_id: int
    car_id: int
    started_at: datetime
    start_odometer_km: int


@router.post('', status_code=201)
def create_rental(payload: RentalCreate):
    with get_connection() as connection:
        car = connection.execute(
            '''
            SELECT c.car_id, c.odometer_km, c.service_status
            FROM carsharing.cars AS c
            WHERE c.car_id = %s
            FOR UPDATE
            ''',
            (payload.car_id,),
        ).fetchone()
        if car is None:
            raise HTTPException(status_code=404, detail='car not found')
        if car['service_status'] != 'operational':
            raise HTTPException(status_code=409, detail='car is not operational')
        if payload.start_odometer_km < car['odometer_km']:
            raise HTTPException(status_code=400, detail='odometer is lower than current value')

        active = connection.execute(
            '''
            SELECT 1
            FROM carsharing.rentals
            WHERE ended_at IS NULL AND (car_id = %s OR client_id = %s)
            LIMIT 1
            ''',
            (payload.car_id, payload.client_id),
        ).fetchone()
        if active is not None:
            raise HTTPException(status_code=409, detail='active rental already exists')

        rental = connection.execute(
            '''
            INSERT INTO carsharing.rentals
                (client_id, car_id, started_at, start_odometer_km)
            VALUES (%s, %s, %s, %s)
            RETURNING rental_id, client_id, car_id, started_at, start_odometer_km
            ''',
            (
                payload.client_id,
                payload.car_id,
                payload.started_at,
                payload.start_odometer_km,
            ),
        ).fetchone()
        return rental
