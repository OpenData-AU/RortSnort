// Static site: electorate award grids with more rows than one page load the full list as JSON, then page and sort
// it here. Sorting covers every award in the list, not just the page on screen.
document.querySelectorAll(".electorate-awards[data-awards]").forEach(section => {
  const previous = section.querySelector('[data-step="-1"]');
  const next = section.querySelector('[data-step="1"]');
  if (!next) return;
  const tbody = section.querySelector("tbody");
  const range = section.querySelector(".award-range");
  const status = section.querySelector('[role="status"]');
  const size = Number(section.dataset.pageSize);
  const prefix = section.id === "grants" ? "/g/#" : "/c/#";
  const labels = {marginal_seat: "Marginal seat", near_election: "Near election"};
  const headers = [...section.querySelectorAll("th[data-sort-key]")];
  let page = 0;
  let awards;
  let sort = {key: "value", dir: "desc"};

  function row(item) {
    const tr = document.createElement("tr");
    const notice = tr.insertCell();
    const link = document.createElement("a");
    link.href = prefix + encodeURIComponent(item.id);
    link.textContent = item.organisation || item.id;
    const id = document.createElement("div");
    id.className = "small muted";
    id.textContent = item.id;
    notice.append(link, id);
    for (const flag of (item.flags || "").split(",").filter(Boolean)) {
      const badge = document.createElement("span");
      badge.className = "flag";
      badge.textContent = labels[flag];
      if (flag === "marginal_seat" && item.marginal_detail) badge.title = item.marginal_detail;
      notice.append(badge, " ");
    }
    const details = tr.insertCell();
    details.className = "small";
    const description = document.createElement("span");
    description.className = "muted";
    description.textContent = item.description || "";
    details.append(item.agency || "", document.createElement("br"), description);
    tr.insertCell().textContent = item.date || "–";
    const value = tr.insertCell();
    value.className = "num";
    value.textContent = fmtMoney(item.value);
    return tr;
  }

  async function load() {
    if (awards) return;
    const response = await fetch(section.dataset.awards);
    if (!response.ok) throw new Error(response.statusText);
    awards = await response.json();
  }

  function render() {
    const start = page * size;
    const end = Math.min(start + size, awards.length);
    tbody.replaceChildren(...awards.slice(start, end).map(row));
    range.textContent = `${start + 1}–${end} of ${awards.length.toLocaleString("en-AU")}`;
    status.textContent = `Showing ${section.id} ${range.textContent}`;
  }

  async function run(change) {
    previous.disabled = next.disabled = true;
    status.textContent = "Loading…";
    try {
      await load();
      change();
      render();
    } catch {
      status.textContent = "Could not load the awards. Try again.";
    } finally {
      previous.disabled = page === 0;
      next.disabled = !!awards && (page + 1) * size >= awards.length;
    }
  }

  // Blanks sort last in either direction; text compares case-insensitively.
  function sortAwards() {
    const key = sort.key === "organisation" ? (a => a.organisation || a.id) : (a => a[sort.key]);
    const blank = v => v == null || v === "";
    const sign = sort.dir === "asc" ? 1 : -1;
    awards.sort((a, b) => {
      const x = key(a), y = key(b);
      if (blank(x) || blank(y)) return blank(x) - blank(y);
      const c = typeof x === "number" ? x - y : String(x).localeCompare(String(y), undefined, {sensitivity: "base", numeric: true});
      return sign * c || (b.value || 0) - (a.value || 0);
    });
  }

  function markHeaders() {
    for (const th of headers) {
      th.querySelectorAll(".sort-arrow").forEach(x => x.remove());
      th.removeAttribute("aria-sort");
      if (th.dataset.sortKey !== sort.key) continue;
      th.insertAdjacentHTML("beforeend", `<span class="sort-arrow">${sort.dir === "asc" ? " ▲" : " ▼"}</span>`);
      th.setAttribute("aria-sort", sort.dir === "asc" ? "ascending" : "descending");
    }
  }

  for (const th of headers) {
    th.classList.add("sortable");
    th.addEventListener("click", () => {
      const key = th.dataset.sortKey;
      sort = key === sort.key ? {key, dir: sort.dir === "asc" ? "desc" : "asc"} : {key, dir: th.dataset.sortFirst || "desc"};
      markHeaders();
      run(() => { sortAwards(); page = 0; });
    });
  }
  markHeaders();
  previous.addEventListener("click", () => run(() => { page -= 1; }));
  next.addEventListener("click", () => run(() => { page += 1; }));
});
