# One SCO truck: from ETA to receiving

**Cocoa Ridge truck `d9882c88-e199-4d8b-a7c6-42243814230c` throughout.** This is a [disposable 2 GiB CI test](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50640763396/job/156260236875) against contest data, not a live warehouse event. The scenario clock is **14 Dec 2026, 08:00 UTC**. [Read the measured JSON](native-truck-chain-receipt.v1.json).

| Step | What SCO recorded for this truck |
| --- | --- |
| 1. Revise expected arrival | A synthetic, schema-checked UBL notice went through local SCO Production (session `15`). `estimatedTimeOfArrival` moved **Dec 8 → Dec 9, 09:00 UTC**. The three shipment lines stayed unchanged; there was no actual arrival yet. |
| 2. Request, then record a reply | Refreshed Issue `3BB7BDBE-FC86-11F1-A69A-1A73DBA17F31` selected option **1** through SCO Workflow. `requestedTimeOfArrival` became **Dec 14, 08:00 UTC** while the estimate stayed **Dec 9, 09:00 UTC**. The operator then recorded a **synthetic confirmation** for Dec 14, 08:00 UTC. That was not a physical receipt. |
| 3. Reconcile partial receipt | Receipt `LAB-DEC14-CANDY`: the test recorded `actualTimeOfArrival` at **Dec 14, 08:00 UTC** from a simulated dock observation. Of **440 Candy Canes dispatched**, **430 were observed**, **420 accepted** into one native lot, **10 rejected**, and **10 short**. Eligible stock went **70 → 490**; this truck contributed **zero** future inbound. |
| 4. Protect received stock | Receiving before confirmation or with a missing manifest line was refused without changing state. An identical receipt retry added nothing. After receiving, both the earlier ETA Undo and the Workflow chase Undo were refused; the arrival and accepted stock stayed intact. No new PO or replacement shipment was created. |

## All three shipment lines

| Seeded item | Dispatched | Observed | Accepted into stock | Rejected | Short |
| --- | ---: | ---: | ---: | ---: | ---: |
| PART015 | 60 | 60 | 0 | 60 | 0 |
| PART002 | 370 | 0 | 0 | 0 | 370 |
| PART001 (Candy Canes) | 440 | 430 | 420 | 10 | 10 |

Rejected and missing quantities did not enter stock. Request timing and the operator-recorded confirmation are [asserted by the test](https://github.com/MuhammadIbrahimli/basketguard/blob/d60c39890741564a1811d418c9995b10080a93b9/examples/native-receiving/test_local_truck_chain.py#L181-L219); the public JSON is a receipt and trace, not a copy of the confirmation record. Its source checksums identify the [original CI artifact](https://github.com/MuhammadIbrahimli/basketguard/actions/runs/50640763396/artifacts/17372052872). The test matched the same native IDs across separate records; there is no persisted automatic link between all the steps.

The SCO Production reply was internal. **No delivery or acknowledgement went to a partner.** The test did not use the public demo or a supplier system.
