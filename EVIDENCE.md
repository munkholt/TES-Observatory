# TES Observatory 1.1.0 | Test results and limits

## Desktop save browser

The save browser targets the WTP 4.2.1 uncompressed InitCore v3 header and a single human player. The estimated calendar and English names assume standard WTP data. Header readability alone cannot establish gameplay or compatibility. The stock play action accepts the verified DLL with SHA-256 `d426686f73329af1a90c20264a884699f4e6e1fefec714eb1819a8b769842ea8`. Other builds can use the regular Load Game dialog in the corresponding mod.

The offline checks used copies of New Sweden at internal turns 165 and 209, including duplicate names, spaces and Unicode. The browser reported 1657 and 1701, player slot zero and randomization on reload. Coverage included invalid headers, changed selections, wrong mods, busy sessions, cancellation and three previously completed Engine jobs. No change was made to the recorder, save format or game rules.

### What was tested

- Two New Sweden openings with identical filenames in different folders and Unicode paths. The T165 stock game opened under human control and returned to the same turn after the regular Load Game dialog was cancelled. No Observer report was generated.
- Two exclusive five-turn trials using the default seed policy. The reports covered turns 165–170 and 209–214, with one baseline and five consecutive turn records each. Both saves randomized on reload. These checks cover start, end and reporting. They do not establish deterministic outcomes.
- The initial preview could pick up a second job that arrived after confirmation. The corrected browser binds Engine to the selected job. In eight independent simulated-worker checks covering success, failure, cancellation and interruption, the other job remained queued and unchanged. Regular command-line queues still support automatic refill.
- Local Windows file and folder selection, picker cancellation, saved columns, and the compact layout. The test used header-only copies on an isolated desktop. At standard scale the minimum test window was 890 × 600. Controls also fit with enlarged Tk text at the larger minimum width. Two multiplayer saves were listed and refused by both launch actions.

The T165 stock and both simulation checks above used the earlier preview before the scheduling fix. All 68 tracked files matched their original hashes after each lab check. This inventory comes from the test machine.

## Earlier 1.0 recorder and controller evidence

This release uses We the People 4.2.1 at 8f7c5f4b4bd17e3a395d4dec24937ecf24abcb8a. The instrumentation comes from Control P 223ca00c, with analysis tools from ab872ac2 and Engine input manifest c40d1e0252e0b43d0c24ed756c2c908fae796da3fe2bd9f78d2aab7fa6349c37. The recorder retains its RC1 identifier. The base r1 release differs from RC3 only in documentation and checksums. The public release uses r1a, which rebuilds the same source with WTP FinalRelease and updates the DLL identity checks.

## FinalRelease comparison | 23 December 2026

The r1a DLL uses the same source as r1 with WTP's FinalRelease target. All 421 files in the DLL source trees matched. The two x86 libraries exported the same 1,538 function names and ordinals.

Engine ran the same private T209 opening four times with seed 421 and reload randomization off. It alternated the order of the recording-off and passive trials. Validation independently verified the loaded build and results. The table shows elapsed seconds from the test start signal to the return of human control at T214. The trials include state snapshots and exclude game loading and the final Stop call.

| Five-turn mean | Earlier r1 | Optimized r1a | Change from r1 |
| --- | ---: | ---: | ---: |
| Recording off | 15.466 s | 12.103 s | −21.75% |
| Passive recording | 15.608 s | 12.369 s | −20.76% |

Earlier stock WTP averaged 12.269 seconds on this PC. Recording added about 2.2% over r1a with recording off. There were only two trials per mode and the stock trials were earlier. Small differences from stock do not establish a general advantage or an exact overhead.

Each candidate run matched the seven recorded game states. The two passive exports matched the original 1,301 rows across 88 non-clock fields. Each run restored all 73 tracked files. The recording-off runs produced no reports.

The earlier r1 build passed manual F1 recording, save reload, early Observer return and active-play recovery. The optimized DLL was tested in the four controls above. The manual and recovery scenarios were not repeated with this binary. Use a disposable play copy. Keep the r1 kit and its data separate.

## Earlier checks on the r1 runtime

Independent offline review of RC3 passed 62 automated tests. The food checks rejected 69 damaged pairs and accepted 12 valid pairs. Both readers accepted 25 intact reports containing 178 shortage intervals. The review also covered missing evidence, unsupported installation names, synthetic consent and withdrawal, and detection of divergent repeats. The HTML parser was tested under Node. Those checks used synthetic data. Research participation requires separate opt-in.

A private startup reached turn 209 with the intended profile and DLL, then exited before observer start. The cause was unknown. Cleanup restored the four affected logs and preserved all 73 files in the original inventory. Startup recovery alone cannot establish recovery during active play.

## How to interpret a repeat

Four earlier five-turn runs from one turn-209 opening matched across two exclusive solos and an overlapping pair. With player 0, seed 421 and town 8192, rivals missed 311 units over 150 food checks. Québec missed 107 and France missed 124. These are checks on one opening. Your own save will give different results.

Three effects matter when comparing reports.

- A renamed game directory selected a different profile in earlier trials. The first random-state discrepancy appeared at turn 212. The runner now refuses unsupported installation names.
- Handing control back on turn 214 changed the outcome compared with continuing to turn 229. Match the requested duration, profile and opening.
- Two earlier exclusive twenty-turn runs agreed through turn 220, then diverged at turn 221. The first different economy checkpoint followed at turn 224. The first differing decision is unknown. A matching seed cannot guarantee identical play.

Use strict repeat verification before comparing performance. Do not infer recorder overhead from observer timings alone. No general guarantee of long-run determinism, gameplay equivalence, recovery under every interruption or safe worker count is made. Always preserve original saves and settings. See [operating instructions](README.md) and [credits](CREDITS.md).

## Live follow-up, 23 December 2026

Both exclusive runs completed turns 209 through 229 after the graphics checks passed. They used the same opening, intended profile, player and seed 421. Their random states agreed entering turn 216 and differed at its close. Freight first differed at turn 218 and economic reports at turn 219. Independent review confirmed that strict verification rejected the pair and withheld timing conclusions. This observation does not identify a cause.

Exact replay is not guaranteed. Use the repeated-trial guidance in README.md for economic comparisons. The r1 archive revises documentation only. Its executable code and configuration match the independently verified 1.0 archive.
