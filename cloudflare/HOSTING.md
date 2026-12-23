# Host Observatory for your mod

**Operator guide · 23 December 2026**

Use the [local integration guide](README.md) for the collector's exact binding names, checks and staging commands. The template is disabled. Remove the supplied TES research.json before configuring your own recipient. The external desktop tool manages consent. See the kit’s RESEARCH.md for player choices. Deployment and sharing review remain separate operator decisions.

## Decide who receives the data

Run a Cloudflare Worker and private R2 Standard bucket in your own account. Your mod's copy of Observatory sends only to your configured HTTPS destination. You control access, retention and whether to offer research sharing with TES. Keep the collector disabled until you have a working endpoint and have tested desktop consent and withdrawal. A missing configuration leaves local exports available. It must never redirect uploads to the TES maintainer.

We recommend sharing a reviewed sample with the TES maintainer to help compare economic behaviour across mods. Only include records for which the player has opted into that additional use. You can also keep the entire dataset private.

## Set up the first collection

1. **Storage.** Activate [R2](https://developers.cloudflare.com/r2/get-started/) in your account and create a private Standard bucket for your mod. Leave public access and public domains off. Use a disposable bucket for the pre-release checks. If you intend to share a subset with TES, create a second private bucket expressly for approved exports.
2. **Collector.** Deploy the matching Observatory intake Worker in your own Cloudflare account. Under the Worker's bindings add an [R2 bucket binding](https://developers.cloudflare.com/r2/api/workers/workers-api-usage/) to the intake bucket. Use the binding name documented by the released collector. Keep the sharing bucket outside the public upload path. The collector accepts submissions only. Disable public download, directory listing, deletion and arbitrary object names.
3. **Mod build.** Set a stable mod ID, the actual release version, your Worker URL, the operator name, contact, retention period and the privacy notice version. Include a separate Observatory version and report schema revision. Update the accepted version list at the receiver before shipping a new build. No Cloudflare secret belongs in the client or public source.
4. **Costs.** Set conservative total upload bytes and object counts, request limits, maximum compressed and expanded batch sizes, and a switch to pause collection. Reject new uploads before writing when a limit is reached. Use [lifecycle expiry](https://developers.cloudflare.com/r2/buckets/object-lifecycles/) in both buckets and [billing alerts](https://developers.cloudflare.com/billing/manage/budget-alerts/). Check [R2 prices and included usage](https://developers.cloudflare.com/r2/pricing/) against all activity on your account. Alerts do not cap R2 charges. Include listing, reads, retained archives and validation operations in your budget.
5. **Acceptance.** Use synthetic reports first. Check that opting out makes no upload, automatic sharing never sends historical reports without consent, a retry produces one object, and an unavailable collector leaves play unaffected. Verify a human game, an autonomous run and a handover mid-game. Test revocation and expiry before inviting players.

## Mandatory compression and layout

Use one standard ZIP with DEFLATE-compressed entries per accepted batch. Include a versioned manifest and allowlisted tables. Upload the compressed bytes directly. Keep uncompressed diagnostic files local. Reject uncompressed entries, malformed or oversized submissions, nested archives, unexpected fields and unsafe names. Bound decompression and processing even for valid ZIPs. Treat every submission as untrusted.

The first four levels are mod, version, user and save, in that order. The worker constructs the key from validated fields. Use stable canonical IDs, never raw filesystem paths.

```text
<mod>/<version>/<user>/<save>/<run>/<mode>-T<first>-T<last>-<batch>.zip
wtp/4.2.1/u_81cd/s_da51/r_67c3/human-T0165-T0185-b_0032.zip
```

The shortened IDs above are illustrative. Use random opaque IDs in production.

- **User** means a random local research profile scoped to this mod and recipient. Never use a login, Steam ID, hardware identifier, account name or a hash of one. Keep it across versions with unchanged consent, and allow players to reset it. This approximates a contributing profile, not a count of people.
- **Save** groups a campaign's checkpoints under a random ID in a local sidecar. Retain the identity across normal saves and reloads where lineage is known. Assign a new run to each replay or divergent branch. If lineage is uncertain, start a new ID. Keep the native save format untouched.
- **Run and batch** distinguish repeated trials and incremental uploads. Reuse an ID only for a retry of the same batch. Create objects without overwriting existing ones. A conflicting retry must fail. Include interval boundaries, coverage and per-nation control in the manifest. Preserve mixed and unknown control states.
- **Mode** records human-led play, autonomous simulation or mixed control. Record the launch method separately. A player automating wagons is still playing.

Persistent IDs make this data **pseudonymous**. Explain that sessions can be linked within the agreed scope. Remove names, exact dates, free text, local paths and identifying ZIP metadata. Exclude saves, screenshots, logs and credentials. Review network logging separately. A connection can expose an IP address even if the package does not contain one.

## Suggested player choices

Use separate unchecked choices for ordinary play and autonomous simulations. Tell players which mod operator receives reports and how to inspect the data. Offer an additional unchecked option only if you intend to share with TES.

> Allow this mod's maintainer to include my opted-in reports in economic research shared with the TES maintainer. I can play and export locally without contributing.

Check current consent before transmitting a queued batch and before exporting a research subset. Do not mix different permissions in one archive. On withdrawal, stop future sends and remove pending uploads in that scope. Obtain new consent if the recipient or use changes. Explain how people can request deletion, what you retain and what happens to previously shared copies.

## How to share research with TES

**Preferred for occasional sharing.** Select permitted reports, remap profile and campaign IDs for the TES recipient, recheck the fields and upload a reviewed compressed export to the separate sharing bucket. Use different IDs for different recipients. Do not transfer the intake bucket or give TES access to your Cloudflare account.

1. In R2, open **Manage API Tokens** and create a dedicated [Object Read only token](https://developers.cloudflare.com/r2/api/tokens/) restricted to the sharing bucket. Keep the credentials locally in a secure S3 client profile. Leave the intake bucket out of scope.
2. Use that profile to create a [presigned GET link](https://developers.cloudflare.com/r2/api/s3/presigned-urls/) for one reviewed object. A 24-hour expiry is a reasonable starting point. With AWS CLI and a locally configured profile, substitute your actual bucket, object and R2 S3 endpoint below. Use the exact endpoint shown for that bucket's jurisdiction.

```text
aws s3 presign s3://my-mod-research-share/approved/sample.zip --profile observatory-share --region auto --endpoint-url https://ACCOUNT_ID.r2.cloudflarestorage.com --expires-in 86400
```

3. Send that link privately to the verified TES maintainer along with the mod/version, report schema, coverage, known exclusions and agreed use. Anyone holding the URL can use it during its lifetime. Keep it out of public issues, logs and screenshots. Test expiry and remove the shared object when the agreed window ends. [AWS CLI presign reference](https://docs.aws.amazon.com/cli/latest/reference/s3/presign.html)

**For regular collaboration.** Prefer issuing fresh links to reviewed batches. If both parties need ongoing access, create a dedicated, revocable **Object Read only** credential for TES scoped solely to the sharing bucket. Verify that every object there is approved, including future uploads. Supply the S3 endpoint and bucket name, and transfer the access key pair through an agreed secure secret-sharing channel. Never transfer an administrator credential or the owner's existing key. Revoke the grant when collaboration ends. Revocation stops future access and cannot recall downloaded copies.

The TES maintainer can analyse approved files locally without automatically copying them into TES cloud storage. Each operator remains responsible for their own account usage. If you prefer to share only aggregates, agree on the measures and aggregation level before exporting.
