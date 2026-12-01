# CSV medallion pipeline

The API accepts a CSV at `POST /upload`. Azure Blob Storage stores all outputs
in the `day2-demo` container as separate virtual folders (blob name prefixes):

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

Run the API with `docker compose up --build` after starting Azurite. Browse
`http://localhost:8000/docs` and use **POST /upload**. To rerun ingestion for an
existing bronze file, run `python ingestion.py <filename.csv>` from the project
root; set `AZURE_STORAGE_CONNECTION_STRING` if Azurite is not at its default
local endpoint. Cosmos settings are `COSMOS_ENDPOINT`, `COSMOS_KEY`, and
`COSMOS_DATABASE`; Compose points to the local Cosmos emulator on port 8081.
