/// Internal acknowledgment; never a partner message, a despatch, or a physical receipt.
Class BasketGuard.PartnerProduction.Reply Extends Ens.Response
{
Property Correlation As %String(MAXLEN = 80);
Property Outcome As %String(MAXLEN = 16);
Property TraceSession As %String(MAXLEN = 32);
}
