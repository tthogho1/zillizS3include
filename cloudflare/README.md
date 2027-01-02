# Wikipedia search on Cloudflare

A Cloudflare Worker that searches the `wikipedia_en` collection in Zilliz. It embeds questions with BGE-M3 on Workers AI, the same model that made the stored vectors, and returns the original passages. No AI rewrites or summarises them.

| Endpoint | For | Returns |
|---|---|---|
| `GET /usage` | Checking the limit | Searches used and left in the last 24 hours |
| `/` | Trying it in a browser | A test page for both endpoints below |
| `POST /search` | Your own apps, `curl` | JSON only |
| `/mcp` | MCP clients such as Claude Code | The same JSON, from the `search_wikipedia` tool |

An assistant that uses the MCP tool normally writes its own answer from the passages. Use `/search` when you want only the JSON.

## Use

```bash
curl https://<worker address>/search \
  -H "Content-Type: application/json" \
  -d '{"question": "what is a black hole", "limit": 5}'
```

```json
{"results": [{"text": "A black hole is a region...", "score": 0.7068, "title": "Black hole", "url": "https://en.wikipedia.org/wiki/Black%20hole"}], "timing": {"embedding_ms": 120, "zilliz_ms": 1400}}
```

`timing` is how long the embedding and the Zilliz search took, in milliseconds, including the network. The numbers above are only an example.

`question` is 1-1,000 characters. `limit` is 1-20, default 5. Errors look like `{"error": "..."}`, with status 400 (bad input), 429 (limit reached) or 502 (search failed).

```bash
claude mcp add --transport http wikipedia-cloudflare https://<worker address>/mcp
```

### Test page

Open `https://<worker address>/` (or `http://localhost:8787/` for local runs). It shows how many searches are left. Searches from the page count towards the limits and cost; "List MCP tools" does not.

## Set up

Needs Node.js 22.19 or later. The collection must already exist (see [create_collection.py](../wikipedia/create_collection.py)).

```bash
npm install
npx wrangler login
cp .dev.vars.example .dev.vars    # then fill in the values
npm run dev                       # http://localhost:8787
```

Local runs use the real Workers AI and Zilliz.

## Deploy

```bash
npx wrangler deploy --secrets-file .dev.vars
```

This uploads the values in `.dev.vars` as encrypted secrets.

## Access

**There is no login.** Anyone who knows the address can search, which uses the paid Zilliz cluster. The limits below are the only cap on that cost, so raise them with care. The Worker can only search: it cannot change data, and it never returns the Zilliz key.

## Limits and cost

Every search uses the paid Zilliz cluster, so searches are limited to 10 per minute and 50 per 24 hours across all clients. Change `RATE_PER_MINUTE` and `RATE_PER_DAY` in [wrangler.jsonc](wrangler.jsonc) and deploy again. Deploying does not reset the counts.

Logs show how long the embedding and the Zilliz search took, not the questions. See them with `npx wrangler tail`.

## Test

```bash
npm test
npm run typecheck
```

Tests use fake Workers AI and Zilliz responses, so they cost nothing.
