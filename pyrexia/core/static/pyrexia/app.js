"use strict";

// "4 h ago" must never be out of date: reload the first screen every minute, and at
// once when a phone returns to a tab it had left open.
if (document.body.hasAttribute("data-keep-fresh")) {
  const loaded = Date.now();
  const refresh = () => {
    if (!document.hidden && Date.now() - loaded >= 60_000) location.reload();
  };
  setInterval(refresh, 5_000);
  document.addEventListener("visibilitychange", refresh);
  addEventListener("pageshow", (event) => { if (event.persisted) location.reload(); });
}

// A double tap on Save must not log a dose twice.
for (const form of document.querySelectorAll("main form")) {
  const button = form.querySelector("button[type=submit]");
  form.addEventListener("submit", () => { button.disabled = true; });
  addEventListener("pageshow", () => { button.disabled = false; });
}

// Doses: show the medicine's unit and suggest the last amount this person had of it.
const medicine = document.getElementById("id_medicine");
if (medicine) {
  const read = (id) => JSON.parse(document.getElementById(id).textContent);
  const units = read("units");
  const lastAmounts = read("last-amounts");
  const amount = document.getElementById("id_amount");
  const showUnit = () => {
    const unit = units[medicine.value];
    document.getElementById("unit").textContent = unit ? `in ${unit}` : "";
  };
  showUnit();
  medicine.addEventListener("change", () => {
    showUnit();
    amount.value = lastAmounts[medicine.value] ?? "";
  });
}
