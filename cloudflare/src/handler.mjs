import { MAX_ZIP } from "./archive.mjs";
import { inspect } from "./protocol.mjs";

function reply(status,code,retry) {
  const headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"};
  if(retry) headers["Retry-After"]=String(retry);
  return Response.json({status:code},{status,headers});
}

export default {
  async fetch(req,env) {
    const url=new URL(req.url);
    if (url.protocol!=="https:" || url.pathname!=="/v1/reports" || url.search) return reply(404,"unknown");
    if (req.method!=="POST") return reply(405,"post_only");
    if (env.INTAKE!=="on") return reply(503,"paused",3600);
    if (req.headers.get("content-type")!=="application/zip" || req.headers.has("content-encoding")) return reply(415,"zip_required");
    const length=Number(req.headers.get("content-length"));
    if (!Number.isSafeInteger(length)||length<=0) return reply(411,"length_required");
    if (length>MAX_ZIP) return reply(413,"too_large");
    try {
      // Only a transient edge key. Neither the IP nor request headers enter R2.
      const gate=await env.THROTTLE.limit({key:req.headers.get("CF-Connecting-IP") || "unknown"});
      if(!gate.success) return reply(429,"slow_down",60);
      let report;
      try {
        const bytes=await req.arrayBuffer();
        if (length!==bytes.byteLength) return reply(400,"bad_length");
        report=inspect(bytes,env);
      } catch {
        return reply(422,"invalid_report");
      }
      const {key,body,sharing}=report;
      const ledger=env.QUOTA.get(env.QUOTA.idFromName("intake-v1"));
      if (!await ledger.reserve(body.byteLength)) return reply(429,"budget",3600);
      const digest=await crypto.subtle.digest("SHA-256",body);
      const hash=Array.from(new Uint8Array(digest),n=>n.toString(16).padStart(2,"0")).join("");
      const result=await env.REPORTS.put(key,body,{
        onlyIf:{etagDoesNotMatch:"*"},
        httpMetadata:{contentType:"application/zip",cacheControl:"private, no-store"},
        customMetadata:{sha256:hash,scope:sharing}
      });
      if(result) return reply(201,"stored");
      const prior=await env.REPORTS.head(key);
      if(!prior) return reply(503,"retry",60);
      return prior.customMetadata?.sha256===hash ? reply(200,"duplicate") : reply(409,"batch_conflict");
    } catch {
      return reply(503,"retry",60);
    }
  }
};
