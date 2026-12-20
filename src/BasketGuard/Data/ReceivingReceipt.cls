/// Append-only via BasketGuard.Receiving. No public route or edits to native PO history.
Class BasketGuard.Data.ReceivingReceipt Extends %Persistent
{
Property receiptUid As %String(MAXLEN=64) [ Required ];
Property shipmentUid As %String(MAXLEN=128) [ Required ];
Property issueUid As %String(MAXLEN=256) [ Required ];
Property inputDigest As %String(MAXLEN=64) [ Required ];
Property recordedAt As %TimeStamp [ Required ];
Property recordedBy As %String(MAXLEN=64) [ Required ];
Property artifact As %Stream.GlobalCharacter [ Required ];
Index ByReceipt On receiptUid [ Unique ];
Index ByShipment On shipmentUid [ Unique ];
Index ByIssue On issueUid;
}
