# Experiment runbook

Require the standard Civilization IV Colonization directory before submitting. If strict comparison diverges, record the first disagreement, omit timing conclusions and preserve the original reports. Compare equal handback horizons and verify the actual profile. Never continue an old queue with a different kit.

Read README.md and EVIDENCE.md first. Keep original saves, settings and binaries untouched. Never enable contributions for the user. Work locally. Confirm authorization for live play, inspect status and respect an occupied desktop. Use only one Engine controller for the installation. The packaged per-user reservation does not coordinate with a separate lab queue. On a shared desktop follow its owner’s reservation procedure before submitting. Read the queue first. Do not drain unrelated jobs.

1. State a falsifiable question, metric, denominator, duration, exclusions and stopping rule before running. For example, will two five-turn replays match every non-clock field and RNG checkpoint?
2. Record archive, overlay, save and plan hashes, version, player, reload preference, starting turn, duration, trace town and seed. Copy the example plans privately. Change one factor per comparison. Use check, then run. Preserve failed attempts.
3. Compare the original save hashes in expected.json. Private copies have rewritten mod headers. Verify job IDs, loaded DLLs, input hashes, baseline, exact coverage, event order, isolated output and restoration. Check two solos first. If stable, compare each concurrent replay to the same solo with --verify-repeat. Treat incomplete or divergent repeats separately. Use exclusive jobs for timing.
4. Report exposure and first differing turn or field, outcomes, missing data and limitations. Separate human, AI and mixed windows. Check food at growth without adding production twice. Keep receipts, losses and dispatches distinct. One seed cannot establish balance. Supply reproducible plans and anonymized counts. Keep raw logs, paths and saves private.
5. If interrupted follow README recovery rules. Stop on unknown sessions or unexpected edits. For another mod follow PORTING.md and its owner's permissions. Never publish or activate collection as part of testing.

## Statistical experiments

Follow the repeated-trial procedure in README.md. Predefine the primary metric, analysis unit, horizon, repetitions, exclusions and stopping rule. Keep strict replay failure distinct from data corruption. Preserve valid divergent trials for outcome analysis and disclose their frequency. Keep both variants together when resampling openings. Report uncertainty and avoid performance claims from divergent workloads. Do not infer the cause of divergence from an RNG checkpoint alone.

## Save browser

Use the [save browser](save_browser/README.md) to identify a trusted opening. Inspect the full path, mod, revision, turn, slot and reload setting. A readable header cannot certify the payload. Decline takeover unless the user authorized that trial. Use a fresh data directory. Leave the normal Load Game route available if validation fails. A cancelled trial has no comparable outcome. Keep original saves, job folders and personal details private.
