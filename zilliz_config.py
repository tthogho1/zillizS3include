import os

from dotenv import load_dotenv
from pymilvus import MilvusClient

load_dotenv()
DB = "wikivoyage"
COLLECTION = "city_chunks"
VOLUME = os.environ.get("ZILLIZ_VOLUME", "").strip() or "wikivoyage_city_vol"


def need(name):
    value = os.environ.get(name, "").strip()
    if not value or value.endswith("-"):
        raise SystemExit(f"Set {name} in .env (see .env.example)")
    return value


def connect():
    # Prefer the endpoint shown in the console; otherwise build it from the documented pattern.
    uri = os.environ.get("ZILLIZ_PROJECT_ENDPOINT", "").strip()
    if not uri:
        uri = f"https://{need('ZILLIZ_PROJECT_ID')}.{need('ZILLIZ_REGION_ID')}.api.zillizcloud.com"
    return MilvusClient(uri=uri, token=need("ZILLIZ_API_KEY"))
