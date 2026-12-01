# AzurePractice

## Start the project with Docker Compose

1. Install and start Docker Desktop (or another Docker Compose v2 runtime).
2. From the project root, build and start the API and web interface:

   ```sh
   docker compose up --build
   ```

3. Open the web interface at <http://localhost:8001>. The API is available at
   <http://localhost:8000>, with interactive API documentation at
   <http://localhost:8000/docs>.

The web interface and API run in containers. To stop them, press `Ctrl+C` in
the terminal and run `docker compose down`.

### CSV upload services

The API health, addition, and illustrative forecast endpoints work without
Azure services. The `POST /upload` endpoint also needs Azurite Blob Storage on
port `10000` and the Cosmos DB emulator on port `8081`, reachable from Docker
as `host.docker.internal`. Start those services before uploading a CSV. Their
connection settings are in `compose.yaml`.

## Run the API directly with Python

Python 3.13 or later is recommended. From the project root, create and activate
a virtual environment, install dependencies, and start the API:

```sh
python -m venv .venv
```

On Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

On macOS or Linux:

```sh
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

Then open <http://localhost:8000/docs>. Run the web interface with Docker
Compose if you want to use it alongside the directly running API.
