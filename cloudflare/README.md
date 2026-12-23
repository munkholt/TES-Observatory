# TES Observatory collector 0.1.0

**Collector template for mod authors.** This package is independent of the installed game. The checked-in template has no public route, preview or enabled intake. No service is provisioned by running the local checks. The Python helper runs in the external desktop tool, never in the game’s embedded Python. See [the desktop guide](../RESEARCH.md) for the integrated desktop watcher.

## Verify locally

Use Node.js 24 and pnpm 11, and Python 3.12 or newer. From this folder, run the following in PowerShell. Miniflare starts local processes and needs permission to write its local SQLite files. The dry run bundles the Worker without publishing it.

```powershell
$env:WRANGLER_SEND_METRICS = "false"
$env:WRANGLER_LOG_PATH = Join-Path $PWD 'scratch/wrangler.log'
pnpm install --frozen-lockfile --ignore-scripts
node --test test/*.test.mjs
python -B -m unittest discover -s test -p 'test_*.py'
python -B -m test.interchange
node test/smoke.mjs
node test/smoke.mjs scratch/synthetic.zip
pnpm exec wrangler deploy --dry-run
```

The smoke harness enables a **local** instance only. It submits valid and invalid archives, verifies create-only writes, retry behaviour, simultaneous budget requests, byte limits and pause. An oversized upload may receive a connection reset before its HTTP response if the emulator closes an unread stream. The handler test verifies rejection before reading that stream. Test that path on a private remote endpoint before public rollout.

## Connect the desktop tool

1. See [the client](client/contribute.py), [its test fixture](test/test_client.py) and [the shared column specification](schema.json). Retain the folder layout. Supply a closed UTF-8 TSV for **one** completed interval per call, normally five turns. The source must have a positive turn span and a single report header. Include the latest opening/closing stocks where available. Raw reports remain local.
2. Maintain consent and local identifiers outside the save. Store the operator destination and notice revision, an opaque per-mod and recipient profile ID, an opaque campaign ID retained across related saves, plus new run and batch IDs. Use `new_id()` for each distinct ID. Retain the same batch ID on a retry. Change the consent epoch whenever a user opts out, opts back in or changes recipient. Never enqueue historical intervals or intervals straddling a consent change. Discard pending contributions for the previous recipient. The original TSV is unaffected.
3. Build the trusted metadata from instrumentation. Supply numeric actor slots with actual control types, including AI opponents. Support human/normal, autonomous/observer, autonomous/batch and mixed/mixed with explicit owner transitions. Set mapSize, difficulty and speed to null if unknown. Use `seedPolicy` for the policy only. Unknown control, missing IDs or a bad version should hold the interval locally until resolved. Never infer consent from autoplay, an old report, a filename or the original game slot.
4. Call `enqueue(spool, policy, source, meta)` after the report is closed on an external background job. Use a private, user-writable directory and one writer per spool. For multiple simultaneous simulations, one desktop coordinator should collect the ready files and preserve each process’s metadata. Use a private source stream opened with `encoding="utf-8-sig", newline=""`. Do not parse every file in an existing reports directory. Handle errors outside the gameplay path and show queue status locally.
5. Call `drain(spool, read_current_policy)` periodically from one background consumer. It rechecks current consent on every file. An explicit withdrawal returns None. Raise on temporary settings read failures. On revocation call it immediately with `limit=0` to remove pending packets outside consent, even offline. In-flight or already stored objects require a separate removal process. The queue retains up to 64 MiB by default, accepts one active consumer, and delays failed packets roughly an hour. Rejected packets leave the spool. Keep counts available locally without writing names, request bodies or URLs to public logs.
6. Only a user-selected sharing grant should produce `tes-approved`. Requests with this flag remain in the private operator bucket. The flag is advisory evidence for review, never a forwarding instruction. No module in this package forwards to other operators.

**Porting.** Configure each mod independently. Set MOD_ID and comma-separated MOD_VERSIONS in the Worker, and update that mod’s static list of allowed yield codes in schema.json for both client and Worker. Set build to the actual hex revision, observatory to the numeric semver of the installed recorder and notice to the accepted vN. Keep the report schema version separate. Recordings omit names, paths, coordinates, free text, raw seeds and exact dates. Stable profile and campaign IDs are pseudonymous. Tell contributors about retention, processing, withdrawal, what their operator can see and network metadata.

## Protocol

