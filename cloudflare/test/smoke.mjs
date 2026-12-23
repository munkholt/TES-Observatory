import {Miniflare,convertV4MiniflareOptions as local} from "miniflare";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {env,zip} from "./fixtures.mjs";
import {inspect} from "../src/protocol.mjs";
import {readZip} from "../src/archive.mjs";

process.env.WRANGLER_SEND_METRICS="false";
process.env.WRANGLER_LOG_PATH="scratch/wrangler.log";
process.env.WRANGLER_HIDE_BANNER="true";
execFileSync(process.execPath,["node_modules/wrangler/bin/wrangler.js","deploy","--dry-run","--outdir","scratch/bundle"]);
const config=JSON.parse(readFileSync("wrangler.jsonc","utf8"));
assert.equal(config.vars.INTAKE,"off");
assert.equal(config.workers_dev,false);
assert.equal(config.preview_urls,false);
const opts={
  compatibilityDate:config.compatibility_date,
  compatibilityFlags:config.compatibility_flags,
  modules:true,scriptPath:"scratch/bundle/worker.js",
  r2Buckets:["REPORTS"],ratelimits:{THROTTLE:{namespace_id:"9821",simple:{limit:30,period:60}}},
  durableObjects:{QUOTA:{className:"IntakeQuota",useSQLite:true}},
  bindings:{...config.vars,INTAKE:"on",DAILY_REQUESTS:"5"}
};
const mf=new Miniflare(local({...opts,cf:false}));
try {
  const send=async (bytes,want,overrides={})=>{
    const r=await mf.dispatchFetch("https://collector.example/v1/reports",{method:"POST",body:bytes,headers:{"Content-Type":"application/zip"},...overrides});
    const result=await r.text();
    assert.equal(r.status,want,result);
    console.log(want,result);
  };
  const b=process.argv[2] ? readFileSync(process.argv[2]) : zip();
  const report=inspect(b,env);
  const bucket=await mf.getR2Bucket("REPORTS");
  await send(b,405,{method:"GET",body:undefined});
  // The oversized request is tested directly in protocol.test.mjs before body reads.
  await send(b,415,{headers:{"Content-Type":"text/plain"}});
  await send(Buffer.from("invalid"),422);
  await send(zip({mod:"other"}),422);
  await send(zip({name:"private"}),422);
  assert.equal((await bucket.list()).objects.length,0);
  await send(b,201);
  await send(b,200);
  const item=await bucket.get(report.key);
  assert(item);
  assert.deepEqual(readZip(await item.arrayBuffer()),readZip(report.body));
  if(!process.argv[2]) await send(zip({sharing:"tes-approved"}),409);
  else await send(b,200);
  assert.equal((await bucket.list()).objects.length,1);
  const batch=n=>zip({batch:String(n).padStart(32,"b")});
  const replies=await Promise.all([1,2,3,4].map(async n=>{
    const r=await mf.dispatchFetch("https://collector.example/v1/reports",{method:"POST",body:batch(n),headers:{"Content-Type":"application/zip"}});
    await r.text();
    return r.status;
  }));
  assert.deepEqual(replies.sort(),[201,201,429,429]);
  assert.equal((await bucket.list()).objects.length,3);
  await mf.setOptions(local({...opts,cf:false,bindings:{...opts.bindings,DAILY_BYTES:"1"}}));
  await send(batch(8),429);
  await mf.setOptions(local({...opts,cf:false,bindings:config.vars}));
  await send(b,503);
  console.log("PASS local Worker, simulated R2, SQLite quota, concurrency and pause");
} finally {await mf.dispose()}
