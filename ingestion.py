"""Build medallion layers from a bronze blob and persist them to Blob and Cosmos DB."""

from __future__ import annotations

import io
import json
import re
from datetime import datetime, timezone
from pathlib import PurePosixPath

import pandas as pd

from Azure.azurite_crud import download_blob, upload_blob
from Azure.cosmos_crud import dump_rows


BRONZE = "bronze"
SILVER = "silver"
GOLD = "gold"


def _safe_column_name(name: object) -> str:
    value = re.sub(r"[^a-zA-Z0-9]+", "_", str(name).strip().lower()).strip("_")
    return value or "unnamed_column"


def _unique_column_names(columns: list[object]) -> list[str]:
    names = []
    used = set()
    for column in columns:
        base = _safe_column_name(column)
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        names.append(candidate)
        used.add(candidate)
    return names


def ingest_csv(blob_name: str, source_container: str = "day2-demo") -> dict:
    """Read a bronze CSV blob and write bronze, silver, and gold rows to Cosmos DB.

    The original and derived CSV files plus processing metadata are also stored
    as blobs in `source_container`.
    """
    raw = download_blob(source_container, f"{BRONZE}/{PurePosixPath(blob_name).name}")
    try:
        bronze_frame = pd.read_csv(io.BytesIO(raw))
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"Could not parse CSV: {exc}") from exc

    bronze_rows = json.loads(bronze_frame.to_json(orient="records", date_format="iso"))
    frame = bronze_frame.copy()
    frame.columns = _unique_column_names(list(frame.columns))
    frame = frame.dropna(how="all").drop_duplicates().reset_index(drop=True)
    for column in frame.select_dtypes(include=["object", "string"]).columns:
        frame[column] = frame[column].map(lambda value: value.strip() if isinstance(value, str) else value)
        frame[column] = frame[column].replace("", pd.NA)

    stem = PurePosixPath(blob_name).stem
    silver_name = f"{SILVER}/{stem}.csv"
    gold_name = f"{GOLD}/{stem}_numeric_summary.csv"

    silver_csv = frame.to_csv(index=False).encode("utf-8")
    upload_blob(source_container, silver_name, silver_csv)

    numeric = frame.select_dtypes(include="number")
    summary_rows = [
        {
            "column": column,
            "non_null_count": int(numeric[column].count()),
            "mean": numeric[column].mean(),
            "min": numeric[column].min(),
            "max": numeric[column].max(),
        }
        for column in numeric.columns
    ]
    summary = pd.DataFrame(
        summary_rows,
        columns=["column", "non_null_count", "mean", "min", "max"],
    )
    gold_csv = summary.to_csv(index=False).encode("utf-8")
    upload_blob(source_container, gold_name, gold_csv)

    metadata_name = f"metadata/{stem}.json"
    result = {
        "bronze_blob": f"{BRONZE}/{PurePosixPath(blob_name).name}",
        "silver_blob": silver_name,
        "gold_blob": gold_name,
        "metadata_blob": metadata_name,
        "rows": int(len(frame)),
        "columns": list(frame.columns),
    }
    metadata = {
        "dataset": stem,
        "source_filename": PurePosixPath(blob_name).name,
        "processed_at_utc": datetime.now(timezone.utc).isoformat(),
        "format": "csv",
        "layers": {
            "bronze": {"blob": result["bronze_blob"], "bytes": len(raw)},
            "silver": {
                "blob": silver_name,
                "rows": int(len(frame)),
                "columns": list(frame.columns),
                "schema": {column: str(dtype) for column, dtype in frame.dtypes.items()},
            },
            "gold": {
                "blob": gold_name,
                "description": "Numeric column count, mean, minimum, and maximum.",
                "summarized_columns": list(numeric.columns),
            },
        },
    }
    upload_blob(
        source_container,
        metadata_name,
        json.dumps(metadata, indent=2, allow_nan=False).encode("utf-8"),
    )
    cosmos_counts = {
        "bronze": dump_rows("bronze", stem, bronze_rows),
        "silver": dump_rows(
            "silver",
            stem,
            json.loads(frame.to_json(orient="records", date_format="iso")),
        ),
        "gold": dump_rows(
            "gold",
            stem,
            json.loads(summary.to_json(orient="records", date_format="iso")),
        ),
    }
    result["cosmos_documents"] = cosmos_counts
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Ingest a CSV already in bronze storage")
    parser.add_argument("filename", help="CSV filename under the bronze/ blob prefix")
    parser.add_argument("--container", default="day2-demo")
    arguments = parser.parse_args()
    print(json.dumps(ingest_csv(arguments.filename, arguments.container), indent=2))
