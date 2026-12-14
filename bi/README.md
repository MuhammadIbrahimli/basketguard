# Who to call on Monday

Open [BasketGuard-suppliers.pbip](BasketGuard-suppliers.pbip) in Power BI Desktop with the adjacent Report and SemanticModel folders intact.

1. Start BasketGuard with [the installer](../README.md#install). The default web port is 42773, which is also the report's default **WebPort**. If you chose another port with `BASKETGUARD_PORT`, use that one in the next step.
2. In **Home → Transform data → Edit parameters**, set **WebPort** to match the gateway.
3. Choose **Refresh**. Select **Basic** for the local BasketGuard URL and enter the local demo credentials from the installation instructions. Keep credentials in Power BI's credential store.
4. Pick a supplier to filter both cards, the stacked bars and the call list. Clear the slicer to compare suppliers again.

The call list includes late deliveries and overdue shipments, ordered by days late, highest first. On-time % divides on-time deliveries by all completed deliveries. Overdue counts shipments that have missed their commitment and have yet to arrive.

Power Query imports the current JSON rows from `GET /api/basketguard/bi/supplier-shipments` using `Web.Contents`. Refresh after changing the app's as-of date. The report uses the same authentication as the dashboard and requires no ODBC driver or exported data files.
