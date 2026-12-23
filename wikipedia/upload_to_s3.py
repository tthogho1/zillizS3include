import boto3
from huggingface_hub import HfApi, HfFileSystem

REPO = "Upstash/wikipedia-2024-06-bge-m3"
BUCKET = "wikipedia584802445152"
PREFIX = "wikipedia-2024-06-bge-m3"

api = HfApi()
fs = HfFileSystem()
s3 = boto3.client("s3")

files = api.list_repo_files(REPO, repo_type="dataset")
parquet_files = [f for f in files if f.endswith(".parquet")]

for path in parquet_files:
    remote_path = f"datasets/{REPO}/{path}"
    key = f"{PREFIX}/{path}"

    print(f"Streaming {path} -> s3://{BUCKET}/{key}")

    with fs.open(remote_path, "rb") as src:
        s3.upload_fileobj(
            src,
            BUCKET,
            key,
            ExtraArgs={"ContentType": "application/octet-stream"},
        )

print("Done")
