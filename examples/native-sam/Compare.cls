/// CI only: native SAM compares the actual per-snapshot impacts.
Class BasketGuardSpike.SAM.Compare Extends Ens.Rule.Definition
{
Parameter RuleAssistClass = "Ens.Rule.GeneralBusinessRuleAssist";

XData RuleDefinition [ XMLNamespace = "http://www.intersystems.com/rule" ]
{
<ruleDefinition alias="" context="SC.Core.BP.Message.ComparatorContext">
<ruleSet name="" effectiveBegin="" effectiveEnd="">
<rule name="More orders ready in A">
<when condition="(optionA.OrdersReadyThisShift&gt;optionB.OrdersReadyThisShift)"><return>"A"</return></when>
</rule>
<rule name="More orders ready in B">
<when condition="(optionA.OrdersReadyThisShift&lt;optionB.OrdersReadyThisShift)"><return>"B"</return></when>
</rule>
<rule name="Lower modeled purchase in A">
<when condition="(optionA.ModeledPurchaseCostUSD&lt;optionB.ModeledPurchaseCostUSD)"><return>"A"</return></when>
</rule>
<rule name="Lower modeled purchase in B">
<when condition="(optionA.ModeledPurchaseCostUSD&gt;optionB.ModeledPurchaseCostUSD)"><return>"B"</return></when>
</rule>
<rule name="Equal verified impacts">
<when condition="1"><return>"equal"</return></when>
</rule>
</ruleSet>
</ruleDefinition>
}
}
