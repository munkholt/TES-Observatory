# Installed only in a private worker. Python 2.4 syntax.
import os
import traceback
from CvPythonExtensions import CyGame, CyGlobalContext

home = os.environ.get("TES_JOB")
waiting = False
running = False
full = False
first = 0
limit = 0


def note(text):
    if not home:
        return
    out = open(os.path.join(home, "events.txt"), "ab")
    try:
        out.write(("%d %s\n" % (os.getpid(), text)).encode("utf-8"))
    finally:
        out.close()


def world_path(path):
    # CvWBDesc appends the WorldBuilder extension itself.
    if home and os.path.splitext(os.path.basename(path))[0].lower() == "wbquicksave":
        return os.path.join(home, "WBQuickSave")
    return path


def init():
    if home:
        note("init " + os.environ["TES_MOD"])


def ready(manager):
    global waiting, full, first, limit
    if not home or waiting:
        return
    waiting = True
    try:
        g = CyGame()
        first = int(os.environ["TES_FIRST"])
        limit = int(os.environ["TES_TURNS"])
        player = int(os.environ["TES_PLAYER"])
        full = os.environ["TES_BUILD"] == "full19v"
        if g.isGameMultiPlayer() or g.getGameTurn() != first or g.getActivePlayer() != player:
            note("error unexpected opening T%d P%d" % (g.getGameTurn(), g.getActivePlayer()))
            return
        if full:
            g.setAIAutoPlay(0)
        else:
            town = int(os.environ["TES_TOWN"])
            if town >= 0:
                c = CyGlobalContext().getPlayer(player).getCity(town)
                if not c or c.isNone():
                    note("error missing observer town")
                    return
        note("ready %d" % first)
        frames = [0]
        calibration = os.path.isfile(os.path.join(home, "calibration.json"))
        rounds = [0]
        def wait_for_start(args):
            global running
            manager.onGameUpdate(args)
            frames[0] += 1
            gate = "run"
            if rounds[0]:
                if g.getAIAutoPlay():
                    return
                gate = "again-%d" % rounds[0]
            if frames[0] < 3 or not os.path.isfile(os.path.join(home, gate)):
                return
            if not calibration:
                manager.EventHandlerMap["gameUpdate"] = manager.onGameUpdate
            try:
                if g.getGameTurn() != first + rounds[0] * limit or g.getActivePlayer() != player:
                    note("error opening advanced before release")
                    manager.EventHandlerMap["gameUpdate"] = manager.onGameUpdate
                    return
                if full:
                    g.setAIAutoPlay(limit)
                    g.economyReport(2, True)
                else:
                    result = g.startObserver(limit, int(os.environ["TES_SEED"]), town)
                    if result != "Started":
                        note("error " + result)
                        manager.EventHandlerMap["gameUpdate"] = manager.onGameUpdate
                        return
                rounds[0] += 1
                running = True
                note("started")
            except:
                manager.EventHandlerMap["gameUpdate"] = manager.onGameUpdate
                note("error " + traceback.format_exc())
        manager.EventHandlerMap["gameUpdate"] = wait_for_start
    except:
        note("error " + traceback.format_exc())


def begin(turn):
    if running and not full:
        note("turn %d" % turn)


def end(turn):
    global running
    if not running or not full:
        return
    try:
        n = turn + 1
        g = CyGame()
        if (n - first) % 5 == 0 or n == first + limit:
            for action, category in ((0, "economy"), (4, "heat"), (6, "works"), (14, "supply")):
                data = g.economyReport(action, True)
                f = open(os.path.join(home, "%s-T%d.tsv" % (category, n)), "wb")
                try:
                    f.write(data.encode("utf-8"))
                finally:
                    f.close()
        note("turn %d" % turn)
        if n == first + limit:
            running = False
            note("complete %d" % n)
    except:
        running = False
        note("error " + traceback.format_exc())
