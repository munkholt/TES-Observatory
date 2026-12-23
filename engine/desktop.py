"""Windows desktop guards and the one transaction shared by all game processes."""
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from catalog import check_installation, GAME_NAME, GAME, MOD, SLOT, digest, read, require, write

OWNER = "Graphics"  # Registered Engine role in Coordination/slot.py
LOGS = {"init.log", "resmgr.log", "PythonErr2.log", "xml.log"}
WB = "Saves/WorldBuilder/WBQuickSave.ColonizationWBSave"


def desktop_paths():
    check_installation()
    docs = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, docs):
        raise OSError("Cannot locate Documents")
    suffix = Path("My Games") / GAME_NAME
    return Path(docs.value) / suffix, Path(os.environ["LOCALAPPDATA"]) / suffix / "Profiles/Default Profile.pfl"


def ps(code):
    p = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command",
                        "$ErrorActionPreference='Stop'\n" + code], capture_output=True,
                       text=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    require(p.returncode == 0, "Desktop check failed " + p.stderr[:300])
    return p.stdout.strip()


def guard(children=(), wait=False):
    while True:
        info = json.loads(ps("""
        $session = (Get-Process -Id $PID).SessionId
        $all = Get-Process
        @{desktop=[bool]($all | Where-Object {$_.ProcessName -eq 'explorer' -and $_.SessionId -eq $session})
          wow=[bool]($all | Where-Object {$_.ProcessName -match '^(wow|world of warcraft)'})
          games=@($all | Where-Object {$_.ProcessName -match '^(colonization|civ4)'} | ForEach-Object Id)
        } | ConvertTo-Json -Compress
        """))
        require(info["desktop"], "Desktop not visible. Run in the real interactive Windows session.")
        if not info["wow"]:
            break
        if not wait:
            raise RuntimeError("WoW is open. No live actions.")
        print("WoW detected. Deferring desktop work until it closes.", flush=True)
        time.sleep(30)
    ids = {p.pid for p in children if p.poll() is None}
    require(set(info["games"]) <= ids, "Unrelated game session found. Leave it untouched.")


def verify_dll(proc, dest):
    require(proc.poll() is None, "Game exited during loading")
    dll = ps("(Get-Process -Id %d).Modules | Where-Object ModuleName -eq 'CvGameCoreDLL.dll' | "
             "ForEach-Object FileName" % proc.pid)
    require(Path(dll) == dest / "Assets/CvGameCoreDLL.dll", "Loaded a different DLL")
    return dll


def launch(job, home, dest):
    check_installation()
    require(not any(c in str(home) for c in ' "\t'), "The private INI requires a simple path")
    env = dict(os.environ, USERPROFILE=str(home), TES_JOB=str(home), TES_MOD=dest.name,
               TES_BUILD=job["build"], TES_FIRST=str(job["start"]), TES_TURNS=str(job["turns"]),
               TES_PLAYER=str(job.get("player", 0)), TES_SEED=str(job.get("seed", 421)),
               TES_TOWN=str(job.get("town", -1)))
    env.pop("TES_P_TRIAL", None)
    exe = GAME / "Colonization.exe"
    # Colonization consumes the rest of the line as the mod name without literal quotes.
    command = '"%s" mod="%s" multiple ini=%s' % (exe, dest.name, home / "CivilizationIV.ini")
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = subprocess.SW_HIDE
    return subprocess.Popen(command, executable=str(exe), cwd=GAME, env=env, startupinfo=startup,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def owned(run):
    return (SLOT.exists() and (run / "slot.json").is_file()
            and read(SLOT) == read(run / "slot.json") and read(SLOT)["owner"] == OWNER
            and read(SLOT)["task"] == "TES simulator " + run.name)


def claim(run):
    guard()
    subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("slot.py")), "claim", OWNER,
                    "TES simulator " + run.name], check=True)
    write(run / "slot.json", read(SLOT))
    require(owned(run), "Reservation changed")


def release(run):
    require(owned(run), "Refusing to release another session")
    subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("slot.py")), "release", OWNER], check=True)


def linked(path):
    return path.is_symlink() or path.is_junction()


def discard(target, parent, expected):
    require(target == parent / expected and target.resolve() == parent.resolve() / expected
            and not linked(target), "Unsafe cleanup target")
    for base, dirs, files in os.walk(target):
        require(not any(linked(Path(base) / f) for f in dirs + files), "Linked item in private files")
    shutil.rmtree(target)


