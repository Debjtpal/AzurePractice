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
    """Batch-upsert row documents with CSV fields under `data`."""
    client, container = get_layer_container(layer)
    safe_dataset = re.sub(r"[^a-zA-Z0-9_-]", "_", dataset)
    # Cosmos transactional batches are limited to 100 operations and one
    # logical partition. All documents here share the dataset partition.
    for offset in range(0, len(rows), 100):
        batch = []
        for index, row in enumerate(rows[offset : offset + 100], start=offset):
            document = {
                "id": f"{safe_dataset}:{index:08d}",
                "dataset": safe_dataset,
                "layer": layer,
                "row_number": index + 1,
                "data": row,
            }
            batch.append(("upsert", (document,)))
        try:
            container.execute_item_batch(batch, partition_key=safe_dataset)
        except Exception as exc:
            raise RuntimeError(
                f"Cosmos write failed for layer '{layer}', dataset '{safe_dataset}', "
                f"rows {offset + 1}-{offset + len(batch)}: {exc}"
            ) from exc
    return len(rows)
