// Constrained ZIP profile. Never extract paths or trust a member's length or name.
// Only accept three fixed members, DEFLATE, a single directory and no extras or trailers.
import { Buffer } from "node:buffer";
import { crc32, inflateRawSync, deflateRawSync } from "node:zlib";

export const MAX_ZIP = 256 * 1024;
const members = [["manifest.json", 2048], ["city.tsv", 65536], ["yield.tsv", 1536 * 1024]];
export class Invalid extends Error {}
export function check(ok) { if (!ok) throw new Invalid("invalid report"); }

export function readZip(bytes) {
  const b = Buffer.from(bytes);
  const end = b.length - 22;
  check(end > 0 && b.length <= MAX_ZIP && b.readUInt32LE(end) === 0x06054b50);
  check(!b.readUInt32LE(end+4) && !b.readUInt16LE(end+20));
  check(b.readUInt16LE(end+8) === members.length && b.readUInt16LE(end+10) === members.length);
  const dir = b.readUInt32LE(end+16);
  check(dir + b.readUInt32LE(end+12) === end);
  let p = dir, offset = 0;
  const result = {};
  for (const [name, maximum] of members) {
    check(p + 46 + name.length <= end && b.readUInt32LE(p) === 0x02014b50);
    check(b.readUInt32LE(p+42) === offset && b.readUInt16LE(p+34) === 0);
    check(b.readUInt16LE(p+28) === name.length && b.readUInt32LE(p+30) === 0);
    check(b.subarray(p+46,p+46+name.length).equals(Buffer.from(name)));
    check(b.readUInt16LE(p+8) === 0 && b.readUInt16LE(p+10) === 8);
    const kind = b.readUInt16LE(p+40) & 0xf000;
    check(kind === 0 || kind === 0x8000);
    const size = b.readUInt32LE(p+24), len = b.readUInt32LE(p+20);
    const start = offset + 30 + name.length;
    check(size > 0 && size <= maximum && len > 0 && start + len <= dir);
    check(b.readUInt32LE(offset) === 0x04034b50 && !b.readUInt16LE(offset+28));
    check(b.subarray(offset+4,offset+28).equals(b.subarray(p+6,p+30)));
    check(b.subarray(offset+30,start).equals(Buffer.from(name)));
    const part = b.subarray(start,start+len);
    const plain = inflateRawSync(part,{maxOutputLength: size});
    check(plain.length === size && crc32(plain) === b.readUInt32LE(p+16));
    // Reject non-ASCII, embedded NULs, CR and any control characters except LF/TAB.
    const text = plain.toString("latin1");
    check(!/[^\x20-\x7e\n\t]/.test(text));
    result[name] = text;
    p += 46 + name.length;
    offset = start + len;
  }
  check(offset === dir && p === end);
  return result;
}

// Rebuild rather than retain untrusted compressed bytes, metadata, or hidden payloads.
export function cleanZip(parts) {
  const files = [], entries = [];
  let pos = 0;
  for (const [name, maximum] of members) {
    const bytes = Buffer.from(parts[name]);
    check(bytes.length && bytes.length <= maximum);
    const compressed = deflateRawSync(bytes, { level: 1 });
    const h = Buffer.alloc(30+name.length);
    h.writeUInt32LE(0x04034b50);
    h.writeUInt16LE(20,4);
    h.writeUInt16LE(8,8);
    h.writeUInt16LE(33,12); // 1980-01-01
    h.writeUInt32LE(crc32(bytes),14);
    h.writeUInt32LE(compressed.length,18);
    h.writeUInt32LE(bytes.length,22);
    h.writeUInt16LE(name.length,26);
    h.write(name,30);
    const c = Buffer.alloc(46+name.length);
    c.writeUInt32LE(0x02014b50);
    c.writeUInt16LE(20,4);
    h.copy(c,6,4,30);
    c.writeUInt32LE(pos,42);
    c.write(name,46);
    files.push(h,compressed);
    entries.push(c);
    pos += h.length + compressed.length;
  }
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50);
  end.writeUInt16LE(members.length,8);
  end.writeUInt16LE(members.length,10);
  end.writeUInt32LE(entries.reduce((n,a)=>n+a.length,0),12);
  end.writeUInt32LE(pos,16);
  const out = Buffer.concat([...files,...entries,end]);
  check(out.length <= MAX_ZIP);
  return out;
}
