"""Create the external volume, collection and index, then refresh. Safe to re-run:
existing objects are kept, and a re-run picks up new Parquet files."""
import time

import requests
from pymilvus import DataType, MilvusClient

from zilliz_config import COLLECTION, DB, VOLUME, connect, need

API = "https://api.cloud.zilliz.com/v2"
# Max VARCHAR length (in characters) for each string field in the collection schema.
MAX_LENGTH = {"chunk_id": 64, "title": 512, "page_type": 64, "status": 64, "is_part_of": 512,
              "section": 1024, "url": 2048, "chunk_text": 16384}


def ensure_volume():
    """Create the external volume pointing at the S3 folder if it doesn't exist yet.

    If a volume with the same name already exists, verify its path matches the
    configured S3_FOLDER so we don't silently read from the wrong location.
    """
    headers = {"Authorization": f"Bearer {need('ZILLIZ_API_KEY')}"}
    folder = need("S3_FOLDER").strip("/") + "/"
    found = requests.get(f"{API}/volumes/{VOLUME}", headers=headers, timeout=30).json()
    if found.get("code") == 0:
        # Volume already exists; make sure it points at the expected S3 folder.
        path = found["data"].get("path")
        print(f"volume {VOLUME} exists (path {path})")
        if (path or "").strip("/") != folder.strip("/"):
            raise SystemExit(f"...but S3_FOLDER is {folder}. Delete the volume or change VOLUME.")
        return
    # Volume doesn't exist yet; create it via the Zilliz Cloud REST API.
    created = requests.post(f"{API}/volumes/create", headers=headers, timeout=60, json={
        "projectId": need("ZILLIZ_PROJECT_ID"), "regionId": need("ZILLIZ_REGION_ID"),
        "volumeName": VOLUME, "type": "EXTERNAL",
        "storageIntegrationId": need("ZILLIZ_INTEGRATION_ID"), "path": folder}).json()
    if created.get("code") != 0:
        raise SystemExit(f"volume creation failed: {created}")
    print(f"created volume {VOLUME} -> {folder}")


def build_schema():
    """Build the collection schema mapping Parquet columns (in the external volume)
    to Milvus fields: an int64 id, several VARCHAR metadata fields, and a 1024-dim
    float vector for embeddings used in similarity search.
    """
    schema = MilvusClient.create_schema(external_source=f"volume://{VOLUME}/",
                                        external_spec='{"format": "parquet"}')
    schema.add_field(field_name="page_id", datatype=DataType.INT64, external_field="page_id")
    for name, size in MAX_LENGTH.items():
        schema.add_field(field_name=name, datatype=DataType.VARCHAR, max_length=size,
                         external_field=name)
    schema.add_field(field_name="embedding", datatype=DataType.FLOAT_VECTOR, dim=1024,
                     external_field="embedding")
    return schema


def main():
    # Step 1: ensure the external S3 volume exists before referencing it in the schema.
    ensure_volume()
    client = connect()

    # Step 2: ensure the target database exists, then switch to it.
    if DB not in client.list_databases():
        client.create_database(db_name=DB)
    client.use_database(db_name=DB)

    # Step 3: create the collection (backed by the external volume's Parquet files)
    # if it doesn't already exist.
    if not client.has_collection(COLLECTION):
        client.create_collection(collection_name=COLLECTION, schema=build_schema())
        print(f"created collection {DB}.{COLLECTION}")

    # Step 4: build a vector index on the embedding field if one isn't present yet,
    # using cosine similarity as the distance metric.
    if not client.list_indexes(COLLECTION):
        index = client.prepare_index_params()
        index.add_index(field_name="embedding", index_type="AUTOINDEX", metric_type="COSINE")
        client.create_index(collection_name=COLLECTION, index_params=index)

    # Step 5: trigger a refresh so the collection picks up any new/changed Parquet
    # files in the external volume, then poll until it completes or fails.
    job = client.refresh_external_collection(collection_name=COLLECTION)
    while True:
        p = client.get_refresh_external_collection_progress(job_id=job)
        print(f"refresh: {p.state} {p.progress}%")
        if p.state == "RefreshCompleted":
            break
        if p.state == "RefreshFailed":
            raise SystemExit(f"refresh failed: {p.reason}")
        time.sleep(3)


if __name__ == "__main__":
    main()
