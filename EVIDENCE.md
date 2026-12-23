# TES Observatory 1.0 | Test results and limits

This release uses We the People 4.2.1 at 8f7c5f4b4bd17e3a395d4dec24937ecf24abcb8a. The instrumentation comes from Control P 223ca00c, with analysis tools from ab872ac2 and Engine input manifest 2fbb41bfdebfcf84aeaf6b7ac116163ec76f0b1da15d94eaea588b266bf70822. The recorder retains its RC1 identifier. The base r1 release differs from RC3 only in documentation and checksums. The public release uses r1a, which rebuilds the same source with WTP FinalRelease and updates the DLL identity checks.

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
