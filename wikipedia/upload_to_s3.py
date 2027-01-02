from concurrent.futures import ThreadPoolExecutor, as_completed

import boto3
from boto3.s3.transfer import TransferConfig
from huggingface_hub import HfApi, HfFileSystem

REPO = "Upstash/wikipedia-2024-06-bge-m3"
BUCKET = "wikipedia584802445152fr"
PREFIX = "wikipedia-2024-06-bge-m3"
MAX_WORKERS = 2


def upload_one(path, s3, transfer_config):
    remote_path = f"datasets/{REPO}/{path}"
    key = f"{PREFIX}/{path}"
    fs = HfFileSystem()

    print(f"Streaming {path} -> s3://{BUCKET}/{key}", flush=True)
    with fs.open(remote_path, "rb") as src:
        s3.upload_fileobj(
            src,
            BUCKET,
            key,
            ExtraArgs={"ContentType": "application/octet-stream"},
            Config=transfer_config,
        )
    return key


def main():
    files = HfApi().list_repo_files(REPO, repo_type="dataset")
    parquet_files = dict.fromkeys(path for path in files if path.endswith(".parquet"))
    s3 = boto3.client("s3")
    transfer_config = TransferConfig(use_threads=False)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [
            pool.submit(upload_one, path, s3, transfer_config)
            for path in parquet_files
        ]
        for future in as_completed(futures):
            print(f"Uploaded {future.result()}", flush=True)

    print("Done", flush=True)


if __name__ == "__main__":
    main()