def remove_mod(home, name):
    require(re.fullmatch(r"TES[0-9a-f]{6}([0-9a-f]{8})?", name), "Unexpected private mod name")
    target = MOD.parent / name
    if target.exists():
        require((target / ".engine-trial").read_text(encoding="ascii") == str(home), "Mod ownership changed")
        discard(target, MOD.parent, name)


def tracked(profile, player):
    files = {"player": player}
    for path in [profile / "CivilizationIV.ini", profile / "CivilizationIV.ini.bak",
                 *(profile / "Saves").rglob("*"), *(profile / "Logs").glob("*")]:
        if path.is_file():
            files["user/" + path.relative_to(profile).as_posix()] = path
    for path in [*MOD.glob("*.ini*"), MOD / "UserSettings.txt", MOD / "Assets/CvGameCoreDLL.dll",
                 MOD / "Assets/Python/CvEventManager.py"]:
        files["mod/" + path.relative_to(MOD).as_posix()] = path
    return files


def snapshot(run, profile, player):
    backup = run / "before"
    backup.mkdir()
    hashes = {}
    for name, file in tracked(profile, player).items():
        dest = backup / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, dest)
        hashes[name] = digest(dest)
        require(digest(file) == hashes[name], "Shared files changed during backup")
    write(run / "before.json", hashes)


def autosave_paths(run, profile):
    auto = profile / "Saves/single/auto"
    parked = auto.with_name("EngineBackup-" + run.name)
    for path in (auto, parked):
        require(not linked(path) and path.resolve() == path, "Unexpected autosave path")
    return auto, parked


def isolate_autosaves(run, profile):
    """Loading T0 rotates autosaves even at AutoSaveInterval=0. Park once per session."""
    require(owned(run) and (run / "before.json").is_file(), "Missing slot or snapshot")
    auto, parked = autosave_paths(run, profile)
    marker = run / "autosaves.json"
    if marker.exists():
        require(parked.is_dir() and auto.is_dir(), "Autosave isolation interrupted")
        return
    require(auto.is_dir() and not parked.exists(), "Unexpected autosave folder")
    write(marker, dict(original=str(auto), backup=str(parked)))
    auto.rename(parked)
    auto.mkdir()


def restore_autosaves(run, profile, mods):
    marker = run / "autosaves.json"
    if not marker.exists():
        return
    auto, parked = autosave_paths(run, profile)
    require(owned(run) and read(marker) == dict(original=str(auto), backup=str(parked)),
            "Autosave ownership changed")
    if not parked.exists():
        return  # Interrupted before the rename or after restoration. Full snapshot check follows.
    require(parked.is_dir(), "Missing original autosave rotation")
    if auto.exists():
        for file in auto.iterdir():
            require(file.is_file() and not linked(file) and file.name.startswith("AutoSave_")
                    and file.suffix == ".ColonizationSave", "Unexpected autosave output")
            with file.open("rb") as stream:
                header = stream.read(64)
            require(any(header[8:].startswith(("Mods\\" + mod + "\\").encode("ascii")) for mod in mods),
                    "Unrelated autosave. Retain both folders for review")
            archive = run / "changed/autosaves" / file.name
            archive.parent.mkdir(parents=True, exist_ok=True)
            if not archive.exists():
                with archive.open("xb") as out, file.open("rb") as src:
                    shutil.copyfileobj(src, out)
            require(digest(file) == digest(archive), "Autosave changed during archival")
            file.unlink()
        auto.rmdir()
    parked.rename(auto)


def restore(run, profile, player):
    """Only restore known game output paths. Never replace changed manual saves or settings."""
    original = read(run / "before.json")
    files = tracked(profile, player)
    restored = []
    unexpected = []
    for name in sorted(set(original) | set(files)):
        file = files.get(name)
        if file and digest(file) == original.get(name):
            continue
        if not file or name not in {"user/Logs/" + n for n in LOGS} | {"user/" + WB} or linked(file):
            unexpected.append(name)
            continue
        saved = run / "before" / name
        # Preserve unexpected or new output even if the simulator is interrupted during cleanup.
        after = run / "changed" / name
        after.parent.mkdir(parents=True, exist_ok=True)
        if not after.exists():
            shutil.copy2(file, after)
        require(digest(file) == digest(after), "Shared file changed again during recovery")
        if name in original:
            require(digest(saved) == original[name], "Snapshot mismatch")
            shutil.copy2(saved, file)
            require(digest(file) == original[name], "Restoration failed")
        else:
            file.unlink()
        restored.append(name)
    result = dict(checked=len(original), restored=restored, unexpected=unexpected)
    write(run / "restoration.json", result)
    require(not unexpected, "Shared changes need review. Originals retained in " + str(run / "before"))
    discard(run / "before", run, "before")
    return result
