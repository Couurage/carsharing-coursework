from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..db import get_connection

router = APIRouter(prefix='/tickets', tags=['tickets'])


class TicketCreate(BaseModel):
    client_id: int
    rental_id: int | None = None
    topic: Literal['payment', 'vehicle', 'rental', 'account', 'other']
    message: str = Field(min_length=1, max_length=2000)


@router.post('', status_code=201)
def create_ticket(payload: TicketCreate):
    with get_connection() as connection:
        message = payload.message.strip()
        if not message:
            raise HTTPException(status_code=400, detail='message must not be empty')

        client = connection.execute(
            'SELECT client_id FROM carsharing.clients WHERE client_id = %s',
            (payload.client_id,),
        ).fetchone()
        if client is None:
            raise HTTPException(status_code=404, detail='client not found')

        if payload.rental_id is not None:
            rental = connection.execute(
                '''
                SELECT rental_id
                FROM carsharing.rentals
                WHERE rental_id = %s AND client_id = %s
                ''',
                (payload.rental_id, payload.client_id),
            ).fetchone()
            if rental is None:
                raise HTTPException(status_code=404, detail='rental not found for client')

        return connection.execute(
            '''
            INSERT INTO carsharing.support_tickets
                (client_id, rental_id, topic, message)
            VALUES (%s, %s, %s, %s)
            RETURNING ticket_id, client_id, rental_id, created_at,
                      topic, message, ticket_status
            ''',
            (payload.client_id, payload.rental_id, payload.topic, message),
        ).fetchone()


@router.get('')
def list_tickets(
    client_id: int | None = None,
    status: Literal['new', 'in_progress', 'resolved', 'closed'] | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    conditions = []
    parameters = []

    if client_id is not None:
        conditions.append('t.client_id = %s')
        parameters.append(client_id)
    if status is not None:
        conditions.append('t.ticket_status = %s')
        parameters.append(status)

    where_clause = ''
    if conditions:
        where_clause = 'WHERE ' + ' AND '.join(conditions)

    query = f'''
        SELECT
            t.ticket_id,
            t.client_id,
            concat_ws(' ', c.first_name, c.last_name) AS client_name,
            t.rental_id,
            t.created_at,
            t.topic,
            t.message,
            t.ticket_status,
            t.resolved_at
        FROM carsharing.support_tickets AS t
        JOIN carsharing.clients AS c ON c.client_id = t.client_id
        {where_clause}
        ORDER BY t.created_at DESC, t.ticket_id DESC
        LIMIT %s OFFSET %s
    '''
    parameters.extend([limit, offset])

    with get_connection() as connection:
        return connection.execute(query, parameters).fetchall()
