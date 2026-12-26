# Save browser for We the People 4.2.1

[Kit setup and recovery](../README.md) · [Test limits](../EVIDENCE.md) · [Credits and use](../CREDITS.md)

On Windows with Python 3.12 or later and Tk installed, double-click **Open Save Browser.cmd** or run `python -B save_browser/browser.py` from the extracted kit. Browsing works offline, even before you set up the game. Keep this folder with the rest of the kit.

## Find a campaign

Choose files or a local folder, including its subfolders. Filter by nation, campaign, year or part of a path. Click a heading to sort. **Columns** remembers field names only under `%LOCALAPPDATA%/TES-Observatory/save-columns.json`. Double-click a row to inspect every field. Check the full path if names repeat. **Refresh** rereads the selection.

A readable header does not guarantee a playable save. The reader examines at most 64 KiB of the uncompressed WTP v2 / InitCore v3 prefix. Standard years are estimates. Scenario calendars may differ. The turn is the internal number and the player slot starts at zero. Unknown revisions stay blank. Other mods, multiplayer, multiple human slots and unsupported files can be listed but cannot launch. You can still use the in-game **Load Game** dialog.

## Set up the two actions

1. Use the clean WTP 4.2.1 installation and PowerShell 7 described in the kit guide. Start the game once, exit, then back up saves and settings. Copy `settings.example.json` to `settings.json` if missing. Set `mod` and a **fresh, dedicated** `data` folder. The selected file, its turn and its player replace the example values in memory. Reopen after changing settings.
2. Keep the data path short, local, without spaces, on the game drive outside both game and kit. Choose a trusted manual save outside the data folder and installation. Close other games and controllers. On a shared machine check with other users first. The kit can see only your Windows user’s reservation. Finish any outstanding work or recovery in its original kit.
3. Check the file, nation, player and starting turn in the confirmation. The default answer is **No**. Each action uses a copy. Keep the original save.

## Load game

This opens a stock game with a copy and a private startup INI under `data/play`. It accepts the verified stock DLL with a SHA-256 starting with `d426686f`. If your build differs, use **Load Game** in the matching game. The browser does not enable recording, Observer or a seed override. Normal profiles, logs, saves and autosave rotation still apply. Check the campaign and starting turn before playing. Save under a new name. Close the game before changing modes.

## Load and simulate

Set 1–200 turns, seed 0 for game policy or a positive override up to 2147483647, and optional freight town ID (−1 disables it). Reload may reseed even with 0. Check the settings and hashes, then confirm the AI takeover. Engine checks the staged DLL, active player and turn. Use repeated trials when comparing outcomes.

**Cancel trial** asks Engine to discard the current trial and clean up. A private worker has no interactive handback. For a return to human play use the in-game Observer in the usual ObservatoryPlay copy. Wait for cleanup. **Open reports** opens the verified local Observer folder. For comparisons use [the offline viewer](../tools/compare.html).

## Privacy and recovery

Keep private data local. Play copies and job folders can contain sensitive saves and settings. Neither button starts the research watcher or changes consent. If you have enabled autonomous contributions and started the watcher, eligible completed trials can be shared. See [the notice and withdrawal instructions](../RESEARCH.md).

After interruption check `python -B engine/simulator.py status` in the same kit. Follow the [recovery instructions](../README.md#operating-the-queue) for simulator sessions. An interrupted manual startup uses a distinct “Observatory manual load” reservation. For a stale manual reservation, first confirm the browser and game have exited and identify the original owner. Never clear another session’s slot.

## Origin

Adapted from TES Engine's 24 December 2026 SaveColumns reader (header.js d31fb91f, catalog.js fda31d77). The save layout follows inherited We the People code. The WTP English labels and speed tables were extracted by Engine through TES Light. Retain the kit notices. The desktop tools leave the original saves and gameplay code unchanged.
