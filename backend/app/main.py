from fastapi import FastAPI

from .routes import cars, rentals, tickets

app = FastAPI(title='Carsharing API')
app.include_router(cars.router, prefix='/api')
app.include_router(rentals.router, prefix='/api')
app.include_router(tickets.router, prefix='/api')


@app.get('/health')
def health():
    return {'status': 'ok'}
