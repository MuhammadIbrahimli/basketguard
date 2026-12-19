# What Sam sees on Monday morning

[Back to the README](../README.md)

[![The BasketGuard dashboard: the day in one sentence and the "Do this first" block](https://raw.githubusercontent.com/MuhammadIbrahimli/basketguard/main/docs/dashboard.png)](https://basketguard.developer.iris-cloud.app/api/basketguard/)

As of Monday, December 14, 2026 (the contest snapshot), the dashboard opens with:

1. **One decision**, in large type: *23 store orders wait for 50 more Candy Canes (12 ct). Chase Cocoa Ridge Chocolatiers' truck that was expected Tue, Dec 8: its 440 units cover them once the supplier confirms. 2 more problems below.* Under it, one line that reconciles the counts: 304 open store orders ship by Mon, Dec 28 ($26,895); 127 of them are already past their ship date; 23 ($1,995) cannot be packed until more Candy Canes arrive.
2. **Do this first: decide in SCO**, the largest block. One card per open SCO issue, each with three options priced by SCO's issue analysis and a button that carries the choice out and closes the issue:
   - *Short part:* chase the supplier's truck that is already late (records CrunchCo's requested arrival on the truck; its expected arrival and the store orders stay as they are until the supplier confirms), buy the missing units from another listed supplier, or wait (the orders ship a day later).
   - *Damp air* (Open-Meteo weather for those days): move the stock above its limit to Mezzanine C, move only the worst item, or leave it.
   - *Spoiling lots:* pull the expired lots and sell the rest locally, pull only the expired lots, or leave them.

   Cards follow the clock, not the money: the overdue shortage first, then damp air (peaks within 48 hours), then lots that expire over days. Each option's dollars say what they are: money spent (short parts), stock still at risk (damp air) or stock lost (spoiling lots; the local-sale option assumes 50% recovery), with work time beside them. There is no summed "savings" figure. **Done today** lists what was decided, by whom and why, with **Undo**. The sheet replays Monday, December 14, and so does the weather: Open-Meteo's recorded weather for December 14 to 16 stands in for Monday's 48-hour forecast (set the as-of date to today for the live forecast).
   Under **Done today**, each decision says what it promises for the next shift and whether it held. A promise that did not hold comes back as a follow-up card that SCO raised through the same issue KPI. Try it: choose *Move only the worst items*, then press **Move the plan date to Tue, Dec 15 and check**.
3. **Your crew today.** The recommended options add up to about 75 crew-hours, more than one shift holds. Type the crew (6 people by default) and the shift length (8 hours) and BasketGuard fits the work in, by deadline and then by dollars protected per crew-hour: the late-truck call at 8 AM, the expired lots before noon, each zone move an hour before that zone's damp peak. It lists what waits for the next shift and what waiting costs, and says the work rates it assumes. **Save as SCO work orders** writes today's tasks as records of the SCO custom object `BGWorkOrder` through SCO's Data Model API (`/api/SC/scdata/v1/bgworkorders`); **Remove** deletes them.
4. **Five SCO Business KPIs** in one ruled row: supplier on-time %, % of stock that can no longer ship, late store orders, value of those orders, and peak humidity over the next 48 hours.
5. **Christmas Eve countdown:** every store order asked for by Dec 24, the day it lands (truck time from that store's past deliveries) and, when it lands after the asked day, why: the date is too close, a missing part, or waiting its turn for stock.
6. **Baskets at risk.** Each short part, the orders and dollars it blocks, and the next delivery, with how far away the truck was last reported. Delivery dates are *likely* dates: the supplier's promise plus that supplier's average delay so far. Under it, **What if more arrive?**: pick the part, how many units and the day they land, and see which store orders can then ship and which still wait. With the 50 Candy Canes the plan says are short arriving today, all 23 waiting orders ($1,995) can ship; with 20, ten of them can.
7. **Humidity** for the next 72 hours with the alert line. The SCO issue the feed opened is shown under the chart.
8. **Supplier scorecard** with on-time bars and shipments in transit past their promised date.
9. **Next lot to pick.** Choose an item and get the lot to pack first, plus the lots that were skipped and why.
10. **Move before the damp spell.** Each storage zone's expected indoor peak for the coming forecast, and the stock that will sit above its humidity limit, with where to move it: *Caramel Popcorn Tin: 2,040 units from Dock A to Mezzanine C, caramel turns sticky above 60%* (the zone peaks follow the outside weather). Only stock that can still ship is moved (the same 21-day rule as the lot API), and moves stay within each zone's free capacity.
11. The **lots that cannot ship** because they are expired or expire within 21 days.
12. **Revenue by basket**, shipped and still open.

An **As of** date at the top lets Sam replay any day. Changing it rebuilds the cubes, so the KPIs and the plan always agree.

The page is laid out like a printed shipping sheet: paper, ink, one green for what is fine and brick red only for real problems, so the eye goes to the first step. Fonts ship with the app ([SIL OFL](../dashboard/fonts/README.md)).
