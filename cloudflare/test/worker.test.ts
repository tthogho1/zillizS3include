import { createExecutionContext, env as testEnv, reset } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Env } from "../src/env";
import worker from "../src/index";

const ROW = {
  text: "A black hole is…",
  distance: 0.70684,
  title: "Black hole",
  url: "https://en.wikipedia.org/wiki/Black%20hole",
  __virtual_pk__: 1,
};
const RESULT = { text: ROW.text, score: 0.7068, title: ROW.title, url: ROW.url };
const TIMING = { embedding_ms: expect.any(Number), zilliz_ms: expect.any(Number) };
const UNAVAILABLE = "The Wikipedia search backend is unavailable. Try again later.";

const aiRun = vi.fn();
const zilliz = vi.fn<typeof fetch>();

function makeEnv(overrides: Partial<Env> = {}): Env {
  return {
    LIMITER: (testEnv as unknown as Env).LIMITER,
    AI: { run: aiRun } as unknown as Ai,
    RATE_PER_MINUTE: 10,
    RATE_PER_DAY: 50,
    ZILLIZ_API_KEY: "zilliz-key",
    ZILLIZ_PROJECT_ENDPOINT: "https://zilliz.example",
    ZILLIZ_CLUSTER_ID: "cluster-1",
    ...overrides,
  };
}

function call(path: string, init: RequestInit = {}, env = makeEnv()) {
  const request = new Request<unknown, IncomingRequestCfProperties>(
    `https://wikipedia-search.example.workers.dev${path}`,
    init as RequestInit<IncomingRequestCfProperties>,
  );
  return worker.fetch(request, env, createExecutionContext());
}

const post = (body: unknown, env?: Env) =>
  call("/search", { method: "POST", body: JSON.stringify(body) }, env);

async function rpc(method: string, params: object, env?: Env) {
  const response = await call(
    "/mcp",
    {
      method: "POST",
      headers: {
        Host: "wikipedia-search.example.workers.dev",
        "Content-Type": "application/json",
        Accept: "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-06-18",
      },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    },
    env,
  );
  expect(response.status).toBe(200);
  // MCP allows a reply to be plain JSON or a one-message event stream.
  const text = await response.text();
  const body = JSON.parse(text.match(/^data: (.*)$/m)?.[1] ?? text);
  return body as { result: any; error?: any };
}

beforeEach(() => {
  aiRun.mockReset().mockResolvedValue({ data: [new Array(1024).fill(0.1)] });
  zilliz.mockReset().mockImplementation(async () => Response.json({ code: 0, data: [ROW] }));
  vi.stubGlobal("fetch", zilliz);
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(async () => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  await reset();
});

describe("test page", () => {
  it("contains no secrets", async () => {
    const response = await call("/");
    const html = await response.text();
    expect(response.status).toBe(200);
    expect(html).toContain("Wikipedia search test");
    for (const secret of ["zilliz-key", "zilliz.example", "cluster-1"]) {
      expect(html).not.toContain(secret);
    }
    const nonce = response.headers.get("Content-Security-Policy")!.match(/'nonce-([^']+)'/)![1];
    expect(html.split(`nonce="${nonce}"`)).toHaveLength(3);
  });
});

