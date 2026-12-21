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

// Charts: hovering or tapping shows the details of the nearest mark.
const tip = document.createElement("div");
tip.className = "tip";
tip.hidden = true;
document.body.append(tip);
for (const chart of document.querySelectorAll("[data-chart]")) {
  const marks = [...chart.querySelectorAll("[data-tip]")];
  const crosshair = chart.querySelector(".crosshair");
  const show = (event) => {
    let nearest, box, least = Infinity;
    for (const mark of marks) {
      const rect = mark.getBoundingClientRect();
      const x = rect.x + rect.width / 2 - event.clientX;
      // Columns are chosen by month alone, points by the closest one.
      const y = crosshair ? rect.y + rect.height / 2 - event.clientY : 0;
      if (x * x + y * y < least) [nearest, box, least] = [mark, rect, x * x + y * y];
    }
    if (!nearest) return;
    for (const mark of marks) mark.classList.toggle("active", mark === nearest);
    tip.textContent = nearest.dataset.tip;
    tip.hidden = false;
    const middle = box.x + box.width / 2;
    const left = Math.min(Math.max(8, middle - tip.offsetWidth / 2), innerWidth - tip.offsetWidth - 8);
    const above = box.y - tip.offsetHeight - 8;
    tip.style.left = `${left + scrollX}px`;
    tip.style.top = `${(above > 0 ? above : box.bottom + 8) + scrollY}px`;
    if (crosshair) {
      const frame = chart.getBoundingClientRect();
      const x = (middle - frame.x) * chart.viewBox.baseVal.width / frame.width;
      crosshair.setAttribute("x1", x);
      crosshair.setAttribute("x2", x);
      crosshair.removeAttribute("hidden");
    }
  };
  const hide = () => {
    tip.hidden = true;
    for (const mark of marks) mark.classList.remove("active");
    crosshair?.setAttribute("hidden", "");
  };
  chart.addEventListener("pointermove", show);
  chart.addEventListener("pointerdown", show);
  // A tap keeps its details on screen until the next tap elsewhere.
  chart.addEventListener("pointerleave", (event) => { if (event.pointerType === "mouse") hide(); });
  document.addEventListener("pointerdown", (event) => { if (!chart.contains(event.target)) hide(); }, true);
}

document.getElementById("year")?.addEventListener("change", (event) => event.target.form.requestSubmit());
