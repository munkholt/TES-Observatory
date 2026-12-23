import spec from "../schema.json" with { type: "json" };
import { check, readZip, cleanZip } from "./archive.mjs";

const yields = new Set(spec.yields);
const id = /^[a-f0-9]{32}$/;
const version = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,39}$/;
// Check numbers directly against a delimited row to avoid allocating 100k cells per batch.
const numericCell = String.raw`(?:\t(?:0|-?[1-9]\d{0,9})?)`;
const rowPrefix = String.raw`^(0|[1-9]\d{0,2})\t([0-9a-f]{16})`;
const matchers = {
  city:new RegExp(rowPrefix+"\\t(0|[1-9][0-9]{0,6})"+numericCell+"{"+(spec.fields.city.length-1)+"}$"),
  yield:new RegExp(rowPrefix+"\\t(YIELD_[A-Z0-9_]+)"+numericCell+"{"+spec.fields.yield.length+"}$")
};
const keys = "schema mod version observatory build user save run batch mode launch start end notice sharing coverage actors original mapSize speed difficulty seedPolicy".split(" ").sort();
const integer = (n,limit=100000) => Number.isSafeInteger(n) && n >= 0 && n <= limit;
const validSlot = n => /^(0|[1-9]\d{0,2})$/.test(n) && +n <= 255;
const controls = new Set(["human","ai","mixed","unknown"]);

function metadata(m,env) {
  check(m && typeof m === "object" && keys.join() === Object.keys(m).sort().join());
  for (const f of ["user","save","run","batch"]) check(typeof m[f] === "string" && id.test(m[f]));
  check(m.schema === spec.schema && m.mod === env.MOD_ID && typeof m.mod === "string" && /^[a-z0-9][a-z0-9_-]{0,39}$/.test(m.mod));
  check(typeof m.version === "string" && version.test(m.version) && env.MOD_VERSIONS.split(",").includes(m.version));
  check(typeof m.observatory === "string" && /^\d{1,4}\.\d{1,4}\.\d{1,4}$/.test(m.observatory));
  check(typeof m.build === "string" && /^[0-9a-f]{8,64}$/.test(m.build));
  check(m.notice === env.NOTICE && typeof m.notice === "string" && /^v\d{1,5}$/.test(m.notice));
  check(["operator","tes-approved"].includes(m.sharing));
  check(["own","all"].includes(m.coverage));
  check(["human","autonomous","mixed"].includes(m.mode));
  check(["normal","observer","batch","mixed"].includes(m.launch));
  check(["fixed","saved","reload","unknown"].includes(m.seedPolicy));
  check(integer(m.start) && integer(m.end) && m.start < m.end && m.end - m.start <= 200);
  for (const k of ["speed","mapSize","difficulty"]) check(m[k] === null || integer(m[k],255));
  check(m.actors && typeof m.actors === "object" && !Array.isArray(m.actors));
  for (const [slot,control] of Object.entries(m.actors)) check(validSlot(slot) && controls.has(control));
  check(integer(m.original,255) && Object.hasOwn(m.actors,m.original));
  const owner=m.actors[m.original];
  if (m.mode === "human") check(owner === "human" && m.launch === "normal");
  if (m.mode === "autonomous") check(owner === "ai" && ["observer","batch"].includes(m.launch) && !Object.values(m.actors).includes("human"));
  if (m.mode === "mixed") check(owner === "mixed" && m.launch === "mixed");
}

function tables(parts,m) {
  const cities = new Set();
  for (const kind of ["city","yield"]) {
    const market = kind === "yield";
    const fields = ["owner","colony",...(market?["code"]:[]),...spec.fields[kind]];
    const data = parts[kind+".tsv"];
    check(data.endsWith("\n"));
    let pos = data.indexOf("\n") + 1;
    check(data.slice(0,pos-1) === fields.join("\t"));
    let count = 0;
    const seen = new Set();
    while(pos < data.length) {
      const next = data.indexOf("\n",pos);
      check(next-pos <= 512 && ++count <= (market ? 18000 : 512));
      const match = matchers[kind].exec(data.slice(pos,next));
      pos = next + 1;
      check(match && Object.hasOwn(m.actors,match[1]));
      check(m.coverage === "all" || Number(match[1]) === m.original);
      const town = match[1]+"."+match[2];
      if (market) check(cities.has(town) && yields.has(match[3]));
      else {
        check(integer(Number(match[3]),1000000));
        cities.add(town);
      }
      const key = market ? town+"."+match[3] : town;
      check(!seen.has(key));
      seen.add(key);
    }
    check(count>0);
  }
}

export function inspect(bytes,env) {
  const parts=readZip(bytes);
  const m=JSON.parse(parts["manifest.json"]);
  metadata(m,env);
  tables(parts,m);
  const canonical=Object.fromEntries(keys.map(k=>[k,m[k]]));
  parts["manifest.json"]=JSON.stringify(canonical);
  const turn = n=>String(n).padStart(6,"0");
  const key=[m.mod,m.version,"u_"+m.user,"s_"+m.save,"r_"+m.run,
    m.mode+"-T"+turn(m.start)+"-T"+turn(m.end)+"-b_"+m.batch+".zip"].join("/");
  return {key,body:cleanZip(parts),sharing:m.sharing};
}
