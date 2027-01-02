"""Semantic search in Zilliz over the Wikipedia Parquet files in S3.

  python wikipedia/search_wikipedia.py                          # interactive: ask until you quit
  python wikipedia/search_wikipedia.py "who invented the telephone"   # one search, then exit

The stored vectors were made with BGE-M3, so questions must use the same model.
The first run downloads the model (about 2.3 GB).
"""
import sys
import time
from pathlib import Path

from sentence_transformers import SentenceTransformer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from create_collection import COLLECTION, DB  # noqa: E402
from zilliz_config import connect, need  # noqa: E402

MODEL_ID = "BAAI/bge-m3"  # 1024 dims; unlike Qwen, questions need no instruction prefix
LIMIT = 5
OUTPUT_FIELDS = ["id", "title", "url", "text"]
TIMEOUT = 60  # seconds; a suspended cluster needs several seconds to resume
QUIT_WORDS = {"q", "quit", "exit"}


def open_session():
    """Connect to the on-demand cluster that serves queries."""
    client = connect()
    # Session calls take the database from the client.
    client.use_database(db_name=DB)
    return client.session(cluster_id=need("ZILLIZ_CLUSTER_ID"))


def embed(model, question):
    return model.encode(question, normalize_embeddings=True).tolist()


def find_passages(session, vector, limit=LIMIT):
    """Return the passages closest to the vector, best first."""
    hits = session.search(collection_name=COLLECTION, anns_field="embedding", data=[vector],
                          limit=limit, output_fields=OUTPUT_FIELDS, timeout=TIMEOUT)[0]
    return [{**{name: hit["entity"][name] for name in OUTPUT_FIELDS},
             "score": round(hit["distance"], 4)} for hit in hits]


def search(session, model, question):
    """Embed the question, search Zilliz, and print the top hits with timings."""
    t0 = time.perf_counter()
    vector = embed(model, question)
    t1 = time.perf_counter()
    passages = find_passages(session, vector)
    t2 = time.perf_counter()

    print(f"\nQuestion: {question}")
    print(f"Embedding: {t1 - t0:.3f}s  Search: {t2 - t1:.3f}s\n")
    for p in passages:
        print(f"{p['score']:.3f}  {p['title']}\n       {p['url']}\n"
              f"       {p['text'][:200]!r}\n")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    model = SentenceTransformer(MODEL_ID)
    session = open_session()
    try:
        question = " ".join(sys.argv[1:]).strip()
        if question:
            search(session, model, question)
            return

        print("Type a question, or 'q' to quit.")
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
    finally:
        session.close()


if __name__ == "__main__":
    main()
