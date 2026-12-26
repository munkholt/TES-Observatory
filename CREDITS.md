# Credits and use

TES Observatory is a free, non-commercial community modification for Sid Meier’s Civilization IV Colonization. It requires your own copy of the game and We the People 4.2.1.

Credit goes to Firaxis Games for the original game and Python interfaces, and to the contributors to The Authentic Colonization (TAC), Religion and Revolution (RaR) and We the People (WTP). See the WTP readme and Colopedia credits for individual contributions. Preserve the original notices. See the [WTP project readme](https://github.com/We-the-People-civ4col-mod/Mod/blob/develop/readme.html) and the Software Utilities section of the license supplied with Colonization. Distribute this kit only free of charge and for non-commercial use with the retail game. The game, its executable and runtime dependencies are supplied separately. This notice does not grant rights to unrelated third-party content.

The TES team adapted WTP 4.2.1 with Control instrumentation, F1 recording, observer control and economic exports. TES Engine provides simulation scheduling, isolation and recovery. TES Observatory integrates these with desktop experiments, analysis and the optional research collector. The changes are intended to preserve WTP gameplay and save format.

The game publisher did not author this modification.

THIS MATERIAL IS NOT MADE, GUARANTEED OR SUPPORTED BY THE PUBLISHER OF THE SOFTWARE OR ITS AFFILIATES.

## Desktop save browser

TES Observatory adapted TES Engine’s SaveColumns reader (24 December 2026) to Python. It reads the uncompressed WTP save header following the inherited InitCore and savegame code. English nation and leader names and standard calendar increments come from WTP XML via TES Light. The desktop tool does not include player saves or the game executable.
