# Backend Base

A starter backend built with FastAPI, SQLAlchemy 2, PostgreSQL and Alembic.

## Project layout

```
app/
├── main.py                 # Creates the FastAPI app: CORS, error handlers, routers
├── core/
│   ├── config.py           # Settings read from .env
│   ├── security.py         # Password hashing + JWT tokens
│   └── exceptions.py       # NotFoundError / ConflictError → HTTP responses
├── db/
│   ├── base.py             # SQLAlchemy Base + created_at/updated_at mixin
│   └── session.py          # Engine, session, get_db dependency
├── models/                 # Database tables (User, Task, TaskGroup)
├── schemas/                # Pydantic request/response models
├── repositories/           # Database access (generic CRUD in base.py)
├── services/               # Business rules (duplicate email, owner exists, ...)
└── api/
    ├── deps.py             # Shared dependencies (DB session, services, pagination)
    └── v1/
        ├── router.py
        └── endpoints/      # health.py, auth.py, users.py, tasks.py, task_groups.py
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

## Authentication (JWT)

1. Register: `POST /api/v1/auth/register` with `{"email", "password", "full_name"}`
2. Log in: `POST /api/v1/auth/login` as a **form** with `username` (your email) and `password`.
   It returns `{"access_token": "...", "token_type": "bearer", "expires_in": 3600}`
3. Send the token on every other request:
   `Authorization: Bearer <access_token>`

In `/docs`, click **Authorize**, enter your email and password, and every request is sent with the token.

Settings in `.env`: `SECRET_KEY` (a long random string, never commit it), `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`.

## API

🔒 = needs a token.

| Method | Path                     | What it does                                  |
|--------|--------------------------|-----------------------------------------------|
| GET    | `/api/v1/health`         | API and database check                        |
| POST   | `/api/v1/auth/register`  | Create an account                             |
| POST   | `/api/v1/auth/login`     | Log in, get a JWT                             |
| GET    | `/api/v1/auth/me`        | 🔒 Your own profile                           |
| GET    | `/api/v1/users`          | 🔒 List users (`?skip=0&limit=20`)            |
| GET    | `/api/v1/users/{id}`     | 🔒 Get one user                               |
| PATCH  | `/api/v1/users/{id}`     | 🔒 Update **your own** account                |
| DELETE | `/api/v1/users/{id}`     | 🔒 Delete **your own** account (and its tasks) |
| POST   | `/api/v1/tasks`                       | 🔒 Create a task (optionally in a group)        |
| GET    | `/api/v1/tasks`                       | 🔒 List your tasks (`?status=` filter)          |
| GET    | `/api/v1/tasks/{id}`                  | 🔒 Get one of your tasks                        |
| PATCH  | `/api/v1/tasks/{id}`                  | 🔒 Update a task (send its `version`)           |
| DELETE | `/api/v1/tasks/{id}`                  | 🔒 Delete a task (soft delete)                  |
| POST   | `/api/v1/tasks/{id}/complete`         | 🔒 Mark as done                                 |
| POST   | `/api/v1/tasks/{id}/reopen`           | 🔒 Mark as not done again                       |
| POST   | `/api/v1/tasks/{id}/move`             | 🔒 Move within or between lists                 |
| POST   | `/api/v1/task-groups`                 | 🔒 Create a task group (list)                   |
| GET    | `/api/v1/task-groups`                 | 🔒 List your groups, with task counts           |
| GET    | `/api/v1/task-groups/{id}`            | 🔒 Get one group                                |
| PATCH  | `/api/v1/task-groups/{id}`            | 🔒 Rename, recolour or archive a group          |
| DELETE | `/api/v1/task-groups/{id}`            | 🔒 Delete a group (`?on_tasks=unassign\|delete`) |
| GET    | `/api/v1/task-groups/{id}/tasks`      | 🔒 List the tasks in a group                    |
| POST   | `/api/v1/task-groups/{id}/tasks`      | 🔒 Add many tasks to a group at once            |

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
3. Repository in `app/repositories/` (inherit `BaseRepository`)
4. Service in `app/services/`
5. Endpoints in `app/api/v1/endpoints/`, then register them in `app/api/v1/router.py`.
   Add a `CurrentUser` parameter to any endpoint that needs login
6. `alembic revision --autogenerate -m "..."`