describe("/search", () => {
  it("returns only text, score, title and url", async () => {
    const response = await post({ question: " what is a black hole " });
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ results: [RESULT], timing: TIMING });

    expect(aiRun).toHaveBeenCalledWith("@cf/baai/bge-m3", { text: ["what is a black hole"] });
    const [url, init] = zilliz.mock.calls[0];
    expect(String(url)).toBe(
      "https://zilliz.example/v2/vectordb/entities/search?cluster_id=cluster-1",
    );
    expect(JSON.parse(init!.body as string)).toMatchObject({
      dbName: "wikipedia",
      collectionName: "wikipedia_en",
      limit: 5,
    });
  });

  it("reports how long each step took", async () => {
    const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
    aiRun.mockImplementation(async () => {
      await wait(30);
      return { data: [new Array(1024).fill(0.1)] };
    });
    zilliz.mockImplementation(async () => {
      await wait(90);
      return Response.json({ code: 0, data: [ROW] });
    });
    const { timing } = await (await post({ question: "x" })).json<any>();
    expect(timing.embedding_ms).toBeGreaterThanOrEqual(25);
    expect(timing.embedding_ms).toBeLessThan(85);
    expect(timing.zilliz_ms).toBeGreaterThanOrEqual(85);
  });

  it.each([
    {},
    { question: "  " },
    { question: "x".repeat(1001) },
    { question: "x", limit: 0 },
    { question: "x", limit: 21 },
    { question: "x", limit: 1.5 },
  ])("rejects bad input %#", async (body) => {
    expect((await post(body)).status).toBe(400);
    expect(aiRun).not.toHaveBeenCalled();
  });

  it("rejects invalid JSON, other methods and unknown paths", async () => {
    expect((await call("/search", { method: "POST", body: "{" })).status).toBe(400);
    expect((await call("/search")).status).toBe(405);
    expect((await call("/other")).status).toBe(404);
  });

  it.each([
    ["error code with HTTP 200", () => Response.json({ code: 65535, message: "secret detail" })],
    ["HTTP error", () => new Response("secret detail", { status: 500 })],
    ["invalid JSON", () => new Response("secret detail")],
  ])("hides details of a Zilliz %s", async (_, reply) => {
    zilliz.mockImplementation(async () => reply());
    const response = await post({ question: "x" });
    expect(response.status).toBe(502);
    expect(await response.json()).toEqual({ error: UNAVAILABLE });
  });

  it("does not search when the embedding fails or has the wrong size", async () => {
    aiRun.mockRejectedValueOnce(new Error("secret detail"));
    expect((await post({ question: "x" })).status).toBe(502);
    aiRun.mockResolvedValueOnce({ data: [[1, 2, 3]] });
    expect((await post({ question: "x" })).status).toBe(502);
    expect(zilliz).not.toHaveBeenCalled();
  });
});

describe("limits", () => {
  it("applies the per-minute limit to both endpoints together", async () => {
    const env = makeEnv({ RATE_PER_MINUTE: 2 });
    expect((await post({ question: "x" }, env)).status).toBe(200);
    const args = { name: "search_wikipedia", arguments: { question: "x" } };
    expect((await rpc("tools/call", args, env)).result.isError).toBeFalsy();
    expect((await post({ question: "x" }, env)).status).toBe(429);
    const refused = (await rpc("tools/call", args, env)).result;
    expect(refused.isError).toBe(true);
    expect(refused.content[0].text).toContain("per minute");
    expect(aiRun).toHaveBeenCalledTimes(2);
  });

  it("frees calls after a minute and after a day", async () => {
    const limiter = makeEnv().LIMITER.getByName("clock");
    const minute = 60_000;
    expect(await limiter.take(1, 2, 0)).toBeNull();
    expect(await limiter.take(1, 2, minute - 1)).toContain("per minute");
    expect(await limiter.take(1, 2, minute)).toBeNull();
    expect(await limiter.take(1, 2, 10 * minute)).toContain("24 hours");
    expect(await limiter.take(1, 2, 24 * 60 * minute)).toBeNull();
  });
});

describe("/usage", () => {
  const usage = async (env?: Env) => (await call("/usage", {}, env)).json<any>();

  it("counts searches, and checking it costs nothing", async () => {
    const env = makeEnv({ RATE_PER_DAY: 2 });
    const full = { limit: 2, used: 0, remaining: 2, available_at: null };
    expect(await usage(env)).toEqual(full);
    expect(await usage(env)).toEqual(full);
    await post({ question: "x" }, env);
    expect(await usage(env)).toMatchObject({ used: 1, remaining: 1, available_at: null });
    await post({ question: "x" }, env);
    const empty = await usage(env);
    expect(empty).toMatchObject({ used: 2, remaining: 0 });
    const hours = (Date.parse(empty.available_at) - Date.now()) / 3_600_000;
    expect(hours).toBeGreaterThan(23.9);
    expect(hours).toBeLessThanOrEqual(24);
    expect((await post({ question: "x" }, env)).status).toBe(429);
  });
});

describe("/mcp", () => {
  it("lists one read-only tool", async () => {
    const body = await rpc("tools/list", {});
    expect(body.result.tools.map((t: any) => t.name)).toEqual(["search_wikipedia"]);
    expect(body.result.tools[0].annotations.readOnlyHint).toBe(true);
  });

  it("returns the same results as /search", async () => {
    const body = await rpc("tools/call", {
      name: "search_wikipedia",
      arguments: { question: "black hole" },
    });
    expect(body.result.structuredContent).toEqual({ results: [RESULT], timing: TIMING });
    expect(JSON.parse(body.result.content[0].text)).toEqual({ results: [RESULT], timing: TIMING });
  });

  it("rejects bad input without searching", async () => {
    const body = await rpc("tools/call", {
      name: "search_wikipedia",
      arguments: { question: "x", limit: 99 },
    });
    expect(body.error ?? body.result.isError).toBeTruthy();
    expect(aiRun).not.toHaveBeenCalled();
  });
});
