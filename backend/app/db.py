import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row


@contextmanager
def get_connection():
    url = os.getenv(
        'DATABASE_URL',
        'postgresql://carsharing:carsharing@localhost:55450/carsharing',
    )
    with psycopg.connect(url, row_factory=dict_row) as connection:
        yield connection
