# Voluntary research | Notice v1

**Off by default.** TES Observatory works offline. Recording a game, running an experiment or opening a report does not authorize an upload. The external watcher sends only newly recorded, eligible intervals after you opt in. Participation has no effect on gameplay.

**Who receives reports.** TES Observatory, operated by **mmun on CivFanatics**, uses these reports to study colony production, trade, shortages and economic balance in We the People 4.2.1. Results may be published as aggregate statistics. The intake URL for this release is `https://tes-observatory-staging.martinrifbjergmunkholt.workers.dev/v1/reports`. The word “staging” is part of the service name. The bucket is private. Cloudflare processes requests and stores the compressed reports. A lifecycle rule expires stored research objects after 45 days. Aggregate results may persist. Your profile, campaign and run identifiers allow reports to be linked.

**Before you opt in**, read the data description below. For questions or deletion requests send a private conversation to **mmun** on [CivFanatics](https://forums.civfanatics.com/). Copy your research profile ID from the status command before withdrawing or resetting. Share it only privately with the operator. Do not send your saves, account credentials or logs.

## Choose a mode

From the extracted folder, use Python 3.12 or later and PowerShell 7. Check the recipient, current choices and pending count first.

```powershell
python -B research.py status
```

If you agree to notice v1 and want to contribute ordinary play only, run the following before recording. Leave the watcher open while playing.

```powershell
python -B research.py enable --human --accept v1
python -B research.py watch
```

For automated experiments only, use `python -B research.py enable --autonomous --accept v1`. For both modes and mixed intervals, use `python -B research.py enable --human --autonomous --accept v1`. Then run the watcher. TES is the direct recipient of this edition. The separate --share-with-tes option is intended for other operators offering reviewed onward sharing. It is unnecessary here.

## Stop sharing

```powershell
python -B research.py withdraw
python -B research.py status
```

Withdrawal turns off sending and removes pending packets. Local TSVs remain available. A transfer already underway can finish. Withdrawal does not delete reports already stored. To remove local identity and campaign mapping too, use `python -B research.py reset`. Save your research ID privately first if you intend to request deletion.

## What is sent and when

Each enable replaces previous choices and invalidates pending packets under the old grant. A changed operator configuration suspends consent. Run status and review the new notice before opting in again. Only --share-with-tes additionally grants permission for a reviewed research subset. No automatic forwarding occurs. Settings persist under %LOCALAPPDATA%/TES-Observatory/research. Run one watcher before recording. Leave it open during play and through job completion. It does not install a startup task. Ctrl+C stops processing. Restart watch for future sessions and queued retries. It skips intervals started before consent or watcher startup. It does not backfill old reports. Start watch before submitting any batch jobs. Jobs already created when watch starts and capacity calibration jobs are skipped. Wait for the watcher to process completed jobs before closing it. Existing queued packets can retry after restart.

Use watch --campaign LABEL only for one known interactive campaign, reusing a private label across related loads. Without a label each load is separate. Batch jobs group identical save fingerprints locally and have distinct run IDs. A takeover normally splits human and observer windows. A recorded transition within a passive sample is mixed. Unknown control stays local.

ZIPs contain a manifest and allowlisted numeric city and yield tables. Pseudonymous IDs link sessions. Names, file paths, exact times, raw seeds and saves stay local. The recipient may see network metadata including IP. Inspect pending .packet files as ZIPs. The queue is limited to 64 MiB. Transient failures retry after roughly an hour while watching. Permanent rejections leave the queue. Original TSVs remain local. Full, invalid and oversized samples stay local.

## Verifying the recorder

The watcher accepts only this release’s WTP marker, version and build. A different operator build cannot be authorized by renewing consent. For interactive reports the watcher uses PowerShell 7 to check the local Colonization process, its start time and the SHA-256 of its loaded DLL file. Keep the game open until the watcher acknowledges the interval. An exited game, unreadable module or mismatch leaves the report local. For completed batch runs it checks Engine’s recorded process and full DLL hash. These checks guard against configuration mistakes. A local machine can fabricate results, so research data still require review.

## Upgrading from 1.0

The desktop producer version changes to 1.1.0. Close the previous watcher first. A 1.0 grant does not authorize this release. If you have packets pending, review them with the original kit before changing versions. Withdrawing clears pending copies. Keep your old profile ID privately if you might request deletion. Opting in to 1.1.0 starts a new consent period and profile ID. Earlier reports are ineligible.

Browsing a save or opening the stock game sends nothing. Confirming an AI trial never enables the watcher. If you have separately allowed autonomous contributions and run the watcher for this kit, completed eligible trials can contribute reports like other Engine jobs.
