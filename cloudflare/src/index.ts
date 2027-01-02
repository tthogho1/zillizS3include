import { McpServer } from "@modelcontextprotocol/server";
import { createMcpHandler } from "agents/mcp/server";
import type { Env } from "./env";
import page from "./page.html";
import { search, SearchError, searchInput, searchOutput, usage } from "./search";

export { CallLimiter } from "./limiter";

function createServer(env: Env): McpServer {
  const server = new McpServer(
    { name: "wikipedia-search", version: "1.0.0" },
    {
      instructions:
        "Semantic search over English Wikipedia (June 2024 snapshot). Results are unedited " +
        "passages; cite their URLs. Searches are limited and cost money, so avoid repeating " +
        "similar ones.",
    },
  );
  server.registerTool(
    "search_wikipedia",
    {
      description:
        "Find English Wikipedia passages by meaning, best match first. Returns the original " +
        "text, score, title and url of each passage, and how long the search took.",
      inputSchema: searchInput,
      outputSchema: searchOutput,
      annotations: { readOnlyHint: true },
    },
    async (input) => {
      try {
        const output = await search(env, input);
        return {
          content: [{ type: "text", text: JSON.stringify(output) }],
          structuredContent: output,
        };
      } catch (error) {
        if (!(error instanceof SearchError)) throw error;
        return { content: [{ type: "text", text: error.message }], isError: true };
      }
    },
  );
  return server;
}

async function handleSearch(request: Request, env: Env): Promise<Response> {
  if (request.method !== "POST") {
    return Response.json({ error: "use POST" }, { status: 405, headers: { Allow: "POST" } });
  }
  const input = searchInput.safeParse(await request.json().catch(() => undefined));
  if (!input.success) {
    const problems = input.error.issues.map((i) => [...i.path, i.message].join(": "));
    return Response.json({ error: problems.join("; ") }, { status: 400 });
  }
  try {
    return Response.json(await search(env, input.data));
  } catch (error) {
    if (!(error instanceof SearchError)) throw error;
    return Response.json({ error: error.message }, { status: error.status });
  }
}

/** The test page. */
function testPage(): Response {
  const nonce = crypto.randomUUID();
  return new Response(page.replaceAll("__NONCE__", nonce), {
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy":
        `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; ` +
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      "Referrer-Policy": "no-referrer",
      "X-Content-Type-Options": "nosniff",
    },
  });
}

// Everything here is public on purpose: there is no login, and the call limits in
// limiter.ts are what caps the cost of the Zilliz cluster.
export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    if (pathname === "/" && request.method === "GET") return testPage();
    switch (pathname) {
      case "/search":
        return handleSearch(request, env);
      case "/usage":
        return Response.json(await usage(env), { headers: { "Cache-Control": "no-store" } });
      case "/mcp":
        return createMcpHandler(() => createServer(env), { corsOptions: false })(
          request,
          env,
          ctx,
        );
      default:
        return Response.json({ error: "not found" }, { status: 404 });
    }
  },
} satisfies ExportedHandler<Env>;
