import test from "node:test";
import assert from "node:assert/strict";
import {crc32,deflateRawSync} from "node:zlib";
import {inspect} from "../src/protocol.mjs";
import {cleanZip,readZip,MAX_ZIP} from "../src/archive.mjs";
import {env,fixture,zip} from "./fixtures.mjs";
import handler from "../src/handler.mjs";

test("reject oversized or missing lengths without reading the stream or accessing storage",async ()=>{
  for(const [size,status] of [["262145",413],["0",411],["1073741824",413]]) {
    const req = new Request("https://collector.example/v1/reports",{method:"POST",
      headers:{"content-length":size,"content-type":"application/zip"},body:"unread"});
    const reply = await handler.fetch(req,env);
    assert.equal(reply.status,status);
    assert.equal(req.bodyUsed,false);
  }
});

test("one compressed report, canonical object key and no mode confusion",()=>{
  const report=inspect(zip(),env);
  assert.match(report.key,/^wtp\/4\.2\.1\/u_1{32}\/s_2{32}\/r_3{32}\/human-T000209-T000214-b_4{32}\.zip$/);
  assert.deepEqual(inspect(report.body,env),report);
  assert.equal(report.sharing,"operator");
  assert.doesNotThrow(()=>inspect(zip({mode:"autonomous",launch:"batch",actors:{0:"ai",1:"ai"}}),env));
  assert.doesNotThrow(()=>inspect(zip({mode:"mixed",launch:"mixed",actors:{0:"mixed",1:"ai"}}),env));
  assert.throws(()=>inspect(zip({mode:"autonomous"}),env));
});
test("reject non-consent schema, path components, free text and unknown mod",()=>{
  for(const item of [{notice:"v0"},{unknown:1},{mod:"../wtp"},{version:"4.1"},{actors:{0:"Joe"}},{user:"bob@example.com"},{save:".."},
    {start:214},{sharing:"public"},{schema:2},{original:200},{batch:"0".repeat(34)},{build:"dev"},{coverage:"user"}]) {
    assert.throws(()=>inspect(zip(item),env));
  }
});
test("missing and zero differ, bad rows never enter storage",()=>{
  const parts=fixture();
  const y=parts["yield.tsv"];
  assert.equal(readZip(inspect(zip(),env).body)["yield.tsv"],y);
  for (const bad of [y.replace("YIELD_FOOD","YIELD_UNKNOWN"),y.replace("stock","login"),y.replace("YIELD_FOOD\t0","YIELD_FOOD\t=1"),y.replace("0123456789abcdef","aaaaaaaaaaaaaaaa"),y+y.slice(y.indexOf("\n")+1)]) {
    assert.throws(()=>inspect(cleanZip({...parts,"yield.tsv":bad}),env));
  }
});
test("fail closed on malformed archive, unsupported compression, trailing data and CRC errors",()=>{
  const z=zip();
  for(const data of [z.subarray(0,35),Buffer.concat([z,Buffer.from("x")]),Buffer.alloc(MAX_ZIP+1)]) assert.throws(()=>readZip(data));
  for (const offset of [0,6,8,14,18,22,26,28,30,44,z.length-1,z.length-7]) {
    const bad=Buffer.from(z);bad[offset]^=1;assert.throws(()=>readZip(bad));
  }
});
test("bound DEFLATE expansion even when claimed sizes are small",()=>{
  // Forge an inconsistent length for the first member while preserving directory layout.
  const big=Buffer.alloc(500000,65);
  const c=deflateRawSync(big);
  const z=zip();
  const old=z.readUInt32LE(18), delta=c.length-old, offset=43;
  const altered=Buffer.concat([z.subarray(0,offset),c,z.subarray(offset+old)]);
  const end=altered.length-22;
  const dir=altered.readUInt32LE(end+16)+delta;
  altered.writeUInt32LE(dir,end+16);
  altered.writeUInt32LE(c.length,18);
  altered.writeUInt32LE(c.length,dir+20);
  altered.writeUInt32LE(crc32(big),14);
  altered.writeUInt32LE(crc32(big),dir+16);
  assert.throws(()=>readZip(altered),e=>e.code==="ERR_BUFFER_TOO_LARGE");
});
