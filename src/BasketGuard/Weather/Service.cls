/// Interoperability business service: polls the weather source on a schedule
/// (Pool/CallInterval set on the production item, default every hour).
Class BasketGuard.Weather.Service Extends Ens.BusinessService
{

Parameter ADAPTER = "Ens.InboundAdapter";

/// "open-meteo" (live, with sample fallback) or "file" (bundled sample only).
Property Source As %String [ InitialExpression = "open-meteo" ];

Parameter SETTINGS = "Source:Basic";

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    set r = ##class(BasketGuard.Weather.Monitor).Poll(..Source)
    if r.%IsDefined("error") quit $$$ERROR($$$GeneralError, r.error)
    $$$LOGINFO("Humidity poll: "_r.readingsStored_" readings from "_r.source_"; "_r.action)
    quit $$$OK
}

}
