# Backend Base

A starter backend built with FastAPI, SQLAlchemy 2, PostgreSQL and Alembic.

## Project layout

```
app/
├── main.py                 # Creates the FastAPI app: CORS, error handlers, routers
├── core/
│   ├── config.py           # Settings read from .env
│   ├── security.py         # Password hashing
│   └── exceptions.py       # NotFoundError / ConflictError → HTTP responses
├── db/
│   ├── base.py             # SQLAlchemy Base + created_at/updated_at mixin
│   └── session.py          # Engine, session, get_db dependency
├── models/                 # Database tables (User, Item)
├── schemas/                # Pydantic request/response models
├── repositories/           # Database access (generic CRUD in base.py)
├── services/               # Business rules (duplicate email, owner exists, ...)
└── api/
    ├── deps.py             # Shared dependencies (DB session, services, pagination)
    └── v1/
        ├── router.py
        └── endpoints/      # health.py, users.py, items.py
alembic/                    # Database migrations
tests/                      # Pytest tests (run on SQLite, no Postgres needed)
```

A request goes **endpoint → service → repository → database**.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then set your PostgreSQL details

alembic upgrade head          # create the tables
uvicorn app.main:app --reload
```

Open http://localhost:8000/docs for the interactive API docs.

## Run with Docker (API + PostgreSQL)

```bash
cp .env.example .env
docker compose up --build
```

## API

| Method | Path                  | What it does                         |
|--------|-----------------------|--------------------------------------|
| GET    | `/api/v1/health`      | API and database check               |
| POST   | `/api/v1/users`       | Create a user                        |
| GET    | `/api/v1/users`       | List users (`?skip=0&limit=20`)      |
| GET    | `/api/v1/users/{id}`  | Get one user                         |
| PATCH  | `/api/v1/users/{id}`  | Update a user                        |
| DELETE | `/api/v1/users/{id}`  | Delete a user (and their items)      |
| POST   | `/api/v1/items`       | Create an item                       |
| GET    | `/api/v1/items`       | List items (`?owner_id=` filter)     |
| GET    | `/api/v1/items/{id}`  | Get one item                         |
| PATCH  | `/api/v1/items/{id}`  | Update an item                       |
| DELETE | `/api/v1/items/{id}`  | Delete an item                       |

## Migrations

After changing a model:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

## Tests

```bash
pytest
```

## Adding a new resource

1. Model in `app/models/`, and import it in `app/models/__init__.py`
2. Schemas in `app/schemas/`
3. Repository in `app/repositories/` (inherit `BaseRepository`)
4. Service in `app/services/`
5. Endpoints in `app/api/v1/endpoints/`, then register them in `app/api/v1/router.py`
6. `alembic revision --autogenerate -m "..."`
