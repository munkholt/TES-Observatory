import { DurableObject } from "cloudflare:workers";
export {default} from "./handler.mjs";

// A single serialized ledger per deployed endpoint. Count attempts, including
// retries and failed writes, before touching R2. Never rely on edge-local rates
// for an account-wide spending limit.
export class IntakeQuota extends DurableObject {
  constructor(ctx, env) {
    super(ctx,env);
    this.sql=ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS admission(id INTEGER PRIMARY KEY, day INTEGER, attempts INTEGER, bytes INTEGER)");
  }
  reserve(size) {
    const day=Math.floor(Date.now()/86400000);
    const maxCount=Number(this.env.DAILY_REQUESTS), maxBytes=Number(this.env.DAILY_BYTES);
    if (!Number.isSafeInteger(maxCount) || !Number.isSafeInteger(maxBytes) || maxCount < 1 || size>maxBytes) return false;
    const prior=this.sql.exec("SELECT day,attempts,bytes FROM admission WHERE id=1").toArray()[0];
    const count=prior?.day===day?prior.attempts:0, bytes=prior?.day===day?prior.bytes:0;
    if (count>=maxCount || bytes+size>maxBytes) return false;
    this.sql.exec("INSERT OR REPLACE INTO admission(id,day,attempts,bytes) VALUES(1,?,?,?)",day,count+1,bytes+size);
    return true;
  }
}
