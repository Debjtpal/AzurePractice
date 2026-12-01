# AzurePractice

FastAPI demo with a small web UI, role based access to bronze/silver/gold
medallion data, and an optional CSV ingestion pipeline backed by Azurite and
the Cosmos DB emulator.

## Prerequisites

- Docker Desktop with Docker Compose v2 for the container setup.
- Python 3.13 or later only if running the API directly or generating secrets.
- Docker Compose starts Azurite and the Linux-based Cosmos DB emulator. The
  Cosmos emulator is for local development; an Azure Cosmos DB for NoSQL
  account can be used by overriding its endpoint and key in `.env`.

The health, add, and forecast endpoints do not need Azure services. CSV upload
needs Azurite and Cosmos DB, and reading medallion rows needs Cosmos DB
populated by an upload/ingestion run.

## Configure and start with Docker Compose

Compose reads a `.env` file from the project root. Create or edit it (for
example, with `notepad .env`) and set:

```dotenv
RBAC_ADMIN_USERNAME=admin
RBAC_ADMIN_PASSWORD=replace-with-a-unique-password-at-least-12-characters
JWT_SECRET=replace-with-a-random-secret-at-least-32-characters-long
```

Generate a secure JWT secret by running this command and copying its output to
the `JWT_SECRET` value in `.env`:

```text
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Keep `.env` private; it is excluded by `.gitignore`. Do not use the example
placeholder values as real credentials. From the project root, start the app:

```text
docker compose up --build
```

Environment variables already set in your terminal override `.env`. If Compose
still sees an old or too-short password, clear it first. In Command Prompt run
`set "RBAC_ADMIN_PASSWORD="` and `set "JWT_SECRET="`; in PowerShell run
`Remove-Item Env:RBAC_ADMIN_PASSWORD, Env:JWT_SECRET -ErrorAction SilentlyContinue`.
Then run Compose again so it reads the values from `.env`.

Open these addresses:

- Web interface: <http://localhost:8001>
- API: <http://localhost:8000>
- Interactive API documentation: <http://localhost:8000/docs>

Stop the services with `Ctrl+C`, then run `docker compose down` from the
project root. The SQLite user database is kept in the `rbac-data` Docker
volume, so users remain registered across container rebuilds and restarts.
To reset all local accounts, stop the stack and remove the volume with
`docker compose down -v`; this deletes the stored user database.

## Environment variables

| Variable | Required | Description and default |
| --- | --- | --- |
| `RBAC_ADMIN_USERNAME` | No | Bootstrap admin name; defaults to `admin`. |
| `RBAC_ADMIN_PASSWORD` | Yes | Bootstrap admin password; minimum 12 characters. It creates the admin on the first run only. |
| `JWT_SECRET` | Yes | Token signing secret; minimum 32 characters. Keep it the same across restarts or previously issued tokens will stop working. |
| `RBAC_DB_PATH` | No | SQLite user database path. Compose sets `/data/users.sqlite3` in its persistent volume; direct Python runs default to `.data/users.sqlite3`. |
| `AZURE_STORAGE_CONNECTION_STRING` | No | Blob Storage connection. Compose points the API to its Azurite service at `azurite:10000`; port `10000` is also published on the host. |
| `COSMOS_ENDPOINT` | No | Cosmos DB endpoint. Compose defaults to `http://cosmos:8081`; direct Python runs default to `http://localhost:8081`. |
| `COSMOS_KEY` | No | Cosmos DB key; defaults to the local emulator key. The local vNext emulator does not enforce authentication. |
| `COSMOS_DATABASE` | No | Cosmos database name; defaults to `day2_lab`. |

Compose supplies local emulator defaults for Azure settings. To use a different
Azurite endpoint or credentials, define `AZURE_STORAGE_CONNECTION_STRING` in
`.env`. To use an Azure Cosmos DB account, set `COSMOS_ENDPOINT` to its HTTPS
endpoint, `COSMOS_KEY` to its key, and `COSMOS_DATABASE` to the database name.

## API endpoints

| Method | Endpoint | Purpose | Access |
| --- | --- | --- | --- |
| `GET` | `/health` | Check API health | Public |
| `POST` | `/add?a=12&b=30` | Add two integers | Public |
| `POST` | `/forecast` | Create an illustrative weekday forecast | Public |
| `POST` | `/auth/token` | Sign in and get a bearer token | Public |
| `POST` | `/admin/users` | Create a user with selected layer permissions | Admin token |
| `GET` | `/layers/bronze`, `/layers/silver`, `/layers/gold` | Read rows from a layer | Admin or user with layer permission |
| `POST` | `/upload` | Upload a CSV and ingest medallion layers | Admin token; Azure services required |

Examples below use `curl`; requests can also be made from `/docs`.

