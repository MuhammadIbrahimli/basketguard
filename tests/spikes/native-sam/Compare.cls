/// CI-only, never installed by BasketGuard. Prefer more complete orders today,
/// then lower modeled spend. Equal inputs compare equal.
Class BasketGuardSpike.SAM.Compare Extends Ens.Rule.Definition
{
Parameter RuleAssistClass = "Ens.Rule.GeneralBusinessRuleAssist";

XData RuleDefinition [ XMLNamespace = "http://www.intersystems.com/rule" ]
{
<ruleDefinition alias="" context="SC.Core.BP.Message.ComparatorContext">
<ruleSet name="" effectiveBegin="" effectiveEnd="">
<rule name="Compare verified impacts">
<when condition="1=1">
<return>##class(BasketGuardSpike.SAM.Shortage).Compare(context.optionA,context.optionB)</return>
</when>
</rule>
</ruleSet>
</ruleDefinition>
}
}
