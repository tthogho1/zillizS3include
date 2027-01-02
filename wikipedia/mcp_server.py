"""MCP server (Streamable HTTP) for the Wikipedia collection in Zilliz.

  python wikipedia/mcp_server.py      # serves http://127.0.0.1:8000/mcp

Listens on this machine only; use an HTTPS tunnel or reverse proxy to reach it from
outside. Every request needs "Authorization: Bearer <MCP_AUTH_TOKEN>". Each tool call
uses the paid query cluster, so calls are rate limited across all clients.
"""
import hmac
import logging
import os
import threading
import time
from collections import deque
from typing import Annotated

import uvicorn
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field
from sentence_transformers import SentenceTransformer
from starlette.responses import JSONResponse

# Importing search_wikipedia also loads .env.
from search_wikipedia import (COLLECTION, MODEL_ID, OUTPUT_FIELDS, TIMEOUT, embed, find_passages,
                              open_session)

HOST = "127.0.0.1"
PORT = 8000
DAY = 24 * 60 * 60

log = logging.getLogger("wikipedia-mcp")


class RateLimiter:
    """Cap calls per minute and per 24 hours. Counts are kept in memory only."""

    def __init__(self, per_minute, per_day):
        self.per_minute, self.per_day = per_minute, per_day
        self.calls = deque()
        self.lock = threading.Lock()

    def check(self):
        with self.lock:
            now = time.monotonic()
            while self.calls and now - self.calls[0] >= DAY:
                self.calls.popleft()
            if len(self.calls) >= self.per_day:
                raise ToolError(f"Daily limit of {self.per_day} calls reached. Try again later.")
            if sum(now - t < 60 for t in self.calls) >= self.per_minute:
                raise ToolError(f"Limit of {self.per_minute} calls per minute reached. "
                                "Wait a minute and try again.")
            self.calls.append(now)


class Backend:
    """Holds the model and the Zilliz session. Calls run one at a time."""

    def __init__(self, model, limiter):
        self.model, self.limiter = model, limiter
        self.session = None
        self.lock = threading.Lock()

    def run(self, name, operation):
        """Run operation(session), reconnecting and retrying once if it fails.

        Logs how long Zilliz took, including the network and any cluster resume.
        """
        for attempt in (1, 2):
            started = time.perf_counter()
            try:
                if self.session is None:
                    self.session = open_session()
                    log.info("%s: connected to Zilliz in %.3fs", name,
                             time.perf_counter() - started)
                    started = time.perf_counter()
                rows = operation(self.session)
                log.info("%s: Zilliz %.3fs, %d passages", name,
                         time.perf_counter() - started, len(rows))
                return rows
            except Exception:
                log.exception("%s: Zilliz call failed after %.3fs (attempt %d of 2)", name,
                              time.perf_counter() - started, attempt)
                self.close()
        raise ToolError("The Wikipedia search backend is unavailable. Try again later.")

    def search(self, question, limit):
        self.limiter.check()
        with self.lock:
            started = time.perf_counter()
            vector = embed(self.model, question)
            log.info("search_wikipedia: embedding %.3fs", time.perf_counter() - started)
            return self.run("search_wikipedia", lambda session: find_passages(session, vector, limit))

    def article(self, article_id, start, count):
        self.limiter.check()
        ids = ", ".join(f'"{article_id}_{n}"' for n in range(start, start + count))
        with self.lock:
            rows = self.run("get_article", lambda session: session.query(
                collection_name=COLLECTION, filter=f"id in [{ids}]", limit=count,
                output_fields=OUTPUT_FIELDS, timeout=TIMEOUT))
        passages = [{name: row[name] for name in OUTPUT_FIELDS} for row in rows]
        return sorted(passages, key=lambda p: int(p["id"].rsplit("_", 1)[1]))

    def close(self):
        session, self.session = self.session, None
        if session is not None:
            try:
                session.close()
            except Exception:
                log.warning("Could not close the Zilliz session", exc_info=True)


class BearerAuth:
    """ASGI middleware that rejects requests without the right token."""

    def __init__(self, app, token):
        self.app = app
        self.expected = f"Bearer {token}".encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            given = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(given, self.expected):
                response = JSONResponse({"error": "unauthorized"}, status_code=401,
                                        headers={"WWW-Authenticate": "Bearer"})
                await response(scope, receive, send)
                return
        elif scope["type"] == "websocket":
            # The server offers no WebSocket endpoint, so refuse the handshake.
            await send({"type": "websocket.close", "code": 1008})
            return
        await self.app(scope, receive, send)


def build_server(backend):
    mcp = MCPServer("wikipedia-search", instructions=(
        "Semantic search over English Wikipedia (June 2024 snapshot). Base answers on the "
        "returned passages and cite their URLs. Calls are rate limited and cost money, so "
        "avoid repeating similar searches."))

    @mcp.tool()
    def search_wikipedia(
        question: Annotated[str, Field(min_length=1, max_length=1000,
                                       description="Question or topic, in natural language")],
        limit: Annotated[int, Field(ge=1, le=20, description="Number of passages")] = 5,
    ) -> list[dict]:
        """Find English Wikipedia passages by meaning, best match first.

        Returns id, title, url, text and score for each passage. To read more of an
        article, pass the part of the id before "_" to get_article.
        """
        return backend.search(question, limit)

    @mcp.tool()
    def get_article(
        article_id: Annotated[str, Field(pattern=r"^[0-9]{1,12}$", description=(
            'The part of a passage id before "_", e.g. "4650" for "4650_0"'))],
        start: Annotated[int, Field(ge=0, le=100_000, description="First passage number")] = 0,
        count: Annotated[int, Field(ge=1, le=30, description="Number of passages")] = 10,
    ) -> list[dict]:
        """Read consecutive passages of one article, in order.

        An empty list means the article does not exist or has no passages from start on.
        """
        return backend.article(article_id, start, count)

    return mcp


def setting(name, default):
    value = os.environ.get(name, "").strip() or str(default)
    if not value.isdigit() or int(value) < 1:
        raise SystemExit(f"{name} in .env must be a whole number of 1 or more")
    return int(value)


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    token = os.environ.get("MCP_AUTH_TOKEN", "").strip()
    if len(token) < 32:
        raise SystemExit("Set MCP_AUTH_TOKEN in .env to at least 32 characters (see .env.example)")
    limiter = RateLimiter(setting("MCP_RATE_PER_MINUTE", 10), setting("MCP_RATE_PER_DAY", 50))

    backend = Backend(SentenceTransformer(MODEL_ID), limiter)
    # Plain JSON instead of SSE, because Cloudflare quick tunnels do not support SSE.
    # With a localhost host, the SDK also rejects requests whose Host header is not local.
    app = build_server(backend).streamable_http_app(json_response=True, stateless_http=True,
                                                    host=HOST)
    try:
        uvicorn.run(BearerAuth(app, token), host=HOST, port=PORT)
    finally:
        backend.close()


if __name__ == "__main__":
    main()
