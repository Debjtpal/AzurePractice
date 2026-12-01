"""Small reusable CRUD helpers for the local Azurite Blob Storage account."""

import os

from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient


DEFAULT_CONNECTION_STRING = (
    "DefaultEndpointsProtocol=http;"
    "AccountName=devstoreaccount1;"
    "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
    "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
)
CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING", DEFAULT_CONNECTION_STRING)


def get_container_client(container_name: str = "day2-demo"):
    service = BlobServiceClient.from_connection_string(CONNECTION_STRING)
    container = service.get_container_client(container_name)
    try:
        container.create_container()
    except ResourceExistsError:
        pass
    return container


def upload_blob(container_name: str, blob_name: str, data: bytes) -> str:
    """Create or replace a blob and return its name."""
    get_container_client(container_name).upload_blob(blob_name, data, overwrite=True)
    return blob_name


def download_blob(container_name: str, blob_name: str) -> bytes:
    return get_container_client(container_name).download_blob(blob_name).readall()


def delete_blob(container_name: str, blob_name: str) -> None:
    get_container_client(container_name).delete_blob(blob_name)


if __name__ == "__main__":
    container = get_container_client()
    name = "example.txt"
    upload_blob("day2-demo", name, b"Azurite Blob CRUD is ready")
    print("Uploaded:", name)
    print("Read:", download_blob("day2-demo", name).decode())
    delete_blob("day2-demo", name)
    print("Deleted:", name)
