# Схема базы данных

```mermaid
erDiagram
    clients {
        bigint client_id
        text first_name
        text last_name
        varchar phone
        text email
        varchar driver_license
        date license_issued
        date license_expires
    }
    tariffs {
        bigint tariff_id
        text code
        text tariff_name
        numeric rub_per_minute
    }
    car_models {
        bigint model_id
        text brand
        text model_name
        smallint seats
        text powertrain
        bigint tariff_id
    }
    tariffs ||--o{ car_models : references
    cars {
        bigint car_id
        bigint model_id
        varchar registration_plate
        varchar vin
        smallint production_year
        integer odometer_km
        text service_status
    }
    car_models ||--o{ cars : references
    rentals {
        bigint rental_id
        bigint client_id
        bigint car_id
        timestamptz started_at
        timestamptz ended_at
        integer start_odometer_km
        integer end_odometer_km
    }
    clients ||--o{ rentals : references
    cars ||--o{ rentals : references
    payments {
        bigint payment_id
        bigint rental_id
        numeric amount_rub
        timestamptz paid_at
        text payment_method
        text transaction_ref
    }
    rentals ||--o{ payments : references
    stations {
        bigint station_id
        text code
        text station_name
        text address
        numeric latitude
        numeric longitude
        boolean is_active
    }
    car_location_events {
        bigint location_event_id
        bigint car_id
        bigint station_id
        timestamptz arrived_at
        timestamptz departed_at
    }
    cars ||--o{ car_location_events : references
    stations ||--o{ car_location_events : references
    maintenance_orders {
        bigint maintenance_order_id
        bigint car_id
        timestamptz opened_at
        timestamptz closed_at
        text maintenance_type
        text description
        numeric cost_rub
        text order_status
    }
    cars ||--o{ maintenance_orders : references
    rental_incidents {
        bigint incident_id
        bigint rental_id
        timestamptz reported_at
        text incident_type
        text description
        numeric fine_rub
        text incident_status
    }
    rentals ||--o{ rental_incidents : references
    support_tickets {
        bigint ticket_id
        bigint client_id
        bigint rental_id
        timestamptz created_at
        text topic
        text message
        text ticket_status
        timestamptz resolved_at
    }
    clients ||--o{ support_tickets : references
    rentals |o--o{ support_tickets : references
```

Все внешние ключи показаны на диаграмме. NULL допускается у связи обращения с арендой. Уникальные частичные индексы запрещают две активные аренды одного клиента или автомобиля.
