import { z } from "zod";
import type { Env } from "./env";
import type { Usage } from "./limiter";

// The stored vectors were made with BGE-M3, so questions must use the same model.
const MODEL = "@cf/baai/bge-m3";
const DIMENSIONS = 1024;
const DATABASE = "wikipedia";
const COLLECTION = "wikipedia_en";
const TIMEOUT_MS = 60_000; // a suspended cluster needs several seconds to resume

export const searchInput = z.object({
  question: z.string().trim().min(1).max(1000).describe("Question or topic, in natural language"),
  limit: z.number().int().min(1).max(20).default(5).describe("Number of passages"),
});

export const searchOutput = z.object({
  results: z.array(
    z.object({ text: z.string(), score: z.number(), title: z.string(), url: z.string() }),
  ),
  timing: z
    .object({ embedding_ms: z.number(), zilliz_ms: z.number() })
    .describe("Milliseconds spent on each step, including the network"),
});

export type SearchInput = z.infer<typeof searchInput>;
export type SearchOutput = z.infer<typeof searchOutput>;

/** An error whose message is safe to show to clients. */
export class SearchError extends Error {
  constructor(
    readonly status: 429 | 502,
    message: string,
  ) {
    super(message);
  }
}

interface ZillizResponse {
  code: number;
  message?: string;
  data?: { text: string; distance: number; title: string; url: string }[];
}

async function embed(env: Env, question: string): Promise<number[]> {
  const output = (await env.AI.run(MODEL, { text: [question] })) as { data?: number[][] };
  const vector = output.data?.[0];
  if (vector?.length !== DIMENSIONS) {
    throw new Error(`expected ${DIMENSIONS} dimensions, got ${vector?.length}`);
  }
  return vector;
}

async function findPassages(
  env: Env,
  vector: number[],
  limit: number,
): Promise<SearchOutput["results"]> {
  const url = new URL("/v2/vectordb/entities/search", env.ZILLIZ_PROJECT_ENDPOINT);
  // On-demand queries must name their cluster here; it is not part of the body.
  url.searchParams.set("cluster_id", env.ZILLIZ_CLUSTER_ID);
  const response = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.ZILLIZ_API_KEY}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      dbName: DATABASE,
      collectionName: COLLECTION,
      annsField: "embedding",
      data: [vector],
      limit,
      outputFields: ["text", "title", "url"],
    }),
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
  if (!response.ok) throw new Error(`Zilliz returned HTTP ${response.status}`);
  // Zilliz reports most errors with HTTP 200 and a non-zero code.
  const body = await response.json<ZillizResponse>();
  if (body.code !== 0 || !body.data) {
    throw new Error(`Zilliz returned code ${body.code}: ${body.message}`);
  }
  return body.data.map(({ text, distance, title, url }) => ({
    text,
    score: Math.round(distance * 10_000) / 10_000,
    title,
    url,
  }));
}

/** Runs one step and returns its result and duration. Logs the time, never what was asked. */
async function timed<T>(name: string, step: Promise<T>): Promise<[T, number]> {
  const started = Date.now();
  try {
    const result = await step;
    const ms = Date.now() - started;
    console.log(`${name}: ${ms}ms`);
    return [result, ms];
  } catch (error) {
    console.error(`${name} failed after ${Date.now() - started}ms:`, error);
    throw new SearchError(502, "The Wikipedia search backend is unavailable. Try again later.");
  }
}

// One counter shared by every client and location.
const limiter = (env: Env) => env.LIMITER.getByName("all");

export function usage(env: Env): Promise<Usage> {
  return limiter(env).usage(env.RATE_PER_DAY);
}

export async function search(env: Env, { question, limit }: SearchInput): Promise<SearchOutput> {
  const refused = await limiter(env).take(env.RATE_PER_MINUTE, env.RATE_PER_DAY);
  if (refused) throw new SearchError(429, refused);
  const [vector, embedding_ms] = await timed("embedding", embed(env, question));
  const [results, zilliz_ms] = await timed("zilliz", findPassages(env, vector, limit));
  return { results, timing: { embedding_ms, zilliz_ms } };
}
