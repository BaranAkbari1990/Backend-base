# Backend Base

A starter backend built with FastAPI, SQLAlchemy 2, PostgreSQL and Alembic.

## Project layout

```
app/
├── main.py                 # Creates the FastAPI app: CORS, error handlers, routers
├── core/
│   ├── config.py           # Settings read from .env
│   └── exceptions.py       # NotFoundError → HTTP responses
├── db/
│   ├── base.py             # SQLAlchemy Base + created_at/updated_at mixin
│   └── session.py          # Engine, session, get_db dependency
├── models/                 # Database tables (Task, TaskGroup)
├── schemas/                # Pydantic request/response models
└── api/
    ├── deps.py             # Shared dependencies (DB session)
    └── v1/
        ├── router.py
        └── endpoints/      # health.py, tasks.py, task_groups.py
alembic/                    # Database migrations
tests/                      # Pytest tests (run on SQLite, no Postgres needed)
```

A request goes **endpoint → database**.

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

| Method | Path                     | What it does                                  |
|--------|--------------------------|-----------------------------------------------|
| GET    | `/api/v1/health`         | API and database check                        |
| GET    | `/api/v1/tasks` | List all tasks |
| GET    | `/api/v1/tasks/{id}` | Get one task |
| POST   | `/api/v1/tasks` | Create a task |
| PATCH  | `/api/v1/tasks/{id}` | Change a task |
| DELETE | `/api/v1/tasks/{id}` | Delete a task |
| GET    | `/api/v1/task-groups` | List all groups |
| GET    | `/api/v1/task-groups/{id}` | Get one group |
| POST   | `/api/v1/task-groups` | Create a group |
| PATCH  | `/api/v1/task-groups/{id}` | Change a group |
| DELETE | `/api/v1/task-groups/{id}` | Delete a group |

## Migrations

After changing a model:

```bash
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

## Tests and code checks

```bash
pytest                 # tests (SQLite in memory, no Postgres needed)
ruff check . --fix     # lint, fixing what it can
ruff format .          # format the code
mypy app tests         # type check
```

Settings for all three live in `pyproject.toml`. All of them should pass before every commit.

## Adding a new resource

1. Model in `app/models/`, and import it in `app/models/__init__.py`
2. Schemas in `app/schemas/`
3. Endpoints in `app/api/v1/endpoints/`, then register them in `app/api/v1/router.py`
4. `alembic revision --autogenerate -m "..."`
