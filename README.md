# TES Observatory 1.1 for We the People 4.2.1

[Download the Windows kit](https://github.com/munkholt/TES-Observatory/releases/download/v1.1.0/TES-Observatory-1.1.0.zip) · [SHA-256 checksum](https://github.com/munkholt/TES-Observatory/releases/download/v1.1.0/TES-Observatory-1.1.0.sha256) · [Roadmap](ROADMAP.md) · [Report a problem](https://github.com/munkholt/TES-Observatory/issues)

Where did your colony’s food go? Record a few turns, compare production and consumption, and see when shortages occurred. Or start two AI runs from the same save and compare the results. Observatory works independently of TES Light and Full.

**Start here.** Download the release ZIP and its checksum. The instructions below assume you have a working copy of [WTP 4.2.1](https://github.com/We-the-People-civ4col-mod/Mod/releases). You can read existing reports without installing the overlay.

## Browse saves

Double-click **Open Save Browser.cmd** on Windows with Python 3.12+ and Tk. Select files or a folder to find a campaign by nation, turn or year. Browsing works offline without game setup. The [save browser guide](save_browser/README.md) explains how to open a copy for normal play or confirm one AI trial. Both actions need a clean WTP 4.2.1 installation and local settings.

**Upgrading from 1.0?** Extract to a new folder. Finish recovery and close the old watcher first. Use a fresh data folder. Research is optional and requires a new choice for 1.1.0. See [upgrading safely](RESEARCH.md#upgrading-from-10).

## Record, simulate or compare

**Choose your workflow.** For manual recording use a separate play copy. For automated trials keep a clean stock installation. To compare existing TSVs, open tools/compare.html directly. No game launch or research account is required for analysis.

Use Windows, Civilization IV Colonization and clean We the People 4.2.1. Start WTP once and exit normally. Confirm that tbb.dll and tbbmalloc.dll sit beside Colonization.exe and a default profile exists. Back up saves and settings. Compare the output of the following PowerShell command with the distributor’s hash before extracting outside the game.

```powershell
Get-FileHash .\TES-Observatory-1.1.0.zip -Algorithm SHA256
```

Extract into a new folder. Finish any recovery with the kit that created the session. Run the remaining commands from the extracted folder. Keep the original ZIP and its checksum.

**Version check.** The in-game recorder still displays RC1. The same recorder source was rebuilt with whole-program optimization. This release uses the optimized r1a build. Keep the complete kit together. Its DLL must match the Engine and desktop checks. Use a new play copy, fresh data folder and backed-up saves. See [build instructions](PORTING.md) and [test results](EVIDENCE.md). Use the ZIP checksum to identify this desktop release. Research participation is off by default. Local recording and analysis work offline.

**Limits.** Review [the evidence](EVIDENCE.md) before relying on a comparison. Start with one private opening and two exclusive short runs. Keep other games closed during automatic trials.

[Agent runbook](AGENTS.md) · [Porting](PORTING.md) · [Research](RESEARCH.md) · [Test limits](EVIDENCE.md) | [Credits and use](CREDITS.md)

## Play and record

1. Close the game. Duplicate the clean mod under Mods as ObservatoryPlay. In the copy rename the mod INI to ObservatoryPlay.ini and change its Name line to `Name = ObservatoryPlay`. Merge overlay/Assets into that copy's Assets. Replace only the matching DLL and two Python scripts and add TESEconomy.py. Keep your original mod intact for automated jobs.
2. Select the copy in the mod menu. Start a new single-player colonial game. Saves identify the mod folder. Keep the copy for its saves. To roll back, select your original mod and original save.
3. On your turn open **F1 → Economy**. Start recording explicitly to write economic reports for your colonies every five turns. Recording does not save the game. Stop recording writes a final report if at least one turn has elapsed since the last boundary. Stop before closing or reloading. Export TSV writes a separate manual report. Show AI reveals spoilers.
4. Save manually before choosing **Observer**. Choose duration, seed and optional freight town. The AI takes over your slot. Autosaves may rotate. Ctrl+Shift+O requests return on your next turn. Positive seeds change future rolls. Reload your manual save to resume the original campaign.
5. Look under `%USERPROFILE%\TES Reports`. Open tools/compare.html locally and select two economy TSVs. A .ready file describes a closed interval locally. Recording works offline and contributions default off.

## Voluntary research

If you want to contribute new reports, read the [research notice v1 and withdrawal instructions](RESEARCH.md) before enabling the desktop watcher. TES research intake is open. Sharing is off by default. Playing, recording and starting a simulation never opt you in. Do not post personal reports, profile IDs, logs or saves in public issues.

## Run a matched experiment

**Check the game folder first.** The directory containing Colonization.exe must be named exactly `Civilization IV Colonization`. A renamed folder such as `game` can redirect the active profile, logs and saves outside the protected paths. The queue refuses these installations. Use a standard installation and a fresh data folder. Complete any existing recovery with the original kit and configuration before switching versions. Do not rename the live installation or use a directory link.

Use Python 3.12+ and PowerShell 7 from the extracted directory on an interactive desktop. No pip dependencies. The game uses its own Python 2.4. Exit Colonization and World of Warcraft. Keep other game and profile tools closed. The runner needs write access to Mods. Leave windows alone during loading.

**Before queuing anything**, check that no other controller owns this installation. The packaged reservation is per Windows user under `%LOCALAPPDATA%\TES-Observatory`. It cannot see another account’s reservation or the development lab’s shared queue. Never mix controllers on one installation. In a shared lab, coordinate through its Engine owner.

For first setup, create a local settings file. Keep any existing settings.

```powershell
if (-not (Test-Path -LiteralPath .\settings.json)) {
    Copy-Item -LiteralPath .\settings.example.json -Destination .\settings.json -ErrorAction Stop
}
```

Edit settings.json. Use forward slashes and absolute local paths. Set mod to the clean Mods/WeThePeople-4.2.1 directory. Choose a new private data directory outside the game on that drive, for example D:/ObsData. Use a short ASCII path without spaces and an existing parent. Set save to an absolute path to a manual .ColonizationSave made under WeThePeople-4.2.1 before giving orders. An ObservatoryPlay save has a different mod header. Moving or renaming the file cannot change that header. Never edit the original. Set start and player to its turn number and zero-based colonial slot for calibration.

The calibration settings do not update example plans. Make private copies of the plans before editing, or keep the original ZIP for reference. Adjust paths below if using copies. In **every job** in examples/solo.json and examples/pair.json set the same start and player. The templates assume turn 165 and slot 0. Keep seed 421, five turns and town −1. First run two exclusive solos.

```powershell
python -B engine/simulator.py check examples/solo.json
python -B engine/simulator.py run examples/solo.json --workers 1
python -B engine/simulator.py status
```

Check for two completed jobs. Replace JOB_ID with each printed ID in turn. Use each returned reports path, including the Observer folder, in the second command.

```powershell
python -B engine/simulator.py verify JOB_ID
python -B tools/observer.py "FIRST_FOLDER" "SECOND_FOLDER" --verify-repeat
```

The check command validates files and plan structure offline. Only a live load can confirm the player, turn and town. Strict verification requires distinct, complete, same-build runs with a matching positive seed. Seed zero supports descriptive comparisons only. Keep folder names intact. Expect a baseline, one final economy TSV and one turn TSV with five turn boundaries per job. If the solos agree, run the pair and compare each against the first solo.

```powershell
python -B engine/simulator.py check examples/pair.json
python -B engine/simulator.py run examples/pair.json --workers 2
```

Strict mode stops on divergence before reporting timings. Descriptive comparisons with divergent or unmatched runs omit clock metrics. A fixed seed does not guarantee a repeat. Compare only equal durations and profiles. A shorter handback can change the final turn. A match alone cannot establish recorder overhead.

If the solos disagree, preserve the first difference and investigate solo variability before attributing anything to concurrency. If they agree, verify each paired job and compare it to the first solo. Check runs/SESSION_ID/progress.jsonl for overlap.

For a second experiment set the same opening and player in examples/refill.json. Keep its three durations unchanged.

```powershell
python -B engine/simulator.py check examples/refill.json
python -B engine/simulator.py run examples/refill.json --workers 2
```

Check runs/SESSION_ID/dispatch.jsonl for job three starting while the 60-turn job continues. Check actual overlap. Startup is serial. Timing comparisons always require exclusive jobs.

## Comparing outcomes when replays diverge

A fixed seed does not guarantee identical play. Strict verification checks exact agreement. Keep that check on for replay tests. If it fails, record the first difference. Do not treat divergent games as identical workloads for timing. Complete, valid runs can still answer statistical questions. Exclude corrupt or incomplete evidence according to rules set before testing.

1. Choose a primary outcome, a fixed turn horizon and a stopping rule before running. For example, compare food missing per 100 food checks over 20 turns. Record total missing and check counts separately. A run with no checks has no rate.
2. Use several independent openings and positive seeds. Within each opening and seed, run both variants with the same profile, duration and player. Alternate which variant runs first. Repeat each condition equally to measure variation even at a fixed seed. Keep failures and exclusions visible.
3. Compute each run’s rate as 100 times total missing divided by total checks. Average repeats within each condition and opening–seed pair. Subtract A from B within each pair. A negative change means less missing food. Average paired changes within each opening before summarizing across openings.
4. Report the number of openings, seeds and repeats, the mean paired change, median and spread. Show individual differences for small samples. For uncertainty with enough independent openings, bootstrap whole openings with their matched runs together. Never count individual turns, towns or repeated loads of one opening as independent campaigns. With one opening, limit conclusions to that scenario.

The comparison tool reports raw results. Compute these summaries separately in your preferred spreadsheet or analysis tool.

## Operating the queue

Use the following actions after `python -B engine/simulator.py`. Use one data directory per installation. Do not move files or change settings during work or recovery.

- **submit PLAN** queues only. **work --workers 2** drains the queue. **run PLAN** does both and may drain other jobs. A successful submission is not proof of completion. Review status and verify each ID. A plan uses build observatory, start, turns (1–200), player, seed (zero keeps current streams), town (−1 disables tracing), optional save override, label and exclusive flag. Fix any reported stock mismatch before continuing. The check covers Python, XML and PrivateMaps, the overlay and hook. It does not certify every art or audio file.
- A fresh machine defaults to two workers and permits one through eight. RAM, commit and disk checks can defer a launch. Resume with work when resources permit. On an authorized idle desktop, `python -B engine/capacity.py --through 2` bounds a calibration. Each level adds a game and advances every game five turns. An unbounded calibration can exhaust resources. Review `python -B engine/audit_capacity.py SESSION_ID`. Keep limits local.
- **cancel JOB_ID** targets a job. **stop SESSION_ID** requests an orderly stop. Allow time for staging. After interruption inspect session progress, events and backups. Only after the identified controller and its games exit, with the original reservation intact, use **recover SESSION_ID**. Never force release or close another session. Preserve unexpected edits for review.
- Jobs retain sensitive copies of saves, settings, WorldBuilder and reports. The engine can touch four shared logs. Check runs/SESSION_ID/restoration.json. Keep job data private. If recovery reports unexpected changes, preserve runs/SESSION_ID/before and the current files for review. Never delete a lock to bypass recovery.

## Interpret the results

Use tools/observer.py with one folder for totals or two for B minus A. Add --good FOOD for a traced town. tools/paired.py is a historical New Sweden example with fixed campaigns and builds. Stock and estimates are snapshots. Flows and ration checks cover an interval. Loaded cargo can still be in transit. A balance of exactly zero covered the meal. Missing food is measured before WTP clears deficits. Compare totals alongside check counts. Blank unsupported counters and absent towns are unavailable.


### When verification rejects a report

For sampled cities with shortages the food total must cover the worst deficit and at least one unit per other shortage. It cannot exceed the number of shortages times the worst deficit. The first shortage must fall within the reported turns. When the report includes the first balance, the total must also agree with that deficit. For example, four shortages with a first deficit of 2 and a worst deficit of 37 imply a total from 41 to 113. Aggregate-only reports without the balance retain the wider bounds. Unsampled values can remain blank. The local viewer checks the same food bounds and stock set.

Each economy table must contain colonies, their fleet records and a complete set of 109 unique stock yield codes per colony. Details must have a matching city. Empty baselines and reports with only a header cannot certify a repeat. Keep the affected job for diagnosis and repeat from the original opening. Do not repair a damaged report by filling missing observations with zero. Structural checks cannot detect every possible loss, such as a whole town and all its associated records disappearing together.

### Turn zero and autosaves

Turn-zero loads may rotate saves even with periodic saves disabled. Engine parks the current single-player auto folder under EngineBackup-SESSION_ID until cleanup. Keep the reservation and both directories intact if interrupted. Use the same session's recover command after all its processes exit. Unrelated files require manual review. A missing original auto folder blocks this mode. Prefer a later opening for your first test.
