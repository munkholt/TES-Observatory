"""Bounded Python adaptation of Engine's SaveColumns header.js (24 Dec 2026).
WTP outer v2 / InitCore v3. No game-state decompression or credential fields.
"""
import json
from pathlib import Path
import re
import struct

LIMIT = 65536
LABELS = json.loads(Path(__file__).with_name("wtp.json").read_text(encoding="utf-8"))
STOCK = "WeThePeople-4.2.1"
EXT = ".colonizationsave"


def check(ok):
    if not ok:
        raise ValueError("Unsupported or incomplete WTP header")


def clean(s):
    return re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", " ", s).strip()


def nice(key):
    return key.removeprefix("TAC_").replace("_", " ").title() if key else ""


def year(turn, speed, calendar, mode):
    steps = LABELS["speeds"].get(speed)
    if mode not in (0, 2) or calendar or not steps:
        return None
    months = 0
    for count, step in steps:
        take = min(count, turn)
        months += take * step
        turn -= take
    return LABELS["start"] + (months + turn * step) // 12


class Reader:
    def __init__(self, data):
        self.data = data
        self.pos = 0

    def take(self, n):
        self.pos += n
        check(self.pos <= len(self.data))
        return self.data[self.pos-n:self.pos]

    def num(self, n=1):
        return int.from_bytes(self.take(n), "little")

    def flag(self):
        check(self.num() <= 1)

    def string(self, wide=False, skip=False):
        start = self.pos
        width = 2 if wide else 1
        while self.num(width):
            check(self.pos - start <= 2048)
        if not skip:
            return self.data[start:self.pos-width].decode("utf-16le" if wide else "latin1")

    def xml(self, key, optional=False):
        items = self.table[key]
        i = self.num() - 6 if len(items) <= 250 else struct.unpack("<h", self.take(2))[0]
        if i < 0 and optional:
            return None
        check(0 <= i < len(items))
        return items[i]

    def flags(self, key):
        items = self.table[key]
        width = 1 if len(items) <= 256 else 2
        first, last = self.num(width), self.num(width)
        if (first, last) == (1, 0):
            return []
        check(first <= last < len(items))
        bits = self.num((last - first) // 8 + 1)
        return [items[i] for i in range(first, last+1) if bits & (1 << (i-first))]

    def decode(self):
        n = self.num(4)
        check(n <= 512)
        rev = self.take(n).decode("ascii")
        check(self.num(4) == 3 and self.num(4) == 0)
        length = self.num(4)
        check(self.pos + length == len(self.data) and self.string() == "enumByteSize")
        self.take(self.num())
        self.table = {}
        while key := self.string():
            count = self.num(2)
            check(key not in self.table and 0 < count <= 4096)
            self.table[key] = [self.string() for _ in range(count)]
        mode = self.num()
        check(mode < 12)
        game = clean(self.string(True))
        self.string(True, True)
        self.string(True, True)
        script = clean(self.string(True))
        self.flag()
        world = self.xml("WorldSize")
        climate = self.xml("Cllimate" if "Cllimate" in self.table else "Climate")
        sea, era, speed = self.xml("SeaLevel"), self.xml("Era"), self.xml("GameSpeed")
        self.num()
        calendar = self.num()
        n = self.num(4)
        check(n <= 1024)
        self.take(4 + n)
        victories, options = self.flags("Victory"), self.flags("GameOption")
        for _ in range(6):
            self.flag()
        turn, maximum = self.num(4), self.num(4)
        check(turn <= 1000000)
        self.take(16)
        humans = []
        slot = 0
        while self.pos < len(self.data):
            check(slot < 128)
            player = clean(self.string(True))
            self.string(True, True)
            nation = clean(self.string(True))
            for wide in (True, True, False, False):
                self.string(wide, True)
            civ = self.xml("Civilization", True)
            leader = self.xml("LeaderHead", True)
            self.num()
            level = self.xml("Handicap", True)
            self.xml("PlayerColor", True)
            self.xml("ArtStyle", True)
            status = self.num()
            check(status < 4)
            self.num()
            self.flag()
            self.flag()
            if status == 3:
                humans.append(dict(slot=slot, player=player, level=nice(level),
                                   nation=nation or LABELS["nations"].get(civ, nice(civ)),
                                   leader=LABELS["leaders"].get(leader, nice(leader))))
            slot += 1
        check(slot > 0)
        human = humans[0] if len(humans) == 1 else {}
        reseed = None
        if "NEW_RANDOM_SEED" in self.table["GameOption"]:
            reseed = "On" if "NEW_RANDOM_SEED" in options else "Off"
        return dict(**human, humans=len(humans), format=3, turn=turn, game=game,
                    revision="" if rev == "Unknown Version" else rev, script=script,
                    mode=("Single player", "Multiplayer", "Hot seat", "Play by email")[mode // 3],
                    year=year(turn, speed, calendar, mode), reseed=reseed, speed=nice(speed),
                    world=nice(world), climate=nice(climate), sea=nice(sea), era=nice(era),
                    maximum=maximum or None, options=", ".join(map(nice, options)),
                    victories=", ".join(map(nice, victories)))


def local(path):
    # Reject UNC, devices, alternate streams, symlinks and folder redirects.
    if not re.fullmatch(r"[a-zA-Z]:", path.drive) or not path.is_absolute():
        return False
    if any(":" in p or p == ".." or p.endswith((" ", ".")) for p in path.parts[1:]):
        return False
    return all(not p.is_symlink() and not p.is_junction()
               for p in [*reversed(path.parents), path]) and path.resolve(strict=True) == path


def inspect(path):
    row = dict(file=path.name, folder=str(path.parent), path=path)
    try:
        if path.suffix.casefold() != EXT or not local(path) or not path.is_file():
            raise ValueError("Choose a local, unlinked .ColonizationSave file")
        stat = path.stat()
        row.update(size=stat.st_size, modified=stat.st_mtime_ns, identity=stat.st_ino)
        with path.open("rb", buffering=0) as f:
            version, n = struct.unpack("<II", f.read(8))
            check(version == 2 and n <= 512)
            folder = f.read(n).decode("ascii")
            check(re.fullmatch(r'Mods\\[^\\/:*?"<>|\x00-\x1f]+\\', folder))
            row["mod"] = folder[5:-1]
            check(f.read(28) == bytes(28))
            length, = struct.unpack("<I", f.read(4))
            check(64 <= length and f.tell() + length <= LIMIT and f.tell() + length < stat.st_size)
            body = f.read(length)
            check(len(body) == length)
        row.update(Reader(body).decode(), status="Header read")
    except (UnicodeError, struct.error, KeyError):
        row["status"] = "Unsupported or incomplete WTP header"
    except (OSError, RuntimeError):
        row["status"] = "File unavailable"
    except ValueError as exc:
        row["status"] = str(exc)
    return row


def restriction(row):
    if row["status"] != "Header read":
        return row["status"]
    if row["mod"] != STOCK or row["revision"] not in ("", "4.2.1"):
        return "Requires a save from clean WTP 4.2.1. Open other mods in their own game."
    if row["mode"] != "Single player" or row["humans"] != 1 or row["slot"] > 63:
        return "Requires one identifiable human player in a single-player game."
    if row["turn"] > 100000:
        return "Turn outside the supported range."
    return ""
