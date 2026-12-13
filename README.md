# BookaBook - Krzysztof Osiniak 174903

Community library REST API built with Django and Django REST Framework.
Members borrow physical book copies, librarians manage the catalog and
oversee loans.

## Domain model

| Model | Purpose | Relations |
|---|---|---|
| `Profile` | Library card data (phone, loan limit) | one-to-one with `User` |
| `Author` | Book author | – |
| `Genre` | Book category | – |
| `Book` | Catalog entry identified by ISBN | FK `Author`, M2M `Genre` |
| `Copy` | Physical copy with inventory code and status | FK `Book` |
| `Loan` | Borrowing of a copy by a user | FK `Copy`, FK `User` |

User roles are Django groups: `Members` and `Librarians`.

## Requirements

- Docker with Docker Compose v2

Everything runs inside containers; no local Python installation is needed.

## Getting started

```bash
docker compose up --build
```

Migrations are applied automatically on container start. The API is
available at <http://localhost:8000/api/>, the admin panel at
<http://localhost:8000/admin/>, and a public HTML catalog page at
<http://localhost:8000/books/>.

The SQLite database is stored in the `sqlite_data` named volume, so it
survives container restarts. Use `docker compose down -v` to reset it.

## Common commands

Create an admin account:

```bash
docker compose run --rm web python manage.py createsuperuser
```

Create migrations after changing models:

```bash
docker compose run --rm web python manage.py makemigrations
```

Apply migrations manually:

```bash
docker compose run --rm web python manage.py migrate
```

Run tests (uses an isolated in-memory database):

```bash
docker compose run --rm web python manage.py test
```

Lint and format:

```bash
docker compose run --rm web ruff check .
docker compose run --rm web ruff format .
```

## Configuration

| Variable | Description | Example |
|---|---|---|
| `DJANGO_SECRET_KEY` | Django secret key (required) | random string |
| `DJANGO_DEBUG` | Debug mode | `True` |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated host list | `localhost,127.0.0.1` |
| `SQLITE_PATH` | SQLite file path (set by Compose) | `/app/data/db.sqlite3` |

## API documentation

- Swagger UI: <http://localhost:8000/api/docs/>
- ReDoc: <http://localhost:8000/api/redoc/>
- OpenAPI schema: <http://localhost:8000/api/schema/>

Validate the schema:

```bash
docker compose run --rm web python manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yml
```

## Roles

| Role | How to get it | Permissions |
|---|---|---|
| Member | `POST /api/register/` or the `Members` group | browse the catalog, borrow and return own copies, see own loans and profile |
| Librarian | `Librarians` group (assign in Django Admin) or superuser | everything members can do, plus manage the catalog, see and return all loans, change loan limits, delete returned loans, view statistics |

Every endpoint except token, registration, docs and the HTML catalog
requires a JWT. The expected status code for each endpoint and role is
listed in [docs/permissions_matrix.md](docs/permissions_matrix.md).

## Authentication

```bash
curl -X POST http://localhost:8000/api/token/ -H "Content-Type: application/json" -d '{"username": "member", "password": "<password>"}'
```

Send the returned `access` token as `Authorization: Bearer <access>`.
Refresh it with `POST /api/token/refresh/` and `{"refresh": "<refresh>"}`.
In Swagger UI, click **Authorize** and paste the access token.

## Endpoints

| Method and path | Description |
|---|---|
| `POST /api/token/`, `POST /api/token/refresh/` | obtain / refresh JWT |
| `POST /api/register/` | self-registration as a member |
| `GET, PUT, PATCH /api/me/` | profile of the current user |
| `GET, PATCH /api/profiles/` | own profile (librarians: all profiles) |
| `/api/authors/`, `/api/genres/`, `/api/books/`, `/api/copies/` | catalog CRUD (write: librarians; members do not see withdrawn copies) |
| `/api/loans/` | loans CRUD (members see own loans; delete: librarians, returned loans only) |
| `POST /api/copies/{id}/borrow/` | borrow a copy (atomic, checks availability, loan limit and overdue loans) |
| `POST /api/loans/{id}/return/` | return a copy (owner or librarian) |
| `GET /api/loans/mine/` | summary of the current user's loans |
| `GET /api/stats/` | library statistics, including average loan length and total loan capacity (librarians only) |

`GET /api/books/` returns a light list representation; `GET /api/books/{id}/`
adds the ISBN and nested author and genre objects.

List endpoints are paginated (`?page=`, `?page_size=` up to 100) and
support `?search=` and `?ordering=`. Selected filters:

- books: `author`, `genres`, `published_after`, `published_before`,
  `available=true|false`
- copies: `book`, `status`, `condition`
- loans: `status=active|returned|overdue`, `copy`, `borrower`,
  `due_after`, `due_before`

## Demo data

Create the users `librarian`, `member` and `late_member` (the last one has
an overdue loan), plus a small catalog with copies and loans. The
command is idempotent; choose your own password:

```bash
docker compose run --rm web python manage.py seed_demo --password <password>
```
