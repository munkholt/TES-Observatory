# Porting and agent instructions

Remove the original research.json before distributing a fork. Keep the blank research.example.json fallback until you have a separately approved recipient, player notice and tested consent flow. Do not send a fork’s data to the original endpoint.

Read [Credits and use](CREDITS.md) and the upstream terms before redistributing a port. Retain the original notices, name the contributors and document your changes. Confirm permission for every file you supply. Keep private data, credentials and proprietary game dependencies out of the kit.

Use an isolated source tree. The reference is WTP 4.2.1 at 8f7c5f4b4bd17e3a395d4dec24937ecf24abcb8a. On that exact Git index use git apply --cached --check followed by git apply --cached with the path to source/observatory.patch. A cached apply changes only the Git index. Materialize the staged tree into a new empty directory before compilation. In a disposable checkout of that exact revision with a clean index, use PowerShell 7 and substitute your patch path.

```powershell
$patch = (Resolve-Path 'D:/Observatory/source/observatory.patch').Path
git apply --cached --check $patch
if ($LASTEXITCODE) { throw 'Patch check failed' }
git apply --cached $patch
if ($LASTEXITCODE) { throw 'Patch failed' }
git diff --cached --stat
git checkout-index --all --prefix=../ObservatoryBuild/
```

Build in the new ObservatoryBuild directory. Preserve original encodings and mixed line endings. On forks review the 13 changed files individually. Never transplant the supplied DLL over a different economy.

Build x86 FinalRelease with WTP's VC++ Toolkit 2003, Windows SDK 6.0, Perl, matching Boost/Python24 and TBB. From Project Files set TARGET=FinalRelease, generate source_list, precompile with nmake, then build with bin/jom.exe. The supplied build omits link debug output and PDB copying. Recalculate hashes after each build.

For r1a start from an empty build output folder. Configure Makefile.auto with TOOLKIT and PSDK pointing to the VC++ Toolkit 2003 and Windows SDK 6.0 roots. Set CIV4_LIB_INSTALL_PATH to the library directory and put the toolkit bin and Perl on PATH. Use the same Makefile as r1, omitting /DEBUG, the linker's /PDB option and the PDB copy step. Keep compiler optimization enabled. Run in Project Files with PowerShell 7.

```powershell
$env:TARGET = 'FinalRelease'
$env:LC_ALL = 'C'
& .\bin\jom.exe /J 6 source_list /NOLOGO
if ($LASTEXITCODE) { throw 'Source list failed' }
& nmake.exe precompile /NOLOGO
if ($LASTEXITCODE) { throw 'Precompile failed' }
& .\bin\jom.exe /J 6 build /NOLOGO
if ($LASTEXITCODE) { throw 'Build failed' }
Get-FileHash ..\Assets\CvGameCoreDLL.dll -Algorithm SHA256
```

WTP FinalRelease adds /GL and /LTCG to Release. The supplied r1a DLL SHA-256 is `aee05aa3cb7421da21ee9047ba0fa9d38106e40c8b1c07a5319bcf9a61058e66`. Fresh builds can have different hashes. Review your binary before updating the overlay entry in engine/inputs.json, the manifest digest in engine/catalog.py, DLL_SHA256 in research.py and the build prefix in research.example.json. Never transplant the r1a DLL into an existing installation or mix its reports with r1 without recording the build identity.

- Keep EconomyDiagnostics and WorkshopYields report helpers local to the recorder. Hook CvCity at actual yields, sales and growth after changeFood and before deficit clearing. Observe transfers and staffing in CvCityAI and original freight calls in CvSelectionGroupAI. Preserve planner order, rounding and path calls.
- CvGame handles reset, session-only autoplay, control changes, explicit seed and victory. CvPlayer closes at active-player boundaries and elimination. Keep save serialization unchanged. Bind economyReport, observerRun and startObserver in CyGameInterface3. Merge the F1 entry in CvDomesticAdvisor, TESEconomy and Ctrl+Shift+O in CvEventManager. Retain the Python 2.4 Engine callbacks and CvWBInterface.writeDesc anchor.
- Maintain BOM UTF-8 TSV headers, report scope, owner, city identity and start/end. Distinguish recorded flows from snapshots. Leave unsupported fields empty. Keep the report folder labels, TES and Turns file suffixes and closed marker format synchronized with the tools. A changed marker contract requires a new identifier and reader.
- Register a new trusted build with Engine. Recompute engine/inputs.json from the original Python, XML and PrivateMaps tree (normalize CRLF to LF, skip dot files), four overlay byte hashes and hook hash. Pin the manifest hash in catalog.py. Review name length, save tag, private cleanup checks, version and job verification with Engine. Never relax checks to accept a different installation.
- Test an uninstrumented opening against recording off and passive, then stop, reload, victory, elimination, one known deficit, solo repeats, concurrent attribution, interruption and restoration. Check economics before performance.

## Optional research operator

Read cloudflare/HOSTING.md and cloudflare/README.md. Use your own account, private bucket and unique Worker names. Keep intake and previews off. Align mod ID, versions, notice, allowed yield codes and schema.json on both sides. Review both validators, fields, limits and fixtures on schema changes. Adapt research.py to the new marker, DLL identity and per-mod profile directory. Never distribute credentials. Provide your own notice, retention and deletion contact. Use synthetic data for private tests. Obtain separate authorization for deployment or public access. Keep any reviewed TES export separate and remap identities under a separate grant. Operators retain control of all sharing.

Assign a unique marker per recorder version. Update MARKER, DLL_SHA256 and PRODUCER in research.py together with the reviewed DLL, operator template and tests. The desktop verifier uses the same yield set as cloudflare/schema.json even when research is off. Update it for the fork's full exported set. Mirror the yield list in stockCodes in tools/compare.html for offline viewing. Update cloudflare/client/food.py and checkFood in the viewer together if your recording semantics change. Verify intact openings and damaged copies independently before comparing two runs.

## Save browser compatibility

Treat the [desktop browser](save_browser/README.md) as optional. Its header reader only covers the tested WTP layout. Rebuild and credit the names and calendar in save_browser/wtp.json from your own data. Keep unknown fields blank. Never rename another mod in a save to pass a guard. Before enabling either action verify the actual compatible installation, producer, header, DLL, player, turn and isolation rules on copies of your own saves. Test interrupted recovery and a wrong-mod refusal. Keep unverified forks browse-only.
