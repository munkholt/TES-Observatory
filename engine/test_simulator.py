"""Offline tests. Never call the game, live slot manager or user's settings."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

import audit_capacity
import catalog
import capacity
import resources
from catalog import validate, write
import desktop
import simulator as sim


class TrialTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.jobs = self.root / "jobs"
        self.mod = self.root / "mods/installed"
        self.mod.mkdir(parents=True)
        (self.mod / "Assets/Python").mkdir(parents=True)
        for item in ("UserSettings.txt", "Assets/Python/CvEventManager.py", "Assets/CvGameCoreDLL.dll"):
            (self.mod / item).write_bytes(b"fixture")
        self.profile = self.root / "profile"
        self.player = self.root / "player.pfl"
        self.player.write_bytes(b"player")
        for folder in ("Logs", "Saves/WorldBuilder", "Saves/single"):
            (self.profile / folder).mkdir(parents=True)
        self.wb = self.profile / desktop.WB
        self.wb.write_bytes(b"original")
        self.manual = self.profile / "Saves/single/my-game"
        self.manual.write_bytes(b"user")
        self.enterContext(patch.object(sim, "JOBS", self.jobs))
        self.enterContext(patch.object(desktop, "MOD", self.mod))
        self.enterContext(redirect_stdout(StringIO()))

    def jobs_for(self, *exclusive):
        return sim.submit([({"build": "observatory", "start": 165, "turns": 10, "exclusive": x}, {})
                           for x in exclusive])

    def test_numeric_limits_and_unknown_inputs(self):
        job = dict(build="observatory", start=165, turns=5)
        for changes in (dict(start=-1), dict(seed=-1), dict(turns=True), dict(turns=201),
                        dict(build="not-registered"), dict(save="../save"), dict(mod="../other"),
                        dict(exclusive="true"), dict(build="full19v", seed=1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate(dict(job, **changes))

    def test_copy_changes_only_name(self):
        for name in (catalog.LIGHT, "TES19vSim"):
            part = ("Mods\\" + name + "\\").encode()
            raw = b"\2\0\0\0" + struct.pack("<I", len(part)) + part + bytes(60) + name.encode()
            new = catalog.save_copy(raw, name, "x" * len(name))
            self.assertEqual(raw[:13], new[:13])
            self.assertEqual(raw[13+len(name):], new[13+len(name):])
            with self.assertRaises(ValueError):
                catalog.save_copy(raw, name, "a")
            with self.assertRaises(ValueError):
                catalog.save_copy(raw, "Y" * len(name), "X" * len(name))

    def test_ini_encoding_and_ambiguity(self):
        raw = b";\xe6\r\nFileName = 0\r\nScreenHeight = 1080\r\n"
        self.assertEqual(catalog.patch_ini(raw, {"ScreenHeight": 768}), raw.replace(b"1080", b"768"))
        for data in (raw + raw, b""):
            with self.assertRaises(ValueError):
                catalog.patch_ini(data, {"FileName": "x"})

    def test_fifo_exclusive_and_single_worker(self):
        a, b, c, d = self.jobs_for(False, True, False, False)
        self.assertEqual(sim.next_job([], 2), a)
        sim.mark(a, "running")
        self.assertIsNone(sim.next_job([sim.Worker(a)], 2))
        sim.mark(a, "complete")
        self.assertEqual(sim.next_job([], 2), b)
        sim.mark(b, "running")
        self.assertIsNone(sim.next_job([sim.Worker(b)], 2))
        sim.mark(b, "complete")
        self.assertEqual(sim.next_job([], 2), c)
        sim.mark(c, "running")
        self.assertEqual(sim.next_job([sim.Worker(c)], 2), d)
        self.assertIsNone(sim.next_job([sim.Worker(c)], 1))

    def test_cancel_does_not_destroy_history(self):
        a, b = self.jobs_for(False, False)
        sim.main(["cancel", a.name])
        self.assertEqual(list(sim.pending()), [b])
        self.assertEqual(sim.status(a)["state"], "cancelled")
        self.assertTrue((a / "job.json").exists())
        with self.assertRaises(ValueError):
            sim.main(["cancel", "../outside"])

    def test_claim_requires_same_reservation(self):
        slot = self.root / "active.json"
        initial = dict(owner=desktop.OWNER, task="TES simulator " + self.root.name, since="one")
        write(self.root / "slot.json", initial)
        with patch.object(desktop, "SLOT", slot):
            write(slot, initial)
            self.assertTrue(desktop.owned(self.root))
            write(slot, dict(initial, since="two"))
            with self.assertRaises(ValueError):
                desktop.release(self.root)

    def test_restore_logs_and_quicksave_only(self):
        desktop.snapshot(self.root, self.profile, self.player)
        self.wb.write_bytes(b"worker")
        log = self.profile / "Logs/init.log"
        log.write_bytes(b"startup")
        state = desktop.restore(self.root, self.profile, self.player)
        self.assertEqual(len(state["restored"]), 2)
        self.assertEqual(self.wb.read_bytes(), b"original")
        self.assertFalse(log.exists())
        self.assertEqual((self.root / "changed/user/Logs/init.log").read_bytes(), b"startup")

    @patch.object(desktop, "owned", return_value=True)
    def test_turn_zero_isolation_and_recovery(self, owned):
        run = self.root / "run"
        run.mkdir()
        auto, parked = desktop.autosave_paths(run, self.profile)
        auto.mkdir()
        name = "AutoSave_Initial_AD-1492.ColonizationSave"
        (auto / name).write_bytes(b"personal")
        desktop.snapshot(run, self.profile, self.player)
        desktop.isolate_autosaves(run, self.profile)
        desktop.isolate_autosaves(run, self.profile)
        self.assertEqual((parked / name).read_bytes(), b"personal")
        self.assertEqual(list(auto.iterdir()), [])
        (auto / name).write_bytes(b"unknown")
        with self.assertRaises(ValueError):
            desktop.restore_autosaves(run, self.profile, {"TESabcdef"})
        self.assertEqual((auto / name).read_bytes(), b"unknown")
        data = bytes(8) + b"Mods\\TESabcdef\\"
        (auto / name).write_bytes(data)
        desktop.restore_autosaves(run, self.profile, {"TESabcdef"})
        desktop.restore_autosaves(run, self.profile, {"TESabcdef"})
        self.assertEqual((auto / name).read_bytes(), b"personal")
        self.assertEqual((run / "changed/autosaves" / name).read_bytes(), data)
        self.assertFalse(parked.exists())
        self.assertFalse(desktop.restore(run, self.profile, self.player)["unexpected"])

    @patch.object(desktop, "owned", return_value=True)
    def test_recover_interrupted_rotation(self, owned):
        run = self.root / "run"
        run.mkdir()
        auto, parked = desktop.autosave_paths(run, self.profile)
        auto.mkdir()
        desktop.snapshot(run, self.profile, self.player)
        desktop.isolate_autosaves(run, self.profile)
        auto.rmdir()
        desktop.restore_autosaves(run, self.profile, set())
        self.assertTrue(auto.is_dir())
        self.assertFalse(parked.exists())

    def test_unexpected_changes_retained(self):
        desktop.snapshot(self.root, self.profile, self.player)
        self.manual.write_bytes(b"new")
        with self.assertRaises(ValueError):
            desktop.restore(self.root, self.profile, self.player)
        self.assertEqual(self.manual.read_bytes(), b"new")
        self.assertEqual((self.root / "before/user/Saves/single/my-game").read_bytes(), b"user")

    def test_mod_ownership(self):
        name = "TESabcdef"
        mod = self.mod.parent / name
        mod.mkdir()
        marker = mod / ".engine-trial"
        marker.write_text("someone else")
        with self.assertRaises(ValueError):
            desktop.remove_mod(self.jobs, name)
        self.assertTrue(mod.exists())
        marker.write_text(str(self.jobs))
        desktop.remove_mod(self.jobs, name)
        self.assertFalse(mod.exists())
        self.assertTrue(self.mod.exists())

    def test_desktop_guard(self):
        with patch.object(desktop, "ps") as ps:
            for value in ('{"desktop":false}', '{"desktop":true,"wow":true}',
                          '{"desktop":true,"wow":false,"games":[1234]}'):
                ps.return_value = value
                with self.assertRaises((ValueError, RuntimeError)):
                    desktop.guard()
            child = Mock(pid=1234)
            child.poll.return_value = None
            desktop.guard([child])

    def test_worldbuilder_redirect_and_other_paths(self):
        env = {}
        self.enterContext(patch.dict(os.environ, TES_JOB=str(self.root)))
        self.enterContext(patch.dict("sys.modules", CvPythonExtensions=Mock()))
        exec((catalog.HERE / "engine_hook.inc").read_text(), env)
        redirect = env["world_path"]
        for key in ("WBQuickSave", "wbquicksave.ColonizationWBSave"):
            self.assertEqual(redirect(str(self.profile / key)), str(self.root / "WBQuickSave"))
        self.assertEqual(redirect(str(self.manual)), str(self.manual))

    def test_reject_crossed_events(self):
        (self.root / "events.txt").write_text("1 ready 165\n2 turn 209\n")
        with self.assertRaises(ValueError):
            sim.log_lines(self.root, 1)

    def test_comparison_ignores_only_clocks(self):
        source = self.root / "sample.tsv"
        def signature(ms, calls):
            source.write_text("ms\tstaff_us\tcalls\n%d\t%d\t%d\n" % (ms, ms*1000, calls))
            return audit_capacity.report_digest(source)
        self.assertEqual(signature(5, 1), signature(10, 1))
        self.assertNotEqual(signature(5, 1), signature(5, 2))

    def test_controller_releases_one_segment_per_gate(self):
        manager = Mock()
        manager.EventHandlerMap = {}
        api = Mock()
        game = api.CyGame.return_value
        game.getGameTurn.return_value = 165
        game.getActivePlayer.return_value = 0
        game.isGameMultiPlayer.return_value = False
        game.getAIAutoPlay.return_value = 0
        game.startObserver.return_value = "Started"
        self.enterContext(patch.dict(os.environ, TES_JOB=str(self.root), TES_PLAYER="0", TES_BUILD="observatory",
                                     TES_FIRST="165", TES_TURNS="5", TES_SEED="421", TES_TOWN="-1"))
        self.enterContext(patch.dict("sys.modules", CvPythonExtensions=api))
        write(self.root / "calibration.json", dict(rounds=0))
        env = {}
        exec((catalog.HERE / "engine_hook.inc").read_text(), env)
        env["ready"](manager)
        tick = manager.EventHandlerMap["gameUpdate"]
        for _ in range(5):
            tick([])
        game.startObserver.assert_not_called()
        (self.root / "run").touch()
        tick([])
        tick([])
        game.startObserver.assert_called_once_with(5, 421, -1)
        (self.root / "again-1").touch()
        game.getAIAutoPlay.return_value = 1
        tick([])
        self.assertEqual(game.startObserver.call_count, 1)
        game.getGameTurn.return_value = 170
        game.getAIAutoPlay.return_value = 0
        tick([])
        tick([])
        self.assertEqual(game.startObserver.call_count, 2)

    def test_unrelated_opening_does_not_replace_limit(self):
        def interrupt(*args):
            raise ValueError("Wrong opening")
        with patch.object(capacity, "add", interrupt), patch.object(desktop, "guard"):
            with self.assertRaises(ValueError):
                capacity.calibrate(self.root, {}, None, None)
            self.assertEqual(catalog.read(self.root / "capacity.json")["stop"], "interrupted")

    def test_calibration_rejects_missing_round(self):
        home = self.fake_job(False)
        write(home / "calibration.json", dict(rounds=2))
        with self.assertRaisesRegex(ValueError, "Unexpected event sequence"):
            sim.verify(home)

    def fake_job(self, full):
        home, = self.jobs_for(False)
        name = "TESabcdef"
        write(home / "job.json", dict(build="full19v" if full else "observatory", start=165, turns=2))
        (home / "input.ColonizationSave").write_bytes(b"private copy")
        write(home / "expected.json", dict(overlay={}))
        write(home / "inputs.json", dict(mod=name, overlay={}, input_sha256=catalog.digest(home / "input.ColonizationSave")))
        write(home / "process.json", dict(pid=4, dll=str(sim.MOD.parent / name / "Assets/CvGameCoreDLL.dll")))
        rows = ["init " + name, "ready 165", "started", "turn 165", "turn 166"]
        if full:
            rows.append("complete 167")
        (home / "events.txt").write_text("".join("4 " + row + "\n" for row in rows))
        return home

    def test_incomplete_light_export_cannot_pass(self):
        home = self.fake_job(False)
        reports = home / "TES Reports/Observer-Light-Order54-78d129ec-S421-P0-T165-N2-fixture"
        reports.mkdir(parents=True)
        for key in ("TES-T165-fixture-baseline.tsv", "TES-T167-fixture-complete-10ms.tsv"):
            (reports / key).write_text("kind\tturn\nreport\t167\n")
        with self.assertRaises(ValueError):
            sim.verify(home)
        # Isolate the existing turn-sequence checks from economy parsing.
        self.enterContext(patch.object(sim, "read_report", side_effect=lambda p, baseline:
                                      ((165, 165 if baseline else 167),)))
        turns = reports / "Turns-T167-fixture-complete-10ms.tsv"
        turns.write_text("end\tgood\n166\t\n166\tYIELD_CORN\n")
        with self.assertRaises(ValueError):
            sim.verify(home)
        with turns.open("a") as out:
            out.write("167\t\n")
        self.assertEqual(sim.verify(home)["last"], 167)

    def test_full_is_not_registered(self):
        with self.assertRaises(ValueError):
            validate(dict(build="full19v", start=25, turns=5))

    def test_seed_flag_for_uncontrolled_reload(self):
        (self.root / "WBQuickSave.ColonizationWBSave").write_bytes(b"\tOption=GAMEOPTION_NEW_RANDOM_SEED\r\n")
        for job in (dict(build="full19v"), dict(build="observatory", seed=0)):
            self.assertIn("unpaired", sim.seed_note(self.root, job))
        self.assertEqual(sim.seed_note(self.root, {"build": "observatory"}), "Observer seed 421")

    def fake_controller(self, after_launch=None, counts=None):
        counts = counts or {}
        events = []
        def prepare(w, run, profile, player):
            sim.mark(w.home, "staging")
        def launch(w, run, others):
            events.append(("launch", w.home))
            sim.mark(w.home, "loading")
            if after_launch:
                after_launch(w)
        def poll(w):
            events.append(("poll", w.home))
            counts[w.home] = counts.get(w.home, 1) - 1
            if counts[w.home] <= 0:
                w.finish("complete")
                events.append(("done", w.home))
        for obj, key, value in [(desktop, "guard", Mock()), (desktop, "owned", Mock(return_value=True)),
                                (resources, "admission", Mock(return_value={"blocked": ""})),
                                (sim.time, "sleep", Mock()), (sim.Worker, "prepare", prepare),
                                (sim.Worker, "launch", launch), (sim.Worker, "loaded", lambda w: True),
                                (sim.Worker, "poll", poll)]:
            self.enterContext(patch.object(obj, key, value))
        return events

    def dispatch(self, limit=2):
        return sim.dispatch(self.root, self.profile, self.player, limit)

    def test_interrupted_worker_closes_only_its_handle(self):
        a, b = self.jobs_for(False, False)
        child = Mock()
        child.poll.return_value = None
        def interrupt(w):
            w.proc = child
            raise KeyboardInterrupt
        self.fake_controller(interrupt)
        with self.assertRaises(KeyboardInterrupt):
            self.dispatch()
        child.terminate.assert_called_once()
        self.assertEqual(sim.status(a)["state"], "failed")
        self.assertEqual(sim.status(b)["state"], "queued")

    def test_second_job_submitted_while_loading(self):
        first, = self.jobs_for(False)
        def late(w):
            if w.home == first:
                self.jobs_for(False)
        events = self.fake_controller(late)
        self.assertEqual(self.dispatch(), 0)
        self.assertEqual(sum(event == "launch" for event, path in events), 2)
        self.assertFalse(list(sim.pending()))

    def test_refill_before_long_job_finishes(self):
        a, b, c = self.jobs_for(False, False, False)
        events = self.fake_controller(counts={a: 7})
        self.assertEqual(self.dispatch(), 0)
        self.assertLess(events.index(("done", b)), events.index(("launch", c)))
        self.assertLess(events.index(("done", c)), events.index(("done", a)))
        self.assertTrue(all((h / "run").exists() for h in (a, b, c)))

    def test_exclusive_blocks_followers(self):
        a, b, c, d = self.jobs_for(False, False, True, False)
        events = self.fake_controller(counts={a: 5})
        self.assertEqual(self.dispatch(8), 0)
        for job in (a, b):
            self.assertLess(events.index(("done", job)), events.index(("launch", c)))
        self.assertLess(events.index(("done", c)), events.index(("launch", d)))

    def test_eight_distinct_workers(self):
        jobs = self.jobs_for(*([False] * 9))
        events = self.fake_controller()
        self.assertEqual(self.dispatch(8), 0)
        self.assertEqual(events[:8], [("launch", j) for j in jobs[:8]])
        self.assertLess(events.index(("done", jobs[0])), events.index(("launch", jobs[8])))

    def test_memory_block_preserves_fifo_and_exits_idle(self):
        a, b = self.jobs_for(False, False)
        events = self.fake_controller()
        resources.admission.return_value = {"blocked": "memory"}
        self.assertEqual(self.dispatch(), 2)
        self.assertEqual(events, [])
        self.assertEqual(list(sim.pending()), [a, b])

    def test_low_memory_releases_smaller_group_and_retries(self):
        a, b = self.jobs_for(False, False)
        events = self.fake_controller()
        resources.admission.side_effect = [{"blocked": ""}, {"blocked": "memory"}, {"blocked": ""}]
        self.assertEqual(self.dispatch(), 0)
        self.assertLess(events.index(("done", a)), events.index(("launch", b)))

    def test_memory_loss_during_staging(self):
        a, = self.jobs_for(False)
        def reject(w):
            write(a / "owner.json", dict(session=self.root.name, mod="TESabcdef"))
            raise sim.AdmissionBlocked({"blocked": "memory"})
        self.fake_controller(reject)
        self.assertEqual(self.dispatch(), 2)
        with patch.object(desktop, "release"):
            sim.cleanup(self.root, self.profile, self.player)
        self.assertEqual(list(sim.pending()), [a])

    def test_bad_worker_is_retired_and_slot_refilled(self):
        a, b, c = self.jobs_for(False, False, False)
        def faulty(w):
            if w.home == b:
                raise sim.GameExit("launch failure")
        events = self.fake_controller(faulty, {a: 3})
        self.assertEqual(self.dispatch(), 1)
        self.assertLess(events.index(("launch", c)), events.index(("done", a)))
        self.assertEqual([sim.status(h)["state"] for h in (a, b, c)], ["complete", "failed", "complete"])

    def test_manual_stop_does_not_consume_followers(self):
        a, b = self.jobs_for(False, False)
        def stop(w):
            (self.root / "stop").touch()
        events = self.fake_controller(stop)
        with self.assertRaises(InterruptedError):
            self.dispatch()
        self.assertEqual(events, [("launch", a)])
        self.assertEqual(list(sim.pending()), [b])

    def test_zero_exit_is_not_a_crash(self):
        proc = Mock(pid=42)
        proc.poll.return_value = 0
        with self.assertRaises(InterruptedError):
            sim.alive(proc)
        proc.poll.return_value = -1
        with self.assertRaises(sim.GameExit):
            sim.alive(proc)

    def test_memory_budget(self):
        with patch.object(resources, "available") as available, patch.object(resources, "footprint", return_value=2400):
            for free, commit, disk, reason in [(5000, 5000, 5000, ""), (4600, 5000, 5000, "memory"),
                                                (5000, 3000, 5000, "memory"), (5000, 5000, 2000, "disk")]:
                available.return_value = dict(free=free, commit=commit, disk=disk)
                sample = resources.admission([Mock()])
                self.assertEqual(sample["required"], 4808)
                self.assertEqual(sample["blocked"], reason)

    def test_local_limits(self):
        limit = self.root / "limits.json"
        with patch.object(resources, "LIMIT", limit):
            self.assertEqual(resources.worker_count(None), 2)
            self.assertEqual(resources.worker_count(8), 8)
            for n in (0, -1, 9):
                with self.assertRaises(ValueError):
                    resources.worker_count(n)
            write(limit, dict(verified=4, stop="hang"))
            self.assertEqual(resources.worker_count(None), 4)
            with self.assertRaises(ValueError):
                resources.worker_count(5)
            write(limit, dict(verified=11, stop="memory"))
            self.assertEqual(resources.worker_count(None), 11)
            self.assertEqual(resources.worker_count(10), 10)

    def test_capacity_stops_at_first_failure(self):
        for exc, stop in [(TimeoutError("no turns"), "hang"), (sim.GameExit("exit"), "crash"),
                          (sim.AdmissionBlocked(dict(blocked="memory")), "memory")]:
            def add(run, workers, *args):
                w = Mock(proc=None, home=self.root)
                workers.append(w)
            with patch.object(capacity, "add", add), patch.object(desktop, "guard"), \
                 patch.object(capacity, "exercise", side_effect=[None, None, exc]) as exercise:
                result = capacity.calibrate(self.root, {}, None, None)
                self.assertEqual(exercise.call_count, 3)
                self.assertEqual(result["verified"], 2)
                self.assertEqual(result["stop"], stop)

    def test_cli_rejects_mixed_plan_and_options(self):
        with self.assertRaises(ValueError):
            sim.main(["check", "examples/mixed.json", "--turns", "4"])

    def test_another_owner_keeps_the_slot(self):
        job, = self.jobs_for(False)
        slot = self.root / "slot.json"
        write(slot, dict(owner="Validation", task="independent audit"))
        with patch.object(sim, "SLOT", slot), patch.object(desktop, "claim") as claim:
            self.assertEqual(sim.work(2), 2)
            claim.assert_not_called()
        self.assertEqual(sim.status(job)["state"], "queued")


    def test_scoped_late(self):
        target,=self.jobs_for(True)
        late=[]
        def add(w):
            if w.home==target:late.extend(self.jobs_for(False))
        events=self.fake_controller(add)
        self.assertEqual(sim.dispatch(self.root,self.profile,self.player,1,only=target),0)
        self.assertEqual([x for op,x in events if op=='launch'],[target])
        self.assertEqual(sim.status(late[0])['state'],'queued')
    def test_older_cancelled_other(self):
        other,first,target=self.jobs_for(False,True,True)
        (other/'cancel').touch()
        events=self.fake_controller()
        self.assertEqual(sim.dispatch(self.root,self.profile,self.player,1,only=target),0)
        self.assertEqual([x for op,x in events if op=='launch'],[target])
        self.assertEqual([sim.status(x)['state'] for x in (other,first)],['queued','queued'])
        self.assertEqual(sim.work(1,only=target),0)
        self.assertEqual(sim.next_job([],1),first)
    def test_scope_cancel(self):
        a,b=self.jobs_for(True,False)
        (a/'cancel').touch()
        self.assertEqual(sim.work(1,only=a),0)
        self.assertEqual(sim.status(a)['state'],'cancelled')
        self.assertEqual(sim.status(b)['state'],'queued')
    def test_foreign(self):
        a,=self.jobs_for(True)
        with self.assertRaises(ValueError):sim.work(1,only=self.root/a.name)


if __name__ == "__main__":
    unittest.main()