`POST /v1/reports` over HTTPS with Content-Type application/zip and a known Content-Length. No URL parameters, redirects, embedded secrets or cloud credentials. The canonical ZIP contains only manifest.json, city.tsv and yield.tsv in that order. Each member uses DEFLATE, fixed safe metadata, no extra fields, comments, descriptors or nested archives. Source contributors can export broader reports privately. This endpoint accepts only the restricted research schema. It validates structure, row types, mod, version, notice, known yields, relationships and bounds, then rebuilds the ZIP. A malicious submitter can invent numerical measurements. Treat community reports as untrusted observations.

```text
<mod>/<version>/u_<user>/s_<save>/r_<run>/<mode>-T000209-T000214-b_<batch>.zip
```

| Result | Client behaviour |
|---|---|
| 201 stored or 200 duplicate | Acknowledge and remove the queued copy |
| 409 batch_conflict | Stop sending this batch and review the producer |
| 411, 413, 415, 422 | Reject and retain the original local report |
| 429 or 503, timeout or lost receipt | Delay and retry identical bytes with current consent |

Limits are 256 KiB compressed, 2 KiB manifest, 64 KiB cities and 1.5 MiB yields, 512 cities and 18,000 yield rows. Oversized intervals stay local. The Worker expects LF line endings and numeric ASCII data. Missing measurements remain blank. The server applies an edge rate limit of 30 per minute per connection IP and a serialized, per-deployment SQLite Durable Object budget of 1,000 admitted attempts or 32 MiB of rebuilt archives per UTC day. Retries also spend this allowance. Operators must still monitor actual [Workers](https://developers.cloudflare.com/workers/platform/pricing/), [Durable Objects](https://developers.cloudflare.com/durable-objects/platform/pricing/) and [R2](https://developers.cloudflare.com/r2/pricing/) usage. These application limits and [alerts](https://developers.cloudflare.com/billing/manage/budget-alerts/) do not cap account charges.

## Private staging for the operator

Do this only in the intended account with approval for cloud resource creation. One-time Wrangler sign-in is interactive. Do not send passwords, OAuth codes or keys to other people. Check the selected account and confirm that R2 is already enabled. If activation or payment is required, stop for the account owner. Use unique, unused Worker and R2 bucket names. Do not claim existing resources. Each fork uses its own account, destination and subscription.

```powershell
pnpm exec wrangler login
pnpm exec wrangler whoami
pnpm exec wrangler r2 bucket list
```

Review wrangler.jsonc and choose a unique Worker and bucket in your own account, keep INTAKE off, workers_dev false and preview_urls false, and keep public routes absent. Verify the Worker name is unused in the dashboard. Replace every example bucket name and prefix below before use. Never run these creation commands against an existing deployment. For a different account jurisdiction, use matching bucket settings and endpoints.

```powershell
pnpm exec wrangler r2 bucket create replace-with-your-private-bucket
pnpm exec wrangler r2 bucket lifecycle add replace-with-your-private-bucket research-expiry wtp/ --expire-days 45
pnpm exec wrangler r2 bucket lifecycle list replace-with-your-private-bucket
pnpm exec wrangler deploy --dry-run
pnpm exec wrangler deploy
```

Replace the lifecycle prefix when changing mod IDs. Confirm [expiry](https://developers.cloudflare.com/r2/buckets/object-lifecycles/) and public access disabled in R2. The Worker only needs the [REPORTS binding](https://developers.cloudflare.com/r2/api/workers/workers-api-usage/) to the private intake bucket. Quota storage is separate. This configuration creates no general upload URL. Confirm paused status and no routes after deployment. Use a separate approved protected staging route and synthetic data for remote testing. Check CPU usage on realistic worst-case intervals, oversized handling, actual limits, recovery, contribution withdrawal and retention before enabling public intake. A one-time successful upload cannot establish operating cost or safety. Revert to the paused configuration and remove route exposure to stop intake. Keep retention active. Roll back with the previous verified release and its compatible migration history.

## Sharing research

Offer an additional, separate opt-in if you intend to share data with TES. Keep intake and reviewed exports in different private buckets. Recheck consent, remap IDs for the recipient and review all content before sharing. Prefer a short-lived [signed GET link](https://developers.cloudflare.com/r2/api/s3/presigned-urls/) for a specific reviewed object. For recurring access use only an [Object Read only credential](https://developers.cloudflare.com/r2/api/tokens/) restricted to the approved bucket and revoke it when collaboration ends. See HOSTING.md for the full operator procedure. No sharing bucket, automatic forwarding or third-party access is created here.