Check health or add two integers:

```sh
curl http://localhost:8000/health
curl -X POST 'http://localhost:8000/add?a=12&b=30'
```

Create an illustrative forecast:

```sh
curl -X POST http://localhost:8000/forecast \
  -H 'Content-Type: application/json' \
  -d '{"product_id":"P004","baseline_daily_demand":85,"days":7,"start_date":"2026-12-01"}'
```

## Authentication and layer permissions

On first startup, the app creates an `admin` account (or the name set in
`RBAC_ADMIN_USERNAME`) using `RBAC_ADMIN_PASSWORD`. Password hashes and user
permissions are stored in SQLite. Bootstrap settings do not reset an existing
admin password; user management is performed through the API.

Sign in and copy `access_token` from the response:

```sh
curl -X POST http://localhost:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<your-RBAC_ADMIN_PASSWORD>"}'
```

Use that token to add a user. Each user must have at least one layer; allowed
layer names are `bronze`, `silver`, and `gold`:

```sh
curl -X POST http://localhost:8000/admin/users \
  -H 'Authorization: Bearer <admin-token>' \
  -H 'Content-Type: application/json' \
  -d '{"username":"analyst","password":"AUniqueUserPassword123","layers":["silver","gold"]}'
```

Users sign in at `/auth/token` with their own credentials, then pass their
token as `Authorization: Bearer <user-token>`. Their token grants access only
to assigned layers. Admins may access all three layers. For example, read at
most 50 rows from the `sales` dataset in silver:

```sh
curl 'http://localhost:8000/layers/silver?dataset=sales&limit=50' \
  -H 'Authorization: Bearer <user-token>'
```

The `dataset` filter is optional; `limit` defaults to 100 and can be from 1 to
500. Tokens expire after one hour.

## Upload and ingest CSV data

Compose starts Azurite and the Cosmos DB emulator, and waits for both services
to pass health checks before starting the API. The API reaches them at
`azurite:10000` and `cosmos:8081` on the Compose network. The Cosmos emulator's
Data Explorer is at <http://localhost:1234>; its readiness endpoint is
<http://localhost:8080/ready>. On first startup it may take a little while to
become ready before the first upload. Override the Cosmos environment variables
above to connect the API to a different database.

If an upload reports that the hostname `cosmos` cannot be resolved, recreate
the Compose containers and network from the project root:

```text
docker compose down
docker compose up --build
```

`docker compose down` preserves the database volumes. Check that `cosmos` and
`azurite` show as healthy with `docker compose ps`. If Cosmos does not become
healthy, inspect its startup output with `docker compose logs cosmos`. Do not add
`-v` to `docker compose down` unless you intend to delete the stored emulator
data and user database.

Azurite may log `GET / HTTP/1.1` with status `400` while its Compose health check
runs. That root request is only a connectivity probe; the check treats responses
below `500` as proof that the Blob service is listening. It is separate from a
Cosmos DNS failure.

Upload a CSV as admin:

```sh
curl -X POST http://localhost:8000/upload \
  -H 'Authorization: Bearer <admin-token>' \
  -F 'file=@sales.csv'
```

The ingestion pipeline writes original CSV rows to the Cosmos `bronze`
container, cleaned rows to `silver`, and numeric summary rows to `gold`. It
also writes CSV blobs and metadata to Azurite's `day2-demo` container. Each
Cosmos document includes its dataset, layer, row number, and row data. See
[MEDALLION.md](MEDALLION.md) for the full data layout.

The local Linux Cosmos emulator is for development and has a limited feature
set; use an Azure Cosmos DB account for production. See Microsoft's
[emulator documentation](https://learn.microsoft.com/en-us/azure/cosmos-db/emulator-linux).

## Run the API directly with Python

Create a virtual environment and install dependencies:

```text
python -m venv .venv
```

Set `RBAC_ADMIN_PASSWORD` and `JWT_SECRET` in the shell before starting the
server. Generate `JWT_SECRET` with the Python command shown above. In Windows
PowerShell:

```powershell
$env:RBAC_ADMIN_PASSWORD = "your-unique-password-at-least-12-characters"
$env:JWT_SECRET = "paste-the-generated-secret-here"
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

In Windows Command Prompt, use `set` (not PowerShell's `$env:` syntax):

```cmd
set "RBAC_ADMIN_PASSWORD=your-unique-password-at-least-12-characters"
set "JWT_SECRET=paste-the-generated-secret-here"
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

On macOS or Linux:

```sh
export RBAC_ADMIN_PASSWORD='your-unique-password-at-least-12-characters'
export JWT_SECRET='paste-the-generated-secret-here'
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

The API starts at <http://localhost:8000>. Run the frontend separately with
Docker Compose if you want the web interface.
