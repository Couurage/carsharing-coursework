from datetime import datetime
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..db import get_connection

router = APIRouter(prefix='/rentals', tags=['rentals'])


class RentalCreate(BaseModel):
    client_id: int
    car_id: int
    started_at: datetime
    start_odometer_km: int = Field(ge=0)


class RentalFinish(BaseModel):
    ended_at: datetime
    end_odometer_km: int = Field(ge=0)
    amount_rub: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    payment_method: Literal['card', 'sbp']
    transaction_ref: str = Field(min_length=1, max_length=100)


@router.post('', status_code=201)
def create_rental(payload: RentalCreate):
    with get_connection() as connection:
        client = connection.execute(
            'SELECT client_id FROM carsharing.clients WHERE client_id = %s',
            (payload.client_id,),
        ).fetchone()
        if client is None:
            raise HTTPException(status_code=404, detail='client not found')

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

        return connection.execute(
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


@router.get('')
def list_rentals(
    client_id: int | None = None,
    active: bool | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    conditions = []
    parameters = []

    if client_id is not None:
        conditions.append('r.client_id = %s')
        parameters.append(client_id)
    if active is not None:
        conditions.append('r.ended_at IS NULL' if active else 'r.ended_at IS NOT NULL')

    where_clause = ''
    if conditions:
        where_clause = 'WHERE ' + ' AND '.join(conditions)

    query = f'''
        SELECT
            r.rental_id,
            r.client_id,
            concat_ws(' ', c.first_name, c.last_name) AS client_name,
            r.car_id,
            m.brand,
            m.model_name,
            r.started_at,
            r.ended_at,
            r.start_odometer_km,
            r.end_odometer_km
        FROM carsharing.rentals AS r
        JOIN carsharing.clients AS c ON c.client_id = r.client_id
        JOIN carsharing.cars AS car ON car.car_id = r.car_id
        JOIN carsharing.car_models AS m ON m.model_id = car.model_id
        {where_clause}
        ORDER BY r.started_at DESC, r.rental_id DESC
        LIMIT %s OFFSET %s
    '''
    parameters.extend([limit, offset])

    with get_connection() as connection:
        return connection.execute(query, parameters).fetchall()


@router.post('/{rental_id}/finish')
def finish_rental(rental_id: int, payload: RentalFinish):
    with get_connection() as connection:
        rental = connection.execute(
            '''
            SELECT rental_id, car_id, started_at, start_odometer_km, ended_at
            FROM carsharing.rentals
            WHERE rental_id = %s
            FOR UPDATE
            ''',
            (rental_id,),
        ).fetchone()
        if rental is None:
            raise HTTPException(status_code=404, detail='rental not found')
        if rental['ended_at'] is not None:
            raise HTTPException(status_code=409, detail='rental is already finished')
        if payload.ended_at <= rental['started_at']:
            raise HTTPException(status_code=400, detail='end time must be after start time')
        if payload.end_odometer_km < rental['start_odometer_km']:
            raise HTTPException(status_code=400, detail='end odometer is lower than start odometer')

        car = connection.execute(
            '''
            SELECT car_id, odometer_km
            FROM carsharing.cars
            WHERE car_id = %s
            FOR UPDATE
            ''',
            (rental['car_id'],),
        ).fetchone()
        if car['odometer_km'] > payload.end_odometer_km:
            raise HTTPException(status_code=400, detail='end odometer is lower than current value')

        updated_rental = connection.execute(
            '''
            UPDATE carsharing.rentals
            SET ended_at = %s, end_odometer_km = %s
            WHERE rental_id = %s
            RETURNING rental_id, client_id, car_id, started_at, ended_at,
                      start_odometer_km, end_odometer_km
            ''',
            (payload.ended_at, payload.end_odometer_km, rental_id),
        ).fetchone()

        connection.execute(
            '''
            UPDATE carsharing.cars
            SET odometer_km = %s
            WHERE car_id = %s
            ''',
            (payload.end_odometer_km, rental['car_id']),
        )

        payment = connection.execute(
            '''
            INSERT INTO carsharing.payments
                (rental_id, amount_rub, paid_at, payment_method, transaction_ref)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING payment_id, rental_id, amount_rub, paid_at,
                      payment_method, transaction_ref
            ''',
            (
                rental_id,
                payload.amount_rub,
                payload.ended_at,
                payload.payment_method,
                payload.transaction_ref,
            ),
        ).fetchone()

        return {'rental': updated_rental, 'payment': payment}
