import spec from "../schema.json" with {type:"json"};
import {cleanZip} from "../src/archive.mjs";

export const env={MOD_ID:"wtp",MOD_VERSIONS:"4.2.1",NOTICE:"v1",DAILY_REQUESTS:"30",DAILY_BYTES:"16777216",INTAKE:"on"};
export const fields = (kind)=>["owner","colony",...(kind==="yield"?["code"]:[]),...spec.fields[kind]];
export function fixture(opts={}) {
  const m={schema:1,mod:"wtp",version:"4.2.1",observatory:"0.1.0",build:"223ca00c",
    user:"1".repeat(32),save:"2".repeat(32),run:"3".repeat(32),batch:"4".repeat(32),
    mode:"human",launch:"normal",start:209,end:214,notice:"v1",sharing:"operator",
    actors:{"0":"human","1":"ai"},coverage:"all",original:0,mapSize:3,speed:1,difficulty:2,seedPolicy:"unknown",...opts};
  const items={"manifest.json":JSON.stringify(m)};
  for(const kind of ["city","yield"]) {
    const row={owner:0,colony:"0123456789abcdef",code:"YIELD_FOOD",population:49,food_checks:5,food_missing:2,stock:0};
    items[kind+".tsv"]=fields(kind).join("\t")+"\n"+fields(kind).map(f=>row[f]??"").join("\t")+"\n";
  }
  return items;
}
export const zip=(opts)=>cleanZip(fixture(opts));
