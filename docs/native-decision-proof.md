# Native SCO proof: one decision and Undo

No sign-in or demo seat required for this page or the live build record. The latest dated checkpoint matches a fresh local SCO test with the packaged inputs behind the live demo. Older receipts below are historical. No live check performed a write.

## Verified 1.6.1 runtime: December 20, 2026, 19:07 UTC

**Matched both fingerprints.** At 19:07:36 UTC, the anonymous [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) returned HTTP 200 with the same packaged app and bundled seed fingerprints as both successful [main CI jobs](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50665600825) on [`ccaa573`](https://github.com/MuhammadIbrahimli/basketguard/commit/ccaa57317969158fc3cde95ad138c57eb07c6371).

| Field | Value from both CI jobs and the live GET |
| --- | --- |
| `appInputsSha256` | `1525c73db14833d12b2181bf8fac8a606438feb51af62381245c4f181e7bb1fe` |
| `seedInputsSha256` | `b407e87d706f3665360478cc49479ca7f9f41bdfcb245df0fbb3afe75d4703c2` |

In the [clean-install job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50665600825/job/156337954110), `BASKETGUARD_JUDGE_RECEIPT` shows the seeded Candy Canes truck's requested arrival change **Dec 10 09:00 → Dec 14 08:00 → Dec 10 09:00 UTC** after Undo. The estimate stayed **Dec 8 09:00 UTC**. The [2 GiB cloud-image job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50665600825/job/156337953865) independently checked its freshly built image's fingerprints over HTTP. This matches only the listed packaged inputs, not the full image, Git commit or current database; the live GET did not write data. If either hash changes, [repeat the comparison](#check-a-later-release-without-reading-code).

[Separate scheduled same-truck proof](native-scheduled-truck-proof.md): exact synthetic CI evidence for the local scheduled notice, native Workflow, partial receiving and the unsent ReceiptAdvice draft. Neither local operator workflow runs in the public demo.

## Verified final runtime: December 20, 2026, 16:51 UTC

**Historical 1.6.0 match.** At 16:51:22 UTC, an anonymous GET of the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) returned the pair below. Both successful jobs in [Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50651608991) used the exact [main runtime checkout `479cdcc`](https://github.com/MuhammadIbrahimli/basketguard/commit/479cdcc69838e52b2bc1925a4bb2d52f6e28b9a8) and reported the same pair.

| Field | Value from both clean jobs and the live GET |
| --- | --- |
| `appInputsSha256` | `d2c0d90bc14d81d57ceef2dc535b06ca52533b3c319fd91d4ae67931d8eb8dbd` |
| `seedInputsSha256` | `b407e87d706f3665360478cc49479ca7f9f41bdfcb245df0fbb3afe75d4703c2` |

The [clean-install job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50651608991/job/156294224470) logged `BASKETGUARD_JUDGE_RECEIPT` for the seeded Candy Canes truck: requested arrival **Dec 10 09:00 → Dec 14 08:00 → Dec 10 09:00 UTC** after Undo. The estimate stayed **Dec 8 09:00 UTC**. The [2 GiB cloud-image job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50651608991/job/156294224647) independently verified the freshly built image's fingerprints over HTTP. The live GET did not write data. This match covers only the listed app and bundled seed inputs, not the entire deployed commit or image or current database. If either live hash changes, [repeat the comparison](#check-a-later-release-without-reading-code).

## Verified checkpoint: December 20, 2026, 16:03 UTC

**Historical checkpoint.** At 16:03:14 UTC, an anonymous GET of the [live build record](https://basketguard.developer.iris-cloud.app/api/basketguard/build-info) returned the same packaged application and bundled seed fingerprints as two successful jobs in [Clean install and tests](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50646246986) on [main checkout `a0f24f6`](https://github.com/MuhammadIbrahimli/basketguard/commit/a0f24f6b4f01caecf58ba6c31ff57460ca5d73b4).

| Field | Value from both clean jobs and the live GET |
| --- | --- |
| `appInputsSha256` | `144af30efc7629dbc14b981485362e3db466f9720b3d4c57356eb9465bee8e14` |
| `seedInputsSha256` | `b407e87d706f3665360478cc49479ca7f9f41bdfcb245df0fbb3afe75d4703c2` |

The [clean-install job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50646246986/job/156277418273) recorded `BASKETGUARD_JUDGE_RECEIPT` for the same seeded truck: requested arrival went **Dec 10 09:00 → Dec 14 08:00 → Dec 10 09:00 UTC** after Undo. The estimate stayed **Dec 8 09:00 UTC**. The [cloud-image job](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50646246986/job/156277418644) independently checked the packaged fingerprints over HTTP. This check does not certify a live write, the current database, the whole deployed Git commit, or the entire image. If either live hash has changed, use [the later-release procedure](#check-a-later-release-without-reading-code), not this dated checkpoint.

## Archived clean-install receipt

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
