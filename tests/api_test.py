import os
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app.main import app


@unittest.skipUnless(os.getenv('CARSHARING_TEST_DATABASE') == '1', 'requires a disposable test DB')
class RentalApiTest(unittest.TestCase):
    def test_rental_with_payment_and_ticket(self):
        url = os.environ['DATABASE_URL']
        with psycopg.connect(url, row_factory=dict_row) as connection:
            car = connection.execute('''
                SELECT car_id, odometer_km FROM carsharing.cars
                WHERE service_status = 'operational' AND NOT EXISTS (
                    SELECT 1 FROM carsharing.rentals
                    WHERE rentals.car_id = cars.car_id AND ended_at IS NULL
                ) ORDER BY car_id LIMIT 1
            ''').fetchone()
            client = connection.execute('''
                SELECT client_id FROM carsharing.clients
                WHERE NOT EXISTS (
                    SELECT 1 FROM carsharing.rentals
                    WHERE rentals.client_id = clients.client_id AND ended_at IS NULL
                ) ORDER BY client_id LIMIT 1
            ''').fetchone()
            another_client = connection.execute('''
                SELECT client_id FROM carsharing.clients
                WHERE client_id <> %s ORDER BY client_id LIMIT 1
            ''', (client['client_id'],)).fetchone()
            connection.execute('''
                UPDATE carsharing.clients
                SET license_issued = current_date - 1000, license_expires = current_date - 1
                WHERE client_id = %s
            ''', (client['client_id'],))
            existing_payment = connection.execute('''
                SELECT transaction_ref FROM carsharing.payments ORDER BY payment_id LIMIT 1
            ''').fetchone()['transaction_ref']

        start = datetime.now(timezone.utc)
        payload = {
            'client_id': client['client_id'], 'car_id': car['car_id'],
            'started_at': start.isoformat(), 'start_odometer_km': car['odometer_km'],
        }
        with TestClient(app) as api:
            self.assertEqual(api.post('/api/rentals', json=payload).status_code, 400)
            self.assertEqual(api.post('/api/rentals', json={**payload, 'car_id': -1}).status_code, 404)
            without_timezone = {**payload, 'started_at': start.replace(tzinfo=None).isoformat()}
            self.assertEqual(api.post('/api/rentals', json=without_timezone).status_code, 422)
            with psycopg.connect(url) as connection:
                connection.execute('''
                    UPDATE carsharing.clients SET license_expires = current_date + 1000
                    WHERE client_id = %s
                ''', (client['client_id'],))

            self.assertEqual(api.post('/api/rentals', json={**payload, 'car_id': -1}).status_code, 404)
            self.assertEqual(api.post('/api/rentals', json={**payload, 'client_id': -1}).status_code, 404)
            with psycopg.connect(url) as connection:
                connection.execute(
                    'UPDATE carsharing.cars SET service_status = %s WHERE car_id = %s',
                    ('maintenance', car['car_id']),
                )
            self.assertEqual(api.post('/api/rentals', json=payload).status_code, 409)
            with psycopg.connect(url) as connection:
                connection.execute(
                    'UPDATE carsharing.cars SET service_status = %s WHERE car_id = %s',
                    ('operational', car['car_id']),
                )

            result = api.post('/api/rentals', json=payload)
            self.assertEqual(result.status_code, 201, result.text)
            rental_id = result.json()['rental_id']
            self.assertEqual(api.post('/api/rentals', json=payload).status_code, 409)
            active = api.get('/api/rentals', params={'client_id': client['client_id'], 'active': True})
            self.assertEqual(active.json()[0]['rental_id'], rental_id)

            with psycopg.connect(url) as connection:
                before = connection.execute('''
                    SELECT count(*) FROM carsharing.audit_log
                    WHERE entity = 'cars' AND new_row->>'car_id' = %s
                ''', (str(car['car_id']),)).fetchone()[0]

            finish_payload = {
                'ended_at': (start + timedelta(minutes=10)).isoformat(),
                'end_odometer_km': car['odometer_km'] + 10,
                'amount_rub': '150.00', 'payment_method': 'card',
                'transaction_ref': existing_payment,
            }
            path = f'/api/rentals/{rental_id}/finish'
            self.assertEqual(api.post(path, json=finish_payload).status_code, 409)
            with psycopg.connect(url) as connection:
                ended_at = connection.execute(
                    'SELECT ended_at FROM carsharing.rentals WHERE rental_id = %s',
                    (rental_id,),
                ).fetchone()[0]
                odometer = connection.execute(
                    'SELECT odometer_km FROM carsharing.cars WHERE car_id = %s',
                    (car['car_id'],),
                ).fetchone()[0]
                self.assertIsNone(ended_at)
                self.assertEqual(odometer, car['odometer_km'])

            finish_payload['transaction_ref'] = f'api-test-{uuid4().hex}'
            finished = api.post(path, json=finish_payload)
            self.assertEqual(finished.status_code, 200, finished.text)
            self.assertEqual(finished.json()['rental']['end_odometer_km'], car['odometer_km'] + 10)
            self.assertEqual(api.post(path, json=finish_payload).status_code, 409)

            ticket = {
                'client_id': client['client_id'],
                'rental_id': rental_id,
                'topic': 'payment',
                'message': 'Нужен чек',
            }
            mismatched_ticket = {**ticket, 'client_id': another_client['client_id']}
            self.assertEqual(api.post('/api/tickets', json=mismatched_ticket).status_code, 404)
            ticket_result = api.post('/api/tickets', json=ticket)
            self.assertEqual(ticket_result.status_code, 201, ticket_result.text)
            tickets = api.get('/api/tickets', params={'client_id': client['client_id'], 'status': 'new'}).json()
            self.assertIn(ticket_result.json()['ticket_id'], [row['ticket_id'] for row in tickets])

        with psycopg.connect(url) as connection:
            odometer = connection.execute(
                'SELECT odometer_km FROM carsharing.cars WHERE car_id = %s',
                (car['car_id'],),
            ).fetchone()[0]
            after = connection.execute('''
                SELECT count(*) FROM carsharing.audit_log
                WHERE entity = 'cars' AND new_row->>'car_id' = %s
            ''', (str(car['car_id']),)).fetchone()[0]
            self.assertEqual(odometer, car['odometer_km'] + 10)
            self.assertEqual(after - before, 1)


if __name__ == '__main__':
    unittest.main()
