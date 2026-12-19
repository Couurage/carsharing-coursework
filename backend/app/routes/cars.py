from fastapi import APIRouter

from ..db import get_connection

router = APIRouter(prefix='/cars', tags=['cars'])


@router.get('/available')
def available_cars():
    query = '''
        SELECT car_id, registration_plate, brand, model_name,
               powertrain, station_name, address
        FROM carsharing.available_cars
        ORDER BY brand, model_name, registration_plate
    '''
    with get_connection() as connection:
        return connection.execute(query).fetchall()
