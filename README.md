# zillizS3include

Semantic search over Wikivoyage city pages using [Zilliz Cloud](https://zilliz.com/) (managed Milvus) with Parquet data stored in S3 and queried via an **external volume** collection.

## Overview

- Parquet files containing chunked Wikivoyage page text and embeddings live in an S3 bucket/folder.
- Zilliz Cloud reads those files directly through an external volume, so there's no separate data-loading step.
- `setup_zilliz.py` provisions the external volume, database, collection, schema, and vector index, then refreshes the collection so it picks up the Parquet files.
- `search_zilliz.py` embeds a natural-language question and runs a vector similarity search against the collection, printing the closest matching chunks.

## Files

- [zilliz_config.py](zilliz_config.py) — shared configuration: env var loading, database/collection/volume names, and the Zilliz client connection.
- [embedder.py](embedder.py) — loads the embedding model and embeds query text.
- [setup_zilliz.py](setup_zilliz.py) — one-time (and re-runnable) setup: creates the external volume, database, collection, index, and refreshes data from S3.
- [search_zilliz.py](search_zilliz.py) — command-line / interactive semantic search over the collection.

## Prerequisites

- Python 3.10+
- A Zilliz Cloud account, project, and an S3 storage integration pointing at the bucket/folder containing the Parquet files.

## Setup

1. Create and activate a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies (adjust as needed for your embedding model):

   ```bash
   pip install pymilvus requests python-dotenv
   ```

3. Copy `.env.example` to `.env` and fill in your Zilliz Cloud credentials and S3 details:

   ```bash
   cp .env.example .env
   ```

   Required variables typically include:
   - `ZILLIZ_API_KEY`
   - `ZILLIZ_PROJECT_ID`
   - `ZILLIZ_REGION_ID`
   - `ZILLIZ_CLUSTER_ID`
   - `ZILLIZ_INTEGRATION_ID`
   - `ZILLIZ_PROJECT_ENDPOINT` (optional — overrides the constructed endpoint)
   - `ZILLIZ_VOLUME` (optional — defaults to `wikivoyage_city_vol`)
   - `S3_FOLDER`

4. Run the setup script to provision the volume, collection, index, and refresh the data:

   ```bash
   python setup_zilliz.py
   ```

   This is safe to re-run — existing objects are kept, and new Parquet files are picked up on refresh.

## Usage

Run a single search:

```bash
python search_zilliz.py "cheap hotel near the city centre"
```

Or run interactively, asking multiple questions in one session:

```bash
python search_zilliz.py
```

Type `q`, `quit`, or `exit` to leave the interactive loop.

## License

See repository license (if any) for details.
