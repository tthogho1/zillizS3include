"""Embeds search questions with the model that produced the stored vectors."""
from sentence_transformers import SentenceTransformer

MODEL_ID = "Qwen/Qwen3-Embedding-0.6B"  # 1024 dims
# Questions need this instruction; documents were embedded without one.
QUERY_PREFIX = ("Instruct: Given a web search query, retrieve relevant passages "
                "that answer the query\nQuery:")


def load_model():
    return SentenceTransformer(MODEL_ID)


def embed_query(model, question):
    return model.encode(question, prompt=QUERY_PREFIX, normalize_embeddings=True).tolist()
