"""Opt-in Observatory sidecar helpers. Python 3.12+, outside the game's Python.

No CLI, discovery, network on import, or background task. The host supplies
fresh consent and starts drain() on a background worker, never on a game turn.
"""
from __future__ import annotations

import csv
from .food import check_food, FIELDS
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import time
import urllib.error
import urllib.request
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

SPEC = json.loads((Path(__file__).resolve().parents[1] / "schema.json").read_text(encoding="utf-8"))
CODES = set(SPEC["yields"])
MAX_ZIP = 256 * 1024
LIMITS = {"manifest.json":2048, "city.tsv":65536, "yield.tsv":1536*1024}
ID = re.compile(r"[0-9a-f]{32}")
MOD = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
VERSION = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,39}")
URL = re.compile(r"https://[a-z0-9][a-z0-9.-]{0,240}[a-z0-9]/v1/reports")
KEYS = set("schema mod version observatory build user save run batch mode launch start end notice sharing coverage actors original mapSize speed difficulty seedPolicy".split())


def new_id():
    return secrets.token_hex(16)


def require(ok):
    if not ok:
        raise ValueError("Invalid or incompatible research input")


def numeric(value):
    require(value == "" or re.fullmatch(r"0|-?[1-9][0-9]{0,9}", value))
    return value


def make_report(source, meta):
    """Build a bounded ZIP in memory from one closed, positive-duration economy TSV.

    source is an open text stream (utf-8-sig, newline=''). meta contains the
    trusted run metadata. Never derive control, scope or a consent grant from a path.
    """
    require(set(meta) == KEYS and meta["schema"] == SPEC["schema"])
    require(MOD.fullmatch(meta["mod"]) and VERSION.fullmatch(meta["version"]))
    for key in ["user","save","run","batch"]:
        require(ID.fullmatch(meta[key]))
    require(re.fullmatch(r"[0-9a-f]{8,64}", meta["build"]))
    require(re.fullmatch(r"v[0-9]{1,5}", meta["notice"]))
    require(re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,4}\.[0-9]{1,4}", meta["observatory"]))
    require(0 <= meta["start"] < meta["end"] <= 100000 and meta["end"] - meta["start"] <= 200)
    require(meta["sharing"] in ("operator","tes-approved"))
    require(meta["coverage"] in ("own","all") and meta["seedPolicy"] in ("fixed","saved","reload","unknown"))
    for k in ("mapSize","speed","difficulty"):
        require(meta[k] is None or (type(meta[k]) is int and 0 <= meta[k] <= 255))
    for k,v in meta["actors"].items():
        require(re.fullmatch(r"0|[1-9][0-9]{0,2}",k) and int(k) <= 255 and v in ("human","ai","mixed","unknown"))
    owner = meta["actors"][str(meta["original"])]
    require(type(meta["original"]) is int and (
        (meta["mode"] == "human" and owner == "human" and meta["launch"] == "normal") or
        (meta["mode"] == "autonomous" and owner == "ai" and meta["launch"] in ("observer","batch")
         and "human" not in meta["actors"].values()) or
        (meta["mode"] == "mixed" and owner == "mixed" and meta["launch"] == "mixed")))
    rows = csv.DictReader(source, delimiter="\t")
    require(rows.fieldnames and len(set(rows.fieldnames)) == len(rows.fieldnames))
    require({"kind","owner","city_id","founded","start","end","scope","code","food_missing","population","stock"}.issubset(rows.fieldnames))
    out = {}
    seen = set()
    for kind,fields in SPEC["fields"].items():
        out[kind] = ["\t".join(["owner","colony"]+(["code"] if kind=="yield" else [])+fields)]
    for i,row in enumerate(rows):
        require(None not in row and None not in row.values())
        require(row["start"] == str(meta["start"]) and row["end"] == str(meta["end"]) and row["scope"] == meta["coverage"])
        kind = row["kind"]
        if i == 0:
            require(kind == "report")
            continue
        require(kind != "report")
        if kind not in out:
            continue
        slot = row["owner"]
        require(slot in meta["actors"] and (meta["coverage"]=="all" or slot==str(meta["original"])))
        require(row["city_id"].isdigit() and row["founded"].isdigit())
        # Save-scoped in-game identifiers only. No account data, player or town labels.
        key = "|".join([meta["save"],slot,row["city_id"],row["founded"]]).encode("ascii")
        colony = hashlib.sha256(key).hexdigest()[:16]
        fields = [slot, colony]
        if kind=="yield":
            require(row["code"] in CODES)
            fields.append(row["code"])
        else:
            require(row["population"].isdigit())
            # Compact fixtures and legacy sources may have no sampling group.
            if any(k in row for k in FIELDS if k != "food_missing"):
                require(all(k in row for k in FIELDS))
                check_food(row)
        require(tuple(fields) not in seen)
        seen.add(tuple(fields))
        fields.extend(numeric(row.get(k,"")) for k in SPEC["fields"][kind])
        line = "\t".join(fields)
        require(len(line) <= 512 and len(out[kind]) <= (18000 if kind=="yield" else 512))
        out[kind].append(line)
    require(all(len(lines)>1 for lines in out.values()))
    require(all(key[:2] in seen for key in seen if len(key)==3))
    files = {"manifest.json": json.dumps(meta,sort_keys=True,separators=(",",":"))}
    files.update({k+".tsv":"\n".join(lines)+"\n" for k,lines in out.items()})
    result = io.BytesIO()
    with ZipFile(result,"w",allowZip64=False) as archive:
        for name,value in files.items():
            raw=value.encode("ascii")
            require(len(raw)<=LIMITS[name])
            info=ZipInfo(name,(1980,1,1,0,0,0))
            archive.writestr(info,raw,compress_type=ZIP_DEFLATED,compresslevel=6)
    require(result.tell()<=MAX_ZIP)
    return result.getvalue()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(url, data):
    """HTTPS only. Never follow a redirect with player data."""
    require(URL.fullmatch(url))
    request=urllib.request.Request(url,data=data,headers={"Content-Type":"application/zip","User-Agent":"Observatory/1"})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=12) as response:
            status=json.loads(response.read(256)).get("status")
            if (response.status,status) in ((201,"stored"),(200,"duplicate")):
                return "ack"
    except urllib.error.HTTPError as e:
        e.close()
        if e.code in (408,429) or e.code >= 500:
            return "retry"
        return "rejected"
    except (OSError,ValueError,AttributeError):
        pass
    return "retry"


