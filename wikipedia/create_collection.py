"""Create the Wikipedia database, external collection and index in Zilliz.

  python wikipedia/create_collection.py             # create only
  python wikipedia/create_collection.py --refresh   # also load the file list and build the index

Safe to re-run: existing objects are kept. The external volume must already exist.
--refresh covers every row in the volume (about 47 million for English), so it can
take a long time and cost money.
"""
import sys
import time
from pathlib import Path

from pymilvus import DataType, MilvusClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from zilliz_config import connect  # noqa: E402

DB = "wikipedia"
COLLECTION = "wikipedia_en"
VOLUME = "wikipedia"  # points at wikipedia-2024-06-bge-m3/data/en/
# Max VARCHAR length for each string column. "id" is a string such as "12_0".
MAX_LENGTH = {"id": 64, "url": 2048, "title": 1024, "text": 65535}


def build_schema():
    """Map the Parquet columns of Upstash/wikipedia-2024-06-bge-m3 to Milvus fields."""
    schema = MilvusClient.create_schema(external_source=f"volume://{VOLUME}/",
                                        external_spec='{"format": "parquet"}')
    for name, size in MAX_LENGTH.items():
        schema.add_field(field_name=name, datatype=DataType.VARCHAR, max_length=size,
                         external_field=name)
    schema.add_field(field_name="embedding", datatype=DataType.FLOAT_VECTOR, dim=1024,
                     external_field="embedding")
    return schema


def refresh(client):
    job = client.refresh_external_collection(collection_name=COLLECTION)
    while True:
        p = client.get_refresh_external_collection_progress(job_id=job)
        print(f"refresh: {p.state} {p.progress}%", flush=True)
        if p.state == "RefreshCompleted":
            return
        if p.state == "RefreshFailed":
            raise SystemExit(f"refresh failed: {p.reason}")
        time.sleep(10)


def main():
    client = connect()
    if DB not in client.list_databases():
        client.create_database(db_name=DB)
        print(f"created database {DB}")
    client.use_database(db_name=DB)

    if not client.has_collection(COLLECTION):
        client.create_collection(collection_name=COLLECTION, schema=build_schema())
        print(f"created collection {DB}.{COLLECTION}")

    if not client.list_indexes(COLLECTION):
        index = client.prepare_index_params()
        index.add_index(field_name="embedding", index_type="AUTOINDEX", metric_type="COSINE")
        client.create_index(collection_name=COLLECTION, index_params=index)
        print("created index on embedding")

    if "--refresh" in sys.argv[1:]:
        refresh(client)
    else:
        print("Not refreshed yet: run again with --refresh to make the data searchable.")


if __name__ == "__main__":
    main()
