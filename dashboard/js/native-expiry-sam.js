/* One read-only matching check for the existing expiry decision; no automatic request. */
{
  const panel = document.getElementById("expirySam");
  if (panel && !STATIC && typeof panel.querySelector === "function") {
    panel.hidden = false;
    const details = panel.querySelector("details");
    const notice = panel.querySelector("[role=status]");
    const button = panel.querySelector("button");
    const answer = panel.querySelector("[data-expiry-result]");
    const rows = panel.querySelector("tbody");
    const evidence = panel.querySelector("[data-expiry-evidence]");
    let generation = 0, expiration;
    const clear = message => {
      ++generation;
      clearTimeout(expiration);
      answer.hidden = true;
      rows.replaceChildren();
      notice.textContent = message;
      button.disabled = false;
    };

    details.addEventListener("toggle", () => {
      if (!details.open) clear("Check again before using this comparison.");
    });
    document.addEventListener("click", e => {
      if (e.target.closest("#warehouse button, #applyAsof, #resetDemo, #freshDemo, #pollWeather"))
        clear("Warehouse may have changed. Check again before using this comparison.");
    }, true);

    button.addEventListener("click", async () => {
      clear("Checking the current expiry decision and lots…");
      button.disabled = true;
      const request = generation, ctrl = new AbortController();
      const timeout = setTimeout(() => ctrl.abort(), 1600);
      try {
        const wire = await fetch(API + "/native-sam-expiry", {cache:"no-store",redirect:"error",signal:ctrl.signal});
        if (!wire.ok) throw Error("No expiry comparison");
        const r = await wire.json();
        if (request !== generation) return;
        if (r.status === "stale") return clear("No recorded native run matches these lots or plan date.");
        const p = r.result;
        if (r.status !== "matched" || !p || !/^[A-Fa-f0-9-]{36}$/.test(r.issueUid) ||
            !document.querySelector("#warehouse .case[data-issue='" + r.issueUid + "']") ||
            p.model.caseKey !== r.caseKey || p.model.kind !== "expiry" ||
            !/^\d+$/.test(p.evidence.run) || p.outcomes.length !== 3 ||
            p.outcomes.some((o,i) => o.key !== ["pull-route","pull-expired","leave"][i] ||
                !Number.isInteger(o.expiredPulled) || !Number.isInteger(o.nearExpiryRouted)))
          return clear("No verified comparison for the expiry decision shown. Try again when its card is ready.");
        const labels = {"pull-route":"Pull expired and mark eligible lots for local sale",
                        "pull-expired":"Pull only the expired lots",leave:"Leave in the racks"};
        for (const o of p.outcomes) {
          const tr = rows.insertRow();
          const name = labels[o.key] + (o.key === p.nativeRecommendation ? " · SCO ranked first" : "");
          for (const cell of [name, o.expiredPulled, o.nearExpiryRouted]) tr.insertCell().textContent = cell;
        }
        evidence.href = "https://github.com/MuhammadIbrahimli/basketguard/actions/runs/" + p.evidence.run;
        notice.textContent = "Current expiry lots and Issue matched the saved Dec 14 SCO run at the time of this check. No new calculation.";
        answer.hidden = false;
        expiration = setTimeout(() => clear("Check again before using the comparison; the warehouse may have changed."), 20000);
      } catch (_) {
        if (request === generation) clear("The expiry comparison couldn’t be verified.");
      } finally {
        clearTimeout(timeout);
        if (request === generation) button.disabled = false;
      }
    });
  }
}
