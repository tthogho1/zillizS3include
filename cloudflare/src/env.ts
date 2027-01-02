import type { CallLimiter } from "./limiter";

export interface Env {
  AI: Ai;
  LIMITER: DurableObjectNamespace<CallLimiter>;
  RATE_PER_MINUTE: number;
  RATE_PER_DAY: number;
  ZILLIZ_API_KEY: string;
  ZILLIZ_PROJECT_ENDPOINT: string;
  ZILLIZ_CLUSTER_ID: string;
}
