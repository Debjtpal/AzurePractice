# AzurePractice

FastAPI demo with role-based access to bronze, silver, and gold medallion data.
CSV uploads are stored in Azure Blob Storage (Azurite) and Cosmos DB.

## Start

Create a `.env` file in the project root:

```dotenv
RBAC_ADMIN_USERNAME=admin
RBAC_ADMIN_PASSWORD=choose-a-unique-password-at-least-12-chars
JWT_SECRET=paste-a-random-secret-of-at-least-32-chars
```

Generate a secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
Keep `.env` private; it is gitignored. Then run:

```sh
docker compose up --build
```

Compose starts the API, frontend, Azurite, and the local Cosmos DB emulator.
Wait for `cosmos` and `azurite` to be healthy before uploading. Open the UI at
<http://localhost:8001>, API docs at <http://localhost:8000/docs>, and Cosmos
Data Explorer at <http://localhost:1234>.

Stop with `Ctrl+C`, then `docker compose down`. This preserves data volumes.
Use `docker compose down -v` only to delete stored users and emulator data.

## Architecture

```mermaid
flowchart LR
    Browser[Browser / UI] -->|HTTP| API[FastAPI]
    Client[API client] -->|Bearer token| API
    API -->|CSV files and metadata| Blob[(Azurite Blob Storage)]
    API -->|Bronze, silver, gold documents| Cosmos[(Cosmos DB)]
    API -->|User accounts and layer grants| Users[(SQLite volume)]
```

## CSV upload flow

```mermaid
flowchart TD
    A[Admin uploads CSV] --> B[API validates filename and content]
    B --> C[Save original as bronze blob]
    C --> D[Read bronze CSV]
    D --> E[Normalize columns, trim text, drop blank and duplicate rows]
    E --> F[Write source rows to Cosmos bronze]
    E --> G[Write cleaned rows to Cosmos silver]
    E --> H[Summarize numeric columns]
    H --> I[Write summary rows to Cosmos gold]
    C --> J[Store silver and gold CSVs plus metadata in Blob Storage]
    F --> K[Return layer document counts]
    G --> K
    I --> K
    J --> K
```

Cosmos DB has `day2_lab` database with `bronze`, `silver`, and `gold`
containers. Each document includes `dataset`, `layer`, `row_number`, and row
`data`. Blob files are stored in the `day2-demo` container. See
[MEDALLION.md](MEDALLION.md) for the layout.

## API and access

| Endpoint | Purpose | Access |
| --- | --- | --- |
| `GET /health` | Health check | Public |
| `POST /add?a=1&b=2` | Add integers | Public |
| `POST /forecast` | Illustrative forecast | Public |
| `POST /auth/token` | Sign in for a token | Public |
| `POST /admin/users` | Add a user and layer grants | Admin |
| `GET /layers/{bronze\|silver\|gold}` | Read layer documents | Assigned user or admin |
| `POST /upload` | Ingest a CSV | Admin; requires both storage services |

The first startup creates the bootstrap admin from `.env`. Create users with
one or more layer grants, then use their token to read authorized layers.
Tokens expire after one hour.

```sh
# Sign in; copy access_token from the response
curl -X POST http://localhost:8000/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<admin-password>"}'

# Create a user with silver and gold access
curl -X POST http://localhost:8000/admin/users \
  -H 'Authorization: Bearer <admin-token>' \
  -H 'Content-Type: application/json' \
  -d '{"username":"analyst","password":"AUniqueUserPassword123","layers":["silver","gold"]}'

# Upload CSV as admin
curl -X POST http://localhost:8000/upload \
  -H 'Authorization: Bearer <admin-token>' \
  -F 'file=@sales.csv'

# Read an authorized dataset
curl 'http://localhost:8000/layers/silver?dataset=sales&limit=50' \
  -H 'Authorization: Bearer <user-token>'
```

## Configuration and troubleshooting

Compose defaults to the local emulators. Set `AZURE_STORAGE_CONNECTION_STRING`,
`COSMOS_ENDPOINT`, `COSMOS_KEY`, or `COSMOS_DATABASE` in `.env` to override
storage settings. The local Cosmos emulator is for development; use an Azure
Cosmos DB account for production.

If the API reports that `cosmos` cannot be resolved, recreate the containers
from the project root:

```sh
docker compose down
docker compose up --build
docker compose ps
```

`down` preserves volumes. Check `cosmos` and `azurite` are healthy. Azurite may
log `GET /` with status `400` during its health probe; that is expected. See
[Microsoft's Cosmos emulator guide](https://learn.microsoft.com/en-us/azure/cosmos-db/emulator-linux).
