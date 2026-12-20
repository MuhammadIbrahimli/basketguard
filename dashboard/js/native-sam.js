/* A current-case match is opt-in, short-lived, and never a live SAM run. */
{
  const section = document.getElementById("currentSam");
  if (section && !STATIC && typeof section.querySelector === "function") {
    section.hidden = false;
    const details = section.querySelector("details");
    const shortcut = document.getElementById("openCurrentSam");
    const feedback = section.querySelector("[role=status]");
    const results = section.querySelector("[data-results]");
    const judgeLink = section.querySelector("[data-evidence]");
    const rows = section.querySelector("tbody");
    const scope = section.querySelector("[data-scope]");
    const verify = section.querySelector("button");
    let seq = 0, expiry, request, ready;
    const invalid = msg => {
      ++seq;
      request?.abort();
      request = undefined;
      clearTimeout(expiry);
      results.hidden = true;
      rows.replaceChildren();
      feedback.textContent = msg;
      verify.disabled = false;
    };
    details.addEventListener("toggle", () => {
      if (!details.open) invalid("Check again after changing the plan.");
    });
    document.addEventListener("click", e => {
      if (e.target.closest("#warehouse button, #applyAsof, #resetDemo, #freshDemo, #pollWeather"))
        invalid("Warehouse may have changed. Check again before using this comparison.");
    }, true);
    document.addEventListener("basketguard:decision-refresh", () => {
      ready = undefined;
      invalid(demoBusy ? "This warehouse is not available. Use the read-only snapshot." :
        "Warehouse plan is refreshing. Check again after the first decision is ready.");
    });
    document.addEventListener("basketguard:decision-ready", event => {
      ready = event.detail;
      if (shortcut) shortcut.hidden = !ready?.issue;
      invalid(ready?.issue ? "Check whether a saved SCO run matches this shortage." :
        "There is no current first shortage decision to check.");
    });
    const check = async () => {
      if (verify.disabled || demoBusy) return;
      const expected = ready;
      if (!expected?.issue || document.querySelector("#firstDecision[data-issue]")?.dataset.issue !== expected.issue) {
        invalid("The first shortage decision is not ready. Check again when its card appears.");
        return;
      }
      invalid("Checking the current warehouse inputs…");
      verify.disabled = true;
      const token = seq, ctrl = request = new AbortController();
      try {
        const reply = await get("/native-sam-case", {redirect: "error", signal: ctrl.signal});
        if (token !== seq || demoBusy || ready !== expected) return;
        if (reply.status === "stale") return invalid("No native run matches this plan. The saved example below is not current.");
        const p = reply.result, current = document.querySelector("#firstDecision[data-issue]");
        if (reply.status !== "matched" || !p || !current || current.dataset.issue !== expected.issue ||
            reply.issueUid !== expected.issue || p.model?.asOf !== expected.asOf)
          return invalid("No verified comparison for the currently displayed decision. Try again when its card is ready.");
        if (p.model.caseKey !== reply.caseKey || p.model.inputDigest !== reply.inputDigest ||
            !/^\d+$/.test(p.evidence.run) || p.outcomes.length !== 3 ||
            p.outcomes.some((o, i) => o.key !== ["wait", "early", "buy"][i] ||
                           !Number.isInteger(o.ready) || !/^\d+\.\d{2}$/.test(o.purchaseCostUsd)))
          return invalid("No verified comparison for this decision.");
        const names = {wait: "Wait for scheduled receipts", early: "This truck arrives today (unconfirmed)",
                       buy: "Buy " + p.model.buyUnits + " units for " + p.model.buyArrival.slice(0,10)};
        for (const o of p.outcomes) {
          const tr = rows.insertRow();
          for (const value of [names[o.key] + (o.key === p.recommended ? " · SCO ranked first" : ""), o.ready, "$" + o.purchaseCostUsd])
            tr.insertCell().textContent = value;
        }
        scope.textContent = p.model.partName + " · " + p.model.asOf.slice(0,10) +
          " · Open orders using this part, ready by today’s end in the 14-day plan.";
        judgeLink.href = "https://github.com/MuhammadIbrahimli/basketguard/actions/runs/" + p.evidence.run;
        feedback.textContent = "Current inputs match the saved SCO run as of this check. This is not a fresh calculation.";
        results.hidden = false;
        expiry = setTimeout(() => invalid("Check again before using the comparison; the warehouse may have changed."), 20000);
      } catch (_) {
        if (token === seq) invalid("Couldn’t verify the current case. The saved example below is not current.");
      } finally {
        if (token === seq) {
          request = undefined;
          verify.disabled = false;
        }
      }
    };
    verify.addEventListener("click", check);
    if (shortcut?.addEventListener) {
      shortcut.addEventListener("click", event => {
        event.preventDefault();
        details.open = true;
        section.scrollIntoView({block: "start"});
        return check();
      });
    }
  }
}
