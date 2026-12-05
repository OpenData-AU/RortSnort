// Click any table header to sort that column (click again to reverse). Works on tables added later too.
(function () {
  const MULT = {k: 1e3, m: 1e6, b: 1e9};
  function key(cell) {
    const raw = (cell.dataset.sort ?? cell.textContent).trim();
    const t = raw.split("\n")[0].trim();
    if (t === "" || t === "–" || t === "-") return {n: null, s: ""};
    const money = t.match(/^(-?)\$?\s*(-?[\d,]*\.?\d+)\s*([kmb])?(\b|%|×)?/i);
    if (money && /^[-$\d]/.test(t) && !/^\d{4}-\d{2}/.test(t)) {
      let n = parseFloat(money[2].replace(/,/g, "")) * (MULT[(money[3] || "").toLowerCase()] || 1);
      if (money[1] === "-") n = -n;
      return {n, s: t};
    }
    return {n: null, s: t.toLowerCase()};
  }
  document.addEventListener("click", e => {
    const th = e.target.closest("th");
    if (!th || e.target.closest("a, button, input, select")) return;
    const headRow = th.parentElement, table = th.closest("table");
    if (!table || table.hasAttribute("data-fixed-order")) return;
    const col = [...headRow.children].indexOf(th);
    // Data rows only: everything after the header row. A table written without <thead> gets its header row put
    // in the implicit <tbody>, so never take tBodies[0] wholesale; skip any row made of <th> cells as well.
    const all = [...table.rows];
    let rows = all.slice(all.indexOf(headRow) + 1);
    rows = rows.filter(r => r.cells.length > col && !r.querySelector("td[colspan]") && ![...r.cells].every(c => c.tagName === "TH"));
    if (rows.length < 2) return;
    const dir = th.dataset.dir === "asc" ? "desc" : "asc";
    headRow.querySelectorAll("th").forEach(h => { delete h.dataset.dir; h.removeAttribute("aria-sort"); });
    th.dataset.dir = dir;
    th.setAttribute("aria-sort", dir === "asc" ? "ascending" : "descending");
    const keyed = rows.map(r => [key(r.cells[col]), r]);
    const numeric = keyed.filter(([k]) => k.n !== null).length >= keyed.filter(([k]) => k.s !== "").length / 2;
    keyed.sort(([a], [b]) => {
      let c;
      if (numeric) c = (a.n ?? -Infinity) - (b.n ?? -Infinity);
      else c = a.s.localeCompare(b.s, undefined, {numeric: true});
      return dir === "asc" ? c : -c;
    });
    // Re-append each row within its own section, so the header row and any other <tbody> stay where they are.
    const slots = rows.map(r => r.parentElement);
    const anchors = rows.map(r => r.nextSibling);
    const parent = slots[0];
    if (slots.every(p => p === parent)) {
      const after = anchors[anchors.length - 1];  // whatever followed the last data row (usually nothing)
      keyed.forEach(([, r]) => parent.insertBefore(r, after && !rows.includes(after) ? after : null));
    }
  });
})();
