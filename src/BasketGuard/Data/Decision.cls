/// One decision Sam made on the dashboard: which SCO issue, which option, who, when and why.
Class BasketGuard.Data.Decision Extends %Persistent
{

Property issueUid As %String(MAXLEN = 256) [ Required ];

/// zone, shortage or expiry
Property kind As %String(MAXLEN = 16);

/// What the issue is about: the location or the part (SCO's impactedObjectId).
Property objectId As %String(MAXLEN = 64);

Property title As %String(MAXLEN = 256);

Property optionNumber As %String(MAXLEN = 10);

Property optionName As %String(MAXLEN = 128);

Property decidedBy As %String(MAXLEN = 64);

/// UTC
Property decidedAt As %TimeStamp;

Property why As %String(MAXLEN = 512);

/// Dollars still at risk after this choice, and dollars it protects compared with doing nothing.
Property costAfter As %Numeric(SCALE = 2);

Property valueProtected As %Numeric(SCALE = 2);

/// What BasketGuard did (JSON).
Property done As %String(MAXLEN = 4000);

/// Exact SQL before/after values. Empty for decisions made before 1.3.
Property journal As %Stream.GlobalCharacter;

Property path As %String(MAXLEN = 16);

Property undoneAt As %TimeStamp;

Property undoneBy As %String(MAXLEN = 64);

Property undoReason As %String(MAXLEN = 512);

Property reopenedIssue As %String(MAXLEN = 256);

Index IssueIdx On issueUid;

Index KindIdx On (kind, objectId, decidedAt);

}
