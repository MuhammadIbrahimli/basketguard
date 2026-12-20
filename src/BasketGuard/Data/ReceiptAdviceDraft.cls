/// Append-only local draft; no network sender, CSP route, or native warehouse writes.
Class BasketGuard.Data.ReceiptAdviceDraft Extends %Persistent
{
Property receiptUid As %String(MAXLEN=64) [ Required ];
Property shipmentUid As %String(MAXLEN=128) [ Required ];
Property draftUid As %String(MAXLEN=64) [ Required ];
Property inputDigest As %String(MAXLEN=64) [ Required ];
Property artifact As %Stream.GlobalCharacter [ Required ];
Index ByReceipt On receiptUid [ Unique ];
Index ByShipment On shipmentUid [ Unique ];
Index ByDraft On draftUid [ Unique ];
}
