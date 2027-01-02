import { DurableObject } from "cloudflare:workers";
import type { Env } from "./env";

const MINUTE = 60_000;
const DAY = 24 * 60 * MINUTE;

export interface Usage {
  limit: number;
  used: number;
  remaining: number;
  /** When searching becomes possible again, or null if searches remain. */
  available_at: string | null;
}

/** Counts calls across all clients and locations. Counts survive restarts and deploys. */
export class CallLimiter extends DurableObject<Env> {
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    ctx.storage.sql.exec("CREATE TABLE IF NOT EXISTS calls (at INTEGER NOT NULL)");
  }

  /** Records a call and returns null, or returns why it is refused. */
  take(perMinute: number, perDay: number, now = Date.now()): string | null {
    const sql = this.ctx.storage.sql;
    sql.exec("DELETE FROM calls WHERE at <= ?", now - DAY);
    const { day, minute } = sql
      .exec<{ day: number; minute: number }>(
        "SELECT COUNT(*) AS day, COUNT(CASE WHEN at > ? THEN 1 END) AS minute FROM calls",
        now - MINUTE,
      )
      .one();
    if (day >= perDay) {
      return `Limit of ${perDay} searches in 24 hours reached. Try again later.`;
    }
    if (minute >= perMinute) {
      return `Limit of ${perMinute} searches per minute reached. Wait a minute and try again.`;
    }
    sql.exec("INSERT INTO calls (at) VALUES (?)", now);
    return null;
  }

  /** Reports the 24-hour count without recording a call. */
  usage(perDay: number, now = Date.now()): Usage {
    const { used, oldest } = this.ctx.storage.sql
      .exec<{ used: number; oldest: number | null }>(
        "SELECT COUNT(*) AS used, MIN(at) AS oldest FROM calls WHERE at > ?",
        now - DAY,
      )
      .one();
    const remaining = Math.max(0, perDay - used);
    return {
      limit: perDay,
      used,
      remaining,
      available_at:
        remaining === 0 && oldest !== null ? new Date(oldest + DAY).toISOString() : null,
    };
  }
}
