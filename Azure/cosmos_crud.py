"""Cosmos DB helpers for storing medallion layer rows as JSON documents."""

import os
import re
from functools import lru_cache
from typing import Any

from azure.cosmos import CosmosClient, PartitionKey


def _settings() -> tuple[str, str, str]:
    endpoint = os.getenv("COSMOS_ENDPOINT", "http://localhost:8081")
    key = os.getenv(
        "COSMOS_KEY",
        "C2y6yDjf5/R+ob0N8A7Cgv30VRDJIWEHLM+4QDU5DE2nQ9nDuVTqobD4b8mGGyPMbIZnqyMsEcaGQy67XIw/Jw==",
    )
    database_name = os.getenv("COSMOS_DATABASE", "day2_lab")
    return endpoint, key, database_name


def _safe_dataset_name(dataset: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", dataset)


@lru_cache(maxsize=3)
def get_layer_container(layer: str):
    if layer not in {"bronze", "silver", "gold"}:
        raise ValueError(f"Unsupported medallion layer: {layer}")
    endpoint, key, database_name = _settings()
    client = CosmosClient(endpoint, credential=key, enable_endpoint_discovery=False)
    database = client.create_database_if_not_exists(id=database_name)
    container = database.create_container_if_not_exists(
        id=layer,
        partition_key=PartitionKey(path="/dataset"),
    )
    # Keep the client alive for the process lifetime. CosmosClient in the
    # synchronous SDK does not expose close().
    return client, container


def dump_rows(layer: str, dataset: str, rows: list[dict[str, Any]]) -> int:
    """Replace one dataset's documents in a layer, storing each row under `data`."""
    client, container = get_layer_container(layer)
    safe_dataset = _safe_dataset_name(dataset)
    existing_ids = {
        item["id"]
        for item in container.query_items(
            query="SELECT c.id FROM c WHERE c.dataset = @dataset",
            parameters=[{"name": "@dataset", "value": safe_dataset}],
            partition_key=safe_dataset,
        )
    }
    documents = []
    for index, row in enumerate(rows):
        documents.append(
            {
                "id": f"{safe_dataset}:{index:08d}",
                "dataset": safe_dataset,
                "layer": layer,
                "row_number": index + 1,
                "data": row,
            }
        )

    # Cosmos transactional batches are limited to 100 operations and one
    # logical partition. All documents here share the dataset partition.
    for offset in range(0, len(documents), 100):
        batch = [("upsert", (document,)) for document in documents[offset : offset + 100]]
        try:
            container.execute_item_batch(batch, partition_key=safe_dataset)
        except Exception as exc:
            raise RuntimeError(
                f"Cosmos write failed for layer '{layer}', dataset '{safe_dataset}', "
                f"rows {offset + 1}-{offset + len(batch)}: {exc}"
            ) from exc

    current_ids = {document["id"] for document in documents}
    stale_ids = sorted(existing_ids - current_ids)
    for offset in range(0, len(stale_ids), 100):
        batch = [("delete", (item_id,)) for item_id in stale_ids[offset : offset + 100]]
        try:
            container.execute_item_batch(batch, partition_key=safe_dataset)
        except Exception as exc:
            raise RuntimeError(
                f"Cosmos cleanup failed for layer '{layer}', dataset '{safe_dataset}', "
                f"documents {offset + 1}-{offset + len(batch)}: {exc}"
            ) from exc
    return len(rows)


def read_rows(layer: str, dataset: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
    """Read up to `limit` documents from one medallion layer."""
    _, container = get_layer_container(layer)
    query = f"SELECT TOP {limit} * FROM c"
    parameters = []
    if dataset:
        query += " WHERE c.dataset = @dataset"
        parameters.append({"name": "@dataset", "value": _safe_dataset_name(dataset)})
    return list(
        container.query_items(
            query=query,
            parameters=parameters,
            enable_cross_partition_query=True,
            max_item_count=limit,
        )
    )
