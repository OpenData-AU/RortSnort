// Static build + API: pages are pre-rendered with default filters. When the URL carries filters, sorting or
// paging (?agency=…&page=2), fetch that view from the API (window.RS_API + /api/<page>) and re-render it here.
// Filter forms submit with GET to the same static page, so URLs stay shareable.
(function () {
  const API = (window.RS_API || "").replace(/\/$/, "");
  const main = document.querySelector("main[data-api]");
  if (!API || !main) return;
  const page = main.dataset.api;
  const params = new URLSearchParams(location.search);

  // CSV links point at the API, carrying the current filters.
  document.querySelectorAll("a[data-api-csv]").forEach(a => { a.href = API + a.dataset.apiCsv + location.search; });
  // Show the submitted values in the (pre-rendered, default) filter form.
  document.querySelectorAll("form.filters").forEach(form => {
    for (const el of form.elements) {
      // Checkboxes may share a name (flag=a&flag=b): each is checked when its own value was submitted.
      if (el.type === "checkbox") { if ([...params.keys()].length) el.checked = params.getAll(el.name).includes(el.value); continue; }
      if (!el.name || !params.has(el.name)) continue;
      else el.value = params.get(el.name);
    }
  });
  if (![...params.keys()].length) return;  // the pre-rendered page is already this view

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const money = v => v == null || v === "" ? "–" : fmtMoney(+v);
  const int = v => (+v || 0).toLocaleString("en-AU");
  const pill = a => a ? `<span class="pill"><span class="sw ${esc(a)}"></span>${esc(a)}</span>` : '<span class="muted">–</span>';
  const slug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const elec = e => e ? `<a href="/electorates/${slug(e)}/">${esc(e)}</a>` : "";
  const srcUrl = id => (/^CN/i.test(id) ? "https://www.tenders.gov.au" : "https://www.grants.gov.au") + "/Search/KeywordSearch?keyword=" + encodeURIComponent(id);
  const ext = id => `<a class="ext" href="${srcUrl(id)}" target="_blank" rel="noopener">↗</a>`;
  const ent = (abn, name) => abn ? `<a href="/e/#${esc(abn)}">${esc(name || abn)}</a>` : esc(name);
  const gov = g => ({ALP: "Labor", COALITION: "Coalition"})[g] || g || "";
  const flagLabel = c => ((window.RS_FLAGS || {})[c] || [c])[0];
  const lobbyTags = roles => (roles || "").split(",").filter(Boolean).map(r => `<span class="flag">${r === "lobbying_firm" ? "Lobbying firm" : "Lobbyist client"}</span>`).join(" ");
  const $ = id => document.getElementById(id);
  const set = (id, html) => { const el = $(id); if (el) el.innerHTML = html; };
  const empty = (cols, msg) => `<tr><td colspan="${cols}" class="muted">${msg}</td></tr>`;

  // Same flags as the donor_tags macro: officer names and evidence go in the tooltip.
  const donorTags = (entity, officers) => {
    const tags = entity ? [`<span class="flag" title="Political donations disclosed under a name matched to this supplier (${esc(entity)})">Company donor</span>`] : [];
    for (const board of [true, false]) {
      const people = (officers || []).filter(o => (o.body === "board") === board);
      if (!people.length) continue;
      const weak = people.every(o => o.flag !== "possible");
      tags.push(`<span class="flag${weak ? " weak" : ""}" title="${esc(people.map(o => `${o.name} (${o.role}): ${o.detail}`).join("\n"))}">${board ? "Board" : "Executive"} donor</span>`);
    }
    return tags.join(" ");
  };

  // Sortable headers (rendered by sort_th): point each at this view with that sort, and mark the active one.
  function syncSort(d) {
    if (!d || !d.sort) return;
    main.querySelectorAll("th[data-sort-key]").forEach(th => {
      const key = th.dataset.sortKey, a = th.querySelector("a.sort"), active = key === d.sort;
      if (!a) return;
      const q = new URLSearchParams(params);
      q.delete("page");
      q.set("sort", key);
      q.set("dir", active ? (d.dir === "asc" ? "desc" : "asc") : th.dataset.sortFirst);
      a.href = "?" + q;
      a.querySelectorAll(".sort-arrow").forEach(x => x.remove());
      if (active) a.insertAdjacentHTML("beforeend", `<span class="sort-arrow">${d.dir === "asc" ? " ▲" : " ▼"}</span>`);
      if (active) th.setAttribute("aria-sort", d.dir === "asc" ? "ascending" : "descending"); else th.removeAttribute("aria-sort");
    });
  }

  function pager(more) {
    const n = +(params.get("page") || 1), link = p => { const q = new URLSearchParams(params); q.set("page", p); return "?" + q; };
    set("list-pager", (n > 1 ? `<a href="${link(n - 1)}">← Previous</a>` : "") + (more ? `<a href="${link(n + 1)}">Next →</a>` : ""));
  }

  const RENDER = {
    overview(d) {
      const t = d.totals, n = t.n || 0, loc = t.located || 0;
      set("t-n", int(n)); set("t-v", money(t.v)); set("t-loc", (n ? (100 * loc / n).toFixed(1) : 0) + "%");
      set("loc-note", n && loc < n ? `<div class="note">${int(n - loc)} grants (${(100 * (n - loc) / n).toFixed(1)}%) have no usable recipient location and are shown as "unknown". ${d.conf && d.conf.low ? `${int(d.conf.low)} more are placed with low confidence (the postcode spans several electorates).` : ""} Read percentages with that in mind.</div>` : "");
      set("t-agencies", d.agencies.map(a => `<tr><td><a href="/grants/?agency=${encodeURIComponent(a.agency || "")}">${esc(a.agency)}</a></td><td class="num">${int(a.n)}</td><td class="num">${money(a.v)}</td></tr>`).join(""));
      window.drawOverview(d);
    },
    grants(d) {
      set("list-sub", `${int(d.total.n)} grants · ${money(d.total.v)}`);
      set("list-rows", d.items.map(g => `<tr class="${g.flags ? "flagged" : ""}">
        <td><a href="/g/#${esc(g.ga_id)}">${esc(g.ga_id)}</a> ${ext(g.ga_id)}${g.flags ? "<br>" + g.flags.split(",").map(f => `<span class="flag" title="${esc(f === "marginal_seat" && g.marginal_detail ? g.marginal_detail : flagLabel(f))}">${esc(flagLabel(f))}</span>`).join("") : ""}</td>
        <td>${ent(g.recipient_abn, g.recipient_name)}${g.lobbying ? "<br>" + lobbyTags(g.lobbying) : ""}</td>
        <td class="small">${esc(g.agency)}<br><span class="muted">${esc(g.program)}</span></td>
        <td class="num">${money(g.total_value)}</td>
        <td class="small">${esc(g.basis_date)}${g.period === "caretaker" ? "<br><b>caretaker</b>" : ""}</td>
        <td class="small">${g.prime_minister ? `${esc(pmName(g.prime_minister))}<br><span class="muted">${esc(gov(g.government_group))}</span>` : '<span class="muted">–</span>'}</td>
        <td>${elec(g.electorate)}${g.confidence != null && g.confidence < 0.6 ? ' <span class="muted small">(low conf.)</span>' : ""}</td>
        <td class="small">${esc(g.member_name)}<br><span class="muted">${esc(g.party_name)}</span></td>
        <td>${pill(g.alignment)}</td></tr>`).join("") || empty(9, "No grants match."));
      pager(d.more);
    },
    tenders(d) {
      set("list-sub", `${int(d.total.n)} contract notices · ${money(d.total.v)}`);
      set("list-rows", d.items.map(c => `<tr><td><a href="/c/#${esc(c.cn_id)}">${esc(c.cn_id)}</a> ${ext(c.cn_id)}</td>
        <td class="small">${ent(c.abn, c.suppliers)}${c.lobbying || c.donor_entity || (c.donor_officers || []).length ? "<br>" + lobbyTags(c.lobbying) + " " + donorTags(c.donor_entity, c.donor_officers) : ""}</td><td class="small">${esc(c.agency)}</td><td class="small">${esc(c.description)}</td>
        <td class="num">${money(c.value)}</td><td class="small">${esc(c.date_signed)}${c.period === "caretaker" ? "<br><b>caretaker</b>" : ""}</td>
        <td class="small">${c.prime_minister ? `${esc(pmName(c.prime_minister))}<br><span class="muted">${esc(gov(c.government_group))}</span>` : '<span class="muted">–</span>'}</td>
        <td class="small">${esc(c.parliament)}</td><td class="small">${esc(c.electorate)} ${c.electorate ? pill(c.alignment) : ""}</td></tr>`).join("")
        || empty(9, "No contracts match."));
      pager(d.more);
    },
    donors(d) {
      const years = r => esc(r.first_fy) + (r.last_fy !== r.first_fy ? "–" + esc(r.last_fy) : "");
      set("list-rows", d.items.map(r => `<tr><td>${ent(r.abn, r.name)}<br><span class="muted small">ABN ${esc(r.abn)}${r.state ? " · " + esc(r.state) : ""}</span></td>
        <td class="small">${r.aec_list.slice(0, 3).map(esc).join("; ")}${r.aec_list.length > 3 ? `<details><summary>+${r.aec_list.length - 3} more</summary>${r.aec_list.slice(3).map(esc).join("; ")}</details>` : ""}</td>
        <td>${esc(r.best_tier)}<br><span class="muted small">${esc(r.how.join(", ").replace(/_/g, " "))}</span></td>
        <td class="num">${money(r.donated)}</td><td class="num">${money(r.received_total)}</td>
        <td class="small">${esc((r.groups || "").replace(/,/g, ", "))}</td><td class="small">${years(r)}</td>
        <td class="num">${r.grants || 0} · ${money(r.grant_value)}</td><td class="num">${r.contracts || 0} · ${money(r.contract_value)}</td>
        <td class="small">${esc(r.review_status)}</td></tr>`).join("") || empty(10, "No matches with these filters."));
      set("list-sub", `${d.items.length} entities${d.items.length === 500 ? " (first 500 in this order)" : ""}.`);
    },
    matches(d) {
      set("list-rows", d.items.map(m => `<tr><td><a href="/${m.kind === "grant" ? "g" : "c"}/#${esc(m.award_id)}">${esc(m.award_id)}</a> ${ext(m.award_id)}</td>
        <td class="small">${ent(m.abn, m.entity_name)} <span class="muted">(${esc(m.matched_on)})</span></td>
        <td>${esc(m.person_name)}</td><td class="small">${esc(m.person_role)}</td><td class="small">${esc(m.match_type)}</td>
        <td class="num">${esc(m.score)}</td><td class="num">${money(m.value)}</td><td class="small">${esc(m.review_status)}</td></tr>`).join("")
        || empty(8, "No matches with these filters."));
    },
    roi(d) {
      const tiles = [["Donor entities that received money", int(d.items.length)], ["They donated", money(d.tot_d)], ["They received", money(d.tot_r)],
        ["Overall $ received per $1 donated", d.tot_d ? int(Math.round(d.tot_r / d.tot_d)) : "–"], ["Median per entity", d.median ? int(Math.round(d.median)) : "–"]];
      set("roi-tiles", tiles.map(([k, v]) => `<div class="tile"><div class="k">${k}</div><div class="v">${v}</div></div>`).join(""));
      set("list-rows", d.items.slice(0, 500).map((r, i) => `<tr><td class="muted">${i + 1}</td>
        <td>${ent(r.abn, r.name)}<br><span class="muted small">${esc((r.aec_names || "").slice(0, 120))}</span></td>
        <td class="num">${money(r.donated)}<br><span class="muted small">${r.n_donations} receipts</span></td>
        <td class="small">${r.to_coalition ? `Coalition ${money(r.to_coalition)}<br>` : ""}${r.to_alp ? `ALP ${money(r.to_alp)}<br>` : ""}${r.to_other ? `other ${money(r.to_other)}` : ""}</td>
        <td class="small">${esc(r.first_fy)}${r.last_fy !== r.first_fy ? "–" + esc(r.last_fy) : ""}</td>
        <td class="num">${money(r.grant_value)}<br><span class="muted small">${r.n_grants}</span></td>
        <td class="num">${money(r.contract_value)}<br><span class="muted small">${r.n_contracts}</span></td>
        <td class="num">${money(r.received)}</td><td class="num"><b>${int(Math.round(r.roi))}</b></td></tr>`).join("")
        || empty(9, "No donor entities with grants or contracts under these filters."));
      set("list-sub", d.items.length > 500 ? `Showing 500 of ${d.items.length}. Download the CSV for all.` : "");
      window.drawRoi(d.items);
    },
  };

  if (!RENDER[page]) return;
  main.classList.add("loading");
  fetch(`${API}/api/${page}?${params}`)
    .then(r => r.ok ? r.json() : r.json().catch(() => ({})).then(j => Promise.reject(new Error(j.detail || `HTTP ${r.status}`))))
    .then(d => { RENDER[page](d); syncSort(d); })
    .catch(e => {
      const note = document.createElement("div");
      note.className = "note";
      note.textContent = `Couldn't load this filtered view (${e.message}). Showing the default view instead.`;
      main.insertBefore(note, main.firstChild.nextSibling);
    })
    .finally(() => main.classList.remove("loading"));
})();
