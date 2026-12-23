"""Inputs and private staging for local TES simulations. No installed files are edited."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct
import uuid

HERE = Path(__file__).resolve().parent
import os
SETTINGS = HERE.parent / "settings.json"
CONFIG = json.loads(SETTINGS.read_text(encoding="utf-8-sig")) if SETTINGS.exists() else {}
LIGHT = "WeThePeople-4.2.1"
MOD = Path(CONFIG.get("mod", LIGHT))
GAME = MOD.parents[1] if MOD.is_absolute() and len(MOD.parents) > 1 else Path(".")
ROOT = Path(CONFIG.get("data", "unconfigured"))
SLOT = Path(os.environ["LOCALAPPDATA"]) / "TES-Observatory" / "live-game.json"
BUILDS = {"observatory": ("overlay", "c40d1e0252e0b43d0c24ed756c2c908fae796da3fe2bd9f78d2aab7fa6349c37")}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    tmp = path.with_suffix("." + uuid.uuid4().hex + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def patch_ini(raw, changes):
    text = raw.decode("latin1")
    for key, value in changes.items():
        text, count = re.subn("^" + re.escape(key) + r" *= *[^\r\n]*",
                              lambda _: key + " = " + str(value), text, flags=re.MULTILINE)
        require(count == 1, "Missing or duplicate INI setting " + key)
    return text.encode("latin1")


def save_copy(data, old, new):
    header = ("Mods\\" + old + "\\").encode("ascii")
    require(len(new) == len(old) and re.fullmatch("[A-Za-z0-9_-]+", new), "Invalid private name")
    require(len(data) > 32 and struct.unpack_from("<I", data, 4)[0] == len(header)
            and data[8:8+len(header)] == header, "Save belongs to a different mod")
    return data[:13] + new.encode("ascii") + data[13+len(old):]


def validate(job):
    require(isinstance(job, dict), "Each job must be an object")
    require(set(job) <= {"build", "start", "turns", "seed", "player", "town", "save", "exclusive", "label"},
            "Unknown job option")
    require(job.get("build") in BUILDS, "Unknown build")
    for key, lo, hi in (("start", 0, 100000), ("turns", 1, 200), ("player", 0, 63),
                        ("seed", 0, 2147483647), ("town", -1, 2147483647)):
        if key in job or key in ("start", "turns"):
            require(type(job.get(key)) is int and lo <= job[key] <= hi, "Invalid " + key)
    require(type(job.get("exclusive", False)) is bool, "exclusive must be true or false")
    require(isinstance(job.get("label", ""), str) and re.fullmatch(r"[a-zA-Z0-9_. -]{0,60}", job.get("label", "")),
            "Use a short plain label")
    if "save" in job:
        require(isinstance(job["save"], str) and not job["save"].startswith(("\\", "/"))
                and re.match(r"^[A-Za-z]:[\\/]", job["save"])
                and job["save"].lower().endswith(".colonizationsave"), "Expected an absolute local save path")
    return job


def check_base(base, expected):
    found = set()
    for tree in ("Assets/Python", "Assets/XML", "PrivateMaps"):
        for file in (base / tree).rglob("*"):
            if file.is_file() and not file.name.startswith("."):
                rel = file.relative_to(base).as_posix()
                require(rel in expected, "Unexpected stock file " + rel)
                raw = file.read_bytes().replace(b"\r\n", b"\n")
                require(hashlib.sha256(raw).hexdigest() == expected[rel], "Modified stock file " + rel)
                found.add(rel)
    require(found == expected.keys(), "Missing stock files " + str(sorted(expected.keys() - found)[:3]))


GAME_NAME = "Civilization IV Colonization"


def check_installation():
    # The executable derives its My Games suffix from the installation directory.
    # An alias would bypass Engine's profile, log and autosave protection.
    exe = GAME / "Colonization.exe"
    require(GAME.is_absolute() and GAME.name == GAME_NAME and GAME.resolve() == GAME
            and exe.is_file() and exe.resolve() == exe and not exe.is_symlink(),
            "Use a real installation folder named Civilization IV Colonization")


def inputs(job):
    check_installation()
    validate(job)
    require(SETTINGS.is_file(), "Copy settings.example.json to settings.json and edit the local paths")
    require(MOD.is_absolute() and MOD.name == LIGHT and MOD.parent.name.lower() == "mods"
            and MOD.resolve() == MOD, "Select a real Mods/WeThePeople-4.2.1 installation")
    require(ROOT.is_absolute() and ROOT.drive == MOD.drive and ROOT.parent.is_dir()
            and ROOT.resolve() == ROOT and re.fullmatch(r"[A-Za-z]:[\\/][A-Za-z0-9._\\/-]+", str(ROOT))
            and len(str(ROOT)) <= 80 and ".." not in ROOT.parts and not ROOT.is_relative_to(GAME),
            "Use a short local data folder on the game drive outside the installation. Create its parent first.")
    for file in ("Colonization.exe", "tbb.dll", "tbbmalloc.dll"):
        require((GAME / file).is_file(), "Missing " + file)
    for file in ("Assets/CvGameCoreDLL.dll", LIGHT + ".ini", "UserSettings.txt"):
        require((MOD / file).is_file(), "Start clean WTP once first. Missing " + file)
    for tree in ("Assets", "PrivateMaps"):
        root = MOD / tree
        require(root.is_dir() and not root.is_symlink() and not root.is_junction(), "Missing or linked " + tree)
        for folder, dirs, files in os.walk(root, onerror=raise_io):
            for name in dirs + files:
                p = Path(folder) / name
                require(not p.is_symlink() and not p.is_junction(), "Linked asset " + name)
                require(p.suffix.lower() not in (".dll", ".pyd") or p == MOD / "Assets/CvGameCoreDLL.dll",
                        "Unexpected binary " + name)
    folder, pin = BUILDS[job["build"]]
    manifest = HERE / "inputs.json"
    require(digest(manifest) == pin, "Changed input manifest")
    files = read(manifest)
    require(digest(HERE / "engine_hook.inc") == files["hook"], "Changed Engine hook")
    package = HERE.parent / folder
    for name, checksum in files["overlay"].items():
        require(digest(package / name) == checksum, "Bad overlay " + name)
    save = Path(job.get("save", CONFIG.get("save", "")))
    require(save.is_absolute() and re.fullmatch("[a-zA-Z]:", save.drive)
            and save.is_file() and save.suffix.lower() == ".colonizationsave", "Select an absolute local save")
    with save.open("rb") as f:
        save_copy(f.read(64), LIGHT, "X" * len(LIGHT))
    check_base(MOD, files["base"])
    return dict(base=str(MOD), package=str(package), original=LIGHT, overlay=files["overlay"],
                save=str(save), save_sha256=digest(save), manifest_sha256=pin,
                ini_sha256=digest(MOD / (LIGHT + ".ini")), settings_sha256=digest(MOD / "UserSettings.txt"))


def raise_io(error):
    raise error


def insert(file, event, code):
    raw = file.read_bytes()
    nl = b"\r\n" if b"\r\n" in raw else b"\n"
    anchor = (event + ":").encode("ascii") + nl
    require(raw.count(anchor) == 1, "Missing or duplicate hook " + event)
    file.write_bytes(raw.replace(anchor, anchor + nl.join(s.encode("ascii") for s in code.splitlines()) + nl))


def instrument(dest, name):
    py = dest / "Assets/Python"
    shutil.copyfile(HERE / "engine_hook.inc", py / "TesEngineReplay.py")
    for event, call in (("onInit", "init()"), ("onLoadGame", "ready(self)"), ("onGameStart", "ready(self)"),
                        ("onBeginGameTurn", "begin(argsList[0])"), ("onEndGameTurn", "end(argsList[0])")):
        insert(py / "CvEventManager.py", "\tdef " + event + "(self, argsList)",
               "\t\timport TesEngineReplay\n\t\tTesEngineReplay." + call)
    insert(py / "EntryPoints/CvWBInterface.py", "def writeDesc(argsList)",
           "\timport TesEngineReplay\n\targsList = (TesEngineReplay.world_path(argsList[0]),)")


def stage(job, home, dest, cfg, profile, player):
    check_installation()
    src, package = Path(cfg["base"]), Path(cfg["package"])
    require(not dest.exists() and dest.parent == MOD.parent, "Private mod already present")
    dest.mkdir()
    (dest / ".engine-trial").write_text(str(home), encoding="ascii")
    for tree in ("Assets", "PrivateMaps"):
        shutil.copytree(src / tree, dest / tree)
    check_base(dest, read(HERE / "inputs.json")["base"])
    for relative, checksum in cfg["overlay"].items():
        shutil.copyfile(package / relative, dest / relative)
        require(digest(dest / relative) == checksum, "Corrupt overlay copy")
    (dest / (dest.name + ".ini")).write_bytes(patch_ini(
        (MOD / (LIGHT + ".ini")).read_bytes(), {"Name": dest.name, "NoCustomAssets": 1, "NoCustomArt": 1}))
    shutil.copyfile(src / "UserSettings.txt", dest / "UserSettings.txt")
    require(digest(dest / "UserSettings.txt") == cfg["settings_sha256"], "Settings changed")
    instrument(dest, dest.name)
    save = home / "input.ColonizationSave"
    data = Path(cfg["save"]).read_bytes()
    require(hashlib.sha256(data).hexdigest() == cfg["save_sha256"], "Input changed after submission")
    save.write_bytes(save_copy(data, cfg["original"], dest.name))
    ini = patch_ini((profile / "CivilizationIV.ini").read_bytes(),
                    dict(Mod="Mods\\" + dest.name + "\\", GameType="spLoad", QuickStart=1, FileName=save,
                         FullScreen=0, ScreenWidth=1024, ScreenHeight=768, AutoSaveInterval=0,
                         MaxAutoSaves=500, AudioEnable=0, NoIntroMovie=1, LoggingEnabled=0,
                         DisableCaching=1, DisableFileCaching=1, HidePythonExceptions=1))
    (home / "CivilizationIV.ini").write_bytes(ini)
    pfl = home / "AppData/Local/My Games/Civilization IV Colonization/Profiles/Default Profile.pfl"
    pfl.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(player, pfl)
    write(home / "inputs.json", dict(cfg, mod=dest.name, input_sha256=digest(save),
                                     hook_sha256=digest(HERE / "engine_hook.inc")))
