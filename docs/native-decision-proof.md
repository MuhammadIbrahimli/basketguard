# Native SCO proof: one decision and Undo

No sign-in or demo seat required. This receipt records a test on a fresh SCO install with contest sample data. The first receipt below is historical. The separately dated 1.6.0 checkpoint reran the same decision and matched both packaged-input fingerprints against the live build record. Neither live check performed a write.

## What the clean-install test observed

The test chose **Chase Cocoa Ridge Chocolatiers' late truck** through native SCO Workflow. It read the same shipment through SCO's Data API before the decision, after the decision, and after Undo. The decision recorded a requested arrival. It did not contact the supplier, confirm receipt, or change the estimate.

Native record: `SC_Data.SupplyShipment` · `d9882c88-e199-4d8b-a7c6-42243814230c`. All times are UTC.

| Native field | Before | After deciding | After Undo |
| --- | --- | --- | --- |
| `requestedTimeOfArrival` | `2026-12-10T09:00:00Z` | `2026-12-14T08:00:00Z` | `2026-12-10T09:00:00Z` |
| `estimatedTimeOfArrival` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` | `2026-12-08T09:00:00Z` |

Source: [exact tested checkout `da2210e57dbe116705e7506656dafc1a98d12e65`](https://github.com/MuhammadIbrahimli/basketguard/commit/da2210e57dbe116705e7506656dafc1a98d12e65) · [native readback test](https://github.com/MuhammadIbrahimli/basketguard/blob/da2210e57dbe116705e7506656dafc1a98d12e65/tests/test_api.py) · [passing GitHub Actions run 50611527254](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50611527254). The [clean-install job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50611527254/job/156168757041) recorded the before/after/Undo values and computed fingerprints; the [cloud-image job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50611527254/job/156168757246) compared its freshly built image to the same checkout over HTTP. GitHub may require sign-in to view job logs.

## Verified 1.6.0 checkpoint

On December 20, 2026 at about 12:43 UTC, an anonymous GET of the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) reported the two values below. Both passing jobs in [run 50623404852](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50623404852) used the [1.6.0 checkout](https://github.com/MuhammadIbrahimli/basketguard/commit/7e9052f19697b0ed19a8b622ee0cabfda3ce268d) and reported the same pair. The [clean-install job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50623404852/job/156205904923) verified the same truck and before/after/Undo values shown above. The [cloud-image job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50623404852/job/156205904575) checked the freshly built image over HTTP.

| Live field | Verified 1.6.0 value |
| --- | --- |
| `appInputsSha256` | `1695440e73f2874d385b8bbfe8ea97e9197ba8ecf3e0e91c2e36d754779e3e10` |
| `seedInputsSha256` | `b407e87d706f3665360478cc49479ca7f9f41bdfcb245df0fbb3afe75d4703c2` |

## Check a later release without reading code

1. Open the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info). Note both fields above. If the response is unavailable or has no fingerprints, the match is unverified.
2. Open [GitHub Actions for BasketGuard](https://github.com/MuhammadIbrahimli/basketguard/actions), then open a successful **Clean install and tests** run on `main` for the release you are checking. In its summary, find the two packaged-input fingerprints and the native decision/Undo receipt. If you open the logs instead, search the clean-install job for `appInputsSha256` and `BASKETGUARD_JUDGE_RECEIPT`. GitHub may ask you to sign in to read logs.
3. Check that **both** values match the live response. If they differ or no successful run shows the pair, treat the live match as unverified. Use the dated receipt only for the pinned checkout it names, not as evidence of the newer release.

A match covers the **listed app inputs and bundled seed inputs** only. It does not identify the full deployed Git commit, whole image or current database, and a live GET does not prove a live decision was written. See [fingerprint scope](build-provenance.md).

## Archived verification command

The original 10:29 UTC checkpoint used the pair below. Keep these values when checking that historical record; do not expect them to match a later build.

```sh
python3 scripts/check_live_build_match.py \
  --app e6c3414935a1f4ec08fec771f20687e3003c7d077d5f1854db48643056daef2e \
  --seed b407e87d706f3665360478cc49479ca7f9f41bdfcb245df0fbb3afe75d4703c2
```

[Read-only dashboard snapshot](https://muhammadibrahimli.github.io/basketguard/).
