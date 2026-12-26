"""Desktop actions. Engine alone stages, launches and manages simulations."""
from dataclasses import dataclass
import os
import shutil
from pathlib import Path
import subprocess
import sys

from header import inspect, restriction, STOCK

KIT = Path(__file__).resolve().parents[1]
ENGINE = KIT / "engine"

# Verified stock runtime in the private 1.0 acceptance fixture. Other builds
# remain browsable and can use the normal in-game Load Game dialog.
STOCK_DLL = "d426686f73329af1a90c20264a884699f4e6e1fefec714eb1819a8b769842ea8"


def engine():
    # Keep offline browsing usable even without settings or a game installation.
    if not (KIT / "settings.json").is_file():
        raise ValueError("Set mod and data in the kit's settings.json, then reopen the browser.")
    if not (ENGINE / "catalog.py").is_file() or not (ENGINE / "simulator.py").is_file():
        raise ValueError("Keep the save browser next to the original Engine folder.")
    if str(ENGINE) not in sys.path:
        sys.path.insert(0, str(ENGINE))
    import catalog
    import simulator
    if catalog.read(catalog.SETTINGS) != catalog.CONFIG:
        raise ValueError("Settings changed. Reopen the browser.")
    return catalog, simulator


def check_idle(c, sim):
    c.require(not c.SLOT.exists(), "Engine slot occupied. Finish the active session or recovery first.")
    sim.desktop.guard()
    require_empty_queue(c, sim)


def require_empty_queue(c, sim, allowed=None):
    for home in sim.all_jobs():
        if home == allowed:
            continue
        c.require(sim.status(home)["state"] in sim.TERMINAL,
                  "This queue has unfinished work. Resolve it in Engine before continuing.")


def job_for(row, turns=5, seed=0, town=-1):
    problem = restriction(row)
    if problem:
        raise ValueError(problem)
    return dict(build="observatory", save=str(row["path"]), start=row["turn"],
                player=row["slot"], exclusive=True, turns=turns, seed=seed, town=town)


@dataclass(frozen=True)
class Review:
    row: dict
    job: dict
    inputs: dict
    simulate: bool
    dll: str

    def summary(self):
        r, j = self.row, self.job
        lines = [str(r["path"]), f'{r["nation"]}   ·   Turn {j["start"]}   ·   Player {j["player"]}',
                 f'{STOCK}   ·   Save revision {r["revision"] or "unknown"}',
                 f'Save SHA-256   {self.inputs["save_sha256"][:16]}…']
        if self.simulate:
            seed = "Use game policy" if j["seed"] == 0 else f'Override with {j["seed"]}'
            town = "Off" if j["town"] < 0 else str(j["town"])
            lines += [f'Observer 1.0   ·   DLL {self.dll[:12]}…',
                      f'{j["turns"]} turns   ·   Seed: {seed}   ·   Freight town: {town}']
        else:
            lines += [f'Stock DLL {self.dll[:12]}…   ·   Ordinary human play',
                      "The game will open a copy. Normal in-game autosave rotation applies."]
        if r["reseed"] != "Off":
            lines.append("Reload can change the random seed. Repeats may differ.")
        if self.simulate:
            lines += ["Engine will close its private game after the trial. Cancelling discards the trial.",
                      "Existing research choices still apply. Keep other games and queues closed.",
                      "", "Allow the AI to take over the copy?"]
        else:
            lines += ["", "Open the copy without starting Observer or recording?"]
        return "\n".join(lines)


def prepare(row, simulate, turns=5, seed=0, town=-1):
    job = job_for(row, turns, seed, town)
    if not simulate and (turns, seed, town) != (5, 0, -1):
        raise ValueError("Observer options only apply to simulation")
    c, sim = engine()
    c.validate(job)
    c.require(inspect(row["path"]) == row, "Save changed. Refresh and select it again.")
    # Use the same clean-install, paths, overlay and save checks for both actions.
    cfg = c.inputs(job)
    for folder in (sim.JOBS, sim.RUNS):
        c.require(folder.resolve() == folder and not sim.desktop.linked(folder), "Linked Engine directory")
    c.require(not row["path"].is_relative_to(c.ROOT), "Choose a manual save outside Engine data.")
    c.require(not row["path"].is_relative_to(c.GAME), "Choose a manual save outside the game installation.")
    c.require(not c.ROOT.is_relative_to(KIT) and not KIT.is_relative_to(c.ROOT),
              "Keep the data directory separate from the kit.")
    if simulate:
        sim.resources.worker_count(1)
        blocked = sim.resources.admission([])["blocked"]
        c.require(not blocked, f"Insufficient {blocked}. Nothing was queued.")
        dll = cfg["overlay"]["Assets/CvGameCoreDLL.dll"]
    else:
        dll = c.digest(c.MOD / "Assets/CvGameCoreDLL.dll")
        c.require(dll == STOCK_DLL, "Unverified stock DLL. Use the game's Load Game dialog.")
        profile, _ = sim.desktop.desktop_paths()
        c.require(not row["path"].is_relative_to(profile / "Saves/single/auto"),
                  "Copy the autosave outside the rotating folder first.")
    check_idle(c, sim)
    return Review(row, job, cfg, simulate, dll)