def destination(policy,meta):
    """Return a queue partition only for current consent. Rotate epoch on re-opt-in."""
    if not policy:
        return None
    if not URL.fullmatch(policy.get("url","")) or not ID.fullmatch(policy.get("epoch","")):
        return None
    if not all(policy.get(k)==meta[k] for k in ("mod","notice","user")):
        return None
    mode=meta["mode"]
    if mode not in ("human","autonomous","mixed"):
        return None
    if mode in ("human","mixed") and policy.get("human") is not True:
        return None
    if mode in ("autonomous","mixed") and policy.get("autonomous") is not True:
        return None
    if meta["sharing"]=="tes-approved" and policy.get("share_with_tes") is not True:
        return None
    return hashlib.sha256((policy["url"]+"|"+policy["epoch"]).encode()).hexdigest()[:32]


def enqueue(folder, policy, source, meta, max_pending=64*1024*1024):
    """Use a private spool per mod/profile and one writer. Never search report history."""
    tag=destination(policy,meta)
    if not tag:
        return "disabled"
    data=make_report(source,meta)
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    checksum = hashlib.sha256(data).hexdigest()
    prefix = tag + "-" + meta["batch"] + "-"
    name = folder / (prefix + checksum + ".packet")
    if any(folder.glob(prefix+"*.packet")):
        require(name.is_file() and not name.is_symlink() and name.read_bytes()==data)
        return "queued"
    if sum(f.stat().st_size for f in folder.glob("*.packet"))+len(data)>max_pending:
        return "full"
    tmp=name.with_suffix(".partial-"+new_id())
    try:
        with tmp.open("xb") as f:
            f.write(data)
        os.replace(tmp,name)
    finally:
        tmp.unlink(missing_ok=True)
    return "queued"


def drain(folder, current_policy, transport=post, limit=8):
    """Single background consumer. None means explicit withdrawal. On settings read
    failures the callback must raise to keep files queued. Retry on the next pass.
    """
    counts={k:0 for k in ("discarded","ack","rejected","retry")}
    for path in sorted(Path(folder).glob("*.packet")):
        if not re.fullmatch("[a-f0-9]{32}-[a-f0-9]{32}-[a-f0-9]{64}[.]packet",path.name) or path.is_symlink():
            continue
        with path.open("rb") as f:
            raw=f.read(MAX_ZIP+1)
        if len(raw)>MAX_ZIP or hashlib.sha256(raw).hexdigest()!=path.stem.split("-")[-1]:
            path.unlink()
            counts["rejected"]+=1
            continue
        with ZipFile(io.BytesIO(raw)) as z:
            require(z.getinfo("manifest.json").file_size<=LIMITS["manifest.json"])
            meta=json.loads(z.read("manifest.json"))
        policy=current_policy()
        if destination(policy,meta)!=path.name[:32]:
            path.unlink()
            counts["discarded"]+=1
            continue
        if limit<=0 or path.stat().st_mtime>time.time():
            continue
        outcome=transport(policy["url"],raw)
        counts[outcome]+=1
        limit-=1
        if outcome=="retry":
            later=time.time()+3600+secrets.randbelow(300)
            os.utime(path,(later,later))
            limit=0
        else:
            path.unlink()
    return counts
