from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from psycopg.errors import CheckViolation, ForeignKeyViolation, UniqueViolation
from pydantic import AwareDatetime, BaseModel, Field

from ..db import get_connection

router = APIRouter(prefix='/rentals', tags=['rentals'])


class RentalCreate(BaseModel):
    client_id: int
    car_id: int
    started_at: AwareDatetime
    start_odometer_km: int = Field(ge=0)


class RentalFinish(BaseModel):
    ended_at: AwareDatetime
    end_odometer_km: int = Field(ge=0)
    amount_rub: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    payment_method: Literal['card', 'sbp']
    transaction_ref: str = Field(min_length=1, max_length=100)


@router.post('', status_code=201)
def create_rental(payload: RentalCreate):
    try:
        with get_connection() as connection:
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
    except ForeignKeyViolation as exc:
        detail = (
            'client not found'
            if exc.diag.constraint_name == 'fk_rentals_client'
            else 'car not found'
        )
        raise HTTPException(status_code=404, detail=detail) from exc
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail='rental already exists') from exc
    except CheckViolation as exc:
        status = 409 if exc.diag.constraint_name == 'rental_car_operational' else 400
        raise HTTPException(status_code=status, detail=exc.diag.message_primary) from exc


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

    where_clause = 'WHERE ' + ' AND '.join(conditions) if conditions else ''
    query = f'''
        SELECT r.rental_id, r.client_id,
               concat_ws(' ', c.first_name, c.last_name) AS client_name,
               r.car_id, m.brand, m.model_name,
               r.started_at, r.ended_at, r.start_odometer_km, r.end_odometer_km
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
    try:
        with get_connection() as connection:
            rental = connection.execute(
                '''
                SELECT rental_id, ended_at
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
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail='payment already exists') from exc
    except CheckViolation as exc:
        raise HTTPException(status_code=400, detail=exc.diag.message_primary) from exc