def recheck(review):
    j = review.job
    current = prepare(review.row, review.simulate, j["turns"], j["seed"], j["town"])
    if current != review:
        raise ValueError("The opening or installation changed. Review it again.")
    return engine()


def play(review):
    """Request a visible, single-instance stock load using a copy of the INI."""
    if review.simulate:
        raise ValueError("Expected a human load")
    c, sim = recheck(review)
    profile, _ = sim.desktop.desktop_paths()
    play_root = c.ROOT / "play"
    c.require(play_root.resolve() == play_root and not sim.desktop.linked(play_root),
              "Refusing a linked play folder")
    home = play_root / sim.new_id()
    home.mkdir(parents=True, exist_ok=False)
    copy = home / "opening.ColonizationSave"
    with review.row["path"].open("rb") as src, copy.open("xb") as dest:
        shutil.copyfileobj(src, dest)
    c.require(c.digest(copy) == review.inputs["save_sha256"], "Opening changed before load")
    ini = home / "CivilizationIV.ini"
    ini.write_bytes(c.patch_ini((profile / ini.name).read_bytes(),
                                dict(Mod="Mods\\" + STOCK + "\\", GameType="spLoad",
                                     QuickStart=1, FileName=copy)))
    # Use Engine's per-user reservation only during startup. The visible game
    # then blocks Engine via desktop.guard like a normal interactive session.
    slot = [sys.executable, "-B", str(ENGINE / "slot.py")]
    owner = sim.desktop.OWNER
    purpose = "Observatory manual load " + home.name

    def reserved():
        if not c.SLOT.exists():
            return False
        held = c.read(c.SLOT)
        return held.get("owner") == owner and held.get("task") == purpose

    subprocess.run([*slot, "claim", owner, purpose], check=True)
    try:
        sim.desktop.guard()
        c.require(reserved(), "Reservation changed")
        exe = c.GAME / "Colonization.exe"
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("TES_")}
        command = '"%s" mod="%s" ini=%s' % (exe, STOCK, ini)
        proc = subprocess.Popen(command, executable=str(exe), cwd=c.GAME, env=env)
        return f"Requested ordinary play (PID {proc.pid}). Check the campaign and turn in game."
    finally:
        if reserved():
            subprocess.run([*slot, "release", owner], check=True)


def progress(home):
    # The in-flight job must keep using its original controller even if
    # settings.json is removed or edited after confirmation.
    import simulator as sim
    state = sim.status(home)
    return f'{state["state"].capitalize()}   {state.get("detail", "")}'.strip()


def cancel(home):
    """Address only the job returned by this browser's submit call."""
    import simulator as sim
    if home != sim.directory(sim.JOBS, home.name):
        raise ValueError("Unexpected job path")
    if sim.status(home)["state"] not in sim.TERMINAL:
        sim.main(["cancel", home.name])


def simulate(review, submitted):
    if not review.simulate:
        raise ValueError("Expected an Observer confirmation")
    c, sim = recheck(review)
    home, = sim.submit([(review.job, review.inputs)])
    try:
        submitted(home)
        require_empty_queue(c, sim, allowed=home)
        code = sim.work(1, only=home)
        state = sim.status(home)
        if state["state"] == "queued":
            raise ValueError(f"{home.name} could not start. Check Engine status and available resources.")
        if state["state"] == "cancelled":
            return "Trial cancelled. No complete comparison.", None
        c.require(code == 0 and state["state"] == "complete",
                  f'{home.name} · {state["state"]} {state.get("detail", "")}. Check Engine status.')
        result = sim.verify(home)
        folder = Path(result["reports"])
        c.require(folder.is_dir() and folder.resolve() == folder
                  and folder.parent == home / "TES Reports", "Unexpected reports path")
        return f'Turns {result["first"]}–{result["last"]}   ·   {result["random_state"]}', folder
    finally:
        # A deferred launch must not become an unattended job later.
        if sim.status(home)["state"] == "queued":
            cancel(home)
