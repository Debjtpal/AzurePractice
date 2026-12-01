# CSV medallion pipeline

The API accepts a CSV at `POST /upload`. Compose starts Azurite and a local
Cosmos DB emulator. Azure Blob Storage stores the source and derived files in
the `day2-demo` container as separate virtual folders (blob name prefixes):

```text
day2-demo/
  bronze/<filename>.csv       Original upload
  silver/<dataset>.csv        Trimmed text, normalized column names, blank rows
                              and duplicate rows removed
  gold/<dataset>_numeric_summary.csv
                              Count, mean, minimum, and maximum per numeric column
  metadata/<dataset>.json     Processing time, schemas, row count, and blob references
```

The Azure Storage VS Code extension can browse these prefixes under the already
attached `devstoreaccount1` account and the `day2-demo` container.

After ingestion, Cosmos DB database `day2_lab` has one container per layer:
`bronze`, `silver`, and `gold`. Each source row is a JSON document with
`dataset`, `layer`, and `row_number` fields; the CSV fields are preserved as
properties inside `data`, for example `data.customer_id` and `data.amount`.
The `metadata/<dataset>.json` file remains in Blob Storage.

Run `docker compose up --build`; Compose starts Azurite and Cosmos DB. Browse
`http://localhost:8000/docs` and use **POST /upload** as an admin. Cosmos Data
Explorer is at `http://localhost:1234`. To rerun ingestion for an existing
bronze file from the project root, run `python ingestion.py <filename.csv>`;
set `AZURE_STORAGE_CONNECTION_STRING` and `COSMOS_ENDPOINT`, `COSMOS_KEY`, and
`COSMOS_DATABASE` if you use services outside the Compose defaults. The local
Cosmos emulator is for development; configure an Azure Cosmos DB account for
production.
