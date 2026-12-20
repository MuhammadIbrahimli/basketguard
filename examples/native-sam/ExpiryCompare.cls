/// Disposable native outcomes rank expired lots off the pick face first, then routing near expiry.
Class BasketGuardSpike.SAM.ExpiryCompare Extends Ens.Rule.Definition
{
Parameter RuleAssistClass = "Ens.Rule.GeneralBusinessRuleAssist";
XData RuleDefinition [ XMLNamespace = "http://www.intersystems.com/rule" ]
{
<ruleDefinition alias="" context="SC.Core.BP.Message.ComparatorContext">
<ruleSet name="" effectiveBegin="" effectiveEnd="">
<rule name="More expired pulled in A"><when condition="(optionA.ExpiredPulled&gt;optionB.ExpiredPulled)"><return>"A"</return></when></rule>
<rule name="More expired pulled in B"><when condition="(optionA.ExpiredPulled&lt;optionB.ExpiredPulled)"><return>"B"</return></when></rule>
<rule name="More near-expiry routed in A"><when condition="(optionA.NearExpiryRouted&gt;optionB.NearExpiryRouted)"><return>"A"</return></when></rule>
<rule name="More near-expiry routed in B"><when condition="(optionA.NearExpiryRouted&lt;optionB.NearExpiryRouted)"><return>"B"</return></when></rule>
<rule name="Equal verified impacts"><when condition="1"><return>"equal"</return></when></rule>
</ruleSet>
</ruleDefinition>
}
}
