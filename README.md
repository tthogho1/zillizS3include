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

## Wikipedia MCP server

[wikipedia/mcp_server.py](wikipedia/mcp_server.py) lets MCP clients such as Claude Code search the `wikipedia_en` collection over HTTP. It embeds questions with BGE-M3 on this machine and has two read-only tools: `search_wikipedia` and `get_article`.

1. Install the packages (Python 3.11+) and the tunnel tool:

   ```bash
   pip install pymilvus python-dotenv sentence-transformers mcp
   brew install cloudflared
   ```

2. Generate a token with `python -c "import secrets; print(secrets.token_hex(32))"` and set it as `MCP_AUTH_TOKEN` in `.env`.

3. Start the server. It listens on `http://127.0.0.1:8000/mcp`, on this machine only:

   ```bash
   python wikipedia/mcp_server.py
   ```

4. To reach it from outside, open a tunnel in a second terminal. This puts the server on the public internet, protected by the token:

   ```bash
   cloudflared tunnel --url http://127.0.0.1:8000 --http-host-header localhost:8000
   ```

5. Connect a client, using the URL that `cloudflared` prints:

   ```bash
   claude mcp add --transport http wikipedia-search https://<name>.trycloudflare.com/mcp \
     --header "Authorization: Bearer <token>"
   ```

Press Ctrl+C in each terminal to stop. The quick tunnel gets a new URL every time it starts and has no uptime guarantee.

Every call uses the paid query cluster, so calls are limited to 10 per minute and 50 per day across all clients. Change this with `MCP_RATE_PER_MINUTE` and `MCP_RATE_PER_DAY`. Restarting the server resets the counts.

## Wikipedia search on Cloudflare

[cloudflare/](cloudflare/README.md) is a version that runs without this machine. It embeds questions with Workers AI and returns passages as plain JSON or over MCP.

## License

See repository license (if any) for details.
