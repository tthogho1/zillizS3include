"""Semantic search in Zilliz over the Parquet files in S3.

  python search_zilliz.py                       # interactive: ask questions until you quit
  python search_zilliz.py "cheap hotel near the city centre"   # one search, then exit

The model and the Zilliz connection are set up once, so each question in the
interactive loop costs only the embedding and the search.
"""
import sys
import time

from embedder import embed_query, load_model
from zilliz_config import COLLECTION, DB, connect, need

# Ensure Unicode output (e.g. non-ASCII text) prints correctly regardless of locale.
sys.stdout.reconfigure(encoding="utf-8")

OUTPUT_FIELDS = ["title", "section", "url", "chunk_text"]
QUIT_WORDS = {"q", "quit", "exit"}


def search(session, model, question):
    """Embed the question, search Zilliz, and print the top 5 hits with timings."""
    t0 = time.perf_counter()
    vector = embed_query(model, question)
    t1 = time.perf_counter()
    # search() returns one result set per query vector; take the first (and only) one.
    hits = session.search(
        collection_name=COLLECTION, anns_field="embedding",
        data=[vector], limit=5, output_fields=OUTPUT_FIELDS)[0]
    t2 = time.perf_counter()

    print(f"\nQuestion: {question}")
    print(f"Embedding: {t1 - t0:.3f}s  Search: {t2 - t1:.3f}s\n")
    for hit in hits:
        e = hit["entity"]
        print(f"{hit['distance']:.3f}  {e['title']} / {e['section']}\n       {e['url']}\n"
              f"       {e['chunk_text'][:200]!r}\n")


def main():
    t0 = time.perf_counter()
    model = load_model()
    client = connect()
    # Session calls take the database from the client; a per-call db_name is ignored.
    client.use_database(DB)
    session = client.session(cluster_id=need("ZILLIZ_CLUSTER_ID"))

    question = " ".join(sys.argv[1:]).strip()
    if question:
        search(session, model, question)
        return

    # Warm up: the first search opens the connection, so pay that cost before the first question.
    session.search(collection_name=COLLECTION, anns_field="embedding",
                   data=[embed_query(model, "warm up")], limit=1)
    print(f"Ready in {time.perf_counter() - t0:.1f}s. Type a question, or 'q' to quit.")

    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not question:
            continue
        if question.lower() in QUIT_WORDS:
            break
        try:
            search(session, model, question)
        except Exception as exc:  # keep the loop alive if one search fails
            print(f"Search failed: {exc}")
    session.close()


if __name__ == "__main__":
    main()
