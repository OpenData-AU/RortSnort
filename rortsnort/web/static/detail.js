// Client-side detail pages for the static build: /g/#GA123, /c/#CN123, /e/#ABN, /search/
(function () {
  const kind = window.RS_KIND;
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const money = v => v == null || v === "" ? "–" : fmtMoney(+v);
  const DIGITS = {g: 4, c: 3, e: 3};  // keep in sync with SHARD_DIGITS in static_site.py
  const shard = (k, id) => { const d = String(id).split("-")[0].replace(/\D/g, ""); return (d.slice(-DIGITS[k]) || "0").padStart(DIGITS[k], "0"); };
  const cache = {};
  async function load(k, id) {
    const key = `${k}/${shard(k, id)}`;
    if (!cache[key]) cache[key] = fetch(`/data/${key}.json`).then(r => r.ok ? r.json() : {});
    return (await cache[key])[id];
  }
  const pill = a => a ? `<span class="pill"><span class="sw ${esc(a)}"></span>${esc(a)}</span>` : '<span class="muted">–</span>';
  const kv = pairs => `<dl class="kv">${pairs.filter(p => p[1] !== undefined && p[1] !== null && p[1] !== "").map(([k, v]) => `<dt>${esc(k)}</dt><dd>${v}</dd>`).join("")}</dl>`;
  const table = (head, rows) => rows.length ? `<table><thead><tr>${head.map(h => `<th${h.startsWith("#") ? ' class="num"' : ""}>${esc(h.replace(/^#/, ""))}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.map((c, i) => `<td${head[i].startsWith("#") ? ' class="num"' : ""}>${c}</td>`).join("")}</tr>`).join("")}</tbody></table>` : "";
  const card = (title, body, sub) => body ? `<div class="card"><h2>${esc(title)}</h2>${sub ? `<p class="sub">${sub}</p>` : ""}${body}</div>` : "";
  const elecLink = e => e ? `<a href="/electorates/${e.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}/">${esc(e)}</a>` : "–";
  const srcUrl = id => (/^CN/i.test(id) ? "https://www.tenders.gov.au" : "https://www.grants.gov.au") + "/Search/KeywordSearch?keyword=" + encodeURIComponent(id);
  const ext = id => `<a class="ext" href="${srcUrl(id)}" target="_blank" rel="noopener" title="View on ${/^CN/i.test(id) ? "AusTender" : "GrantConnect"}">↗</a>`;
  const lobbyTags = roles => (roles || "").split(",").filter(Boolean).map(r => r === "lobbying_firm"
    ? '<span class="flag" title="On the Register of Lobbyists as a lobbying firm">Lobbying firm</span>'
    : '<span class="flag" title="Represented by a registered lobbyist (Register of Lobbyists)">Lobbyist client</span>').join(" ");
  const LOBBY_NOTE = 'From the <a href="https://lobbyists.ag.gov.au/register" target="_blank" rel="noopener">Australian Government Register of Lobbyists</a>. Engaging a registered lobbyist is legal and common. This shows who represents the organisation to government, not wrongdoing. "Former government representative" means a former minister, MP, ministerial or electorate staffer, or senior official.';
  const lobbyistTable = ps => table(["Lobbyist", "Position", "Former government role", "Listed"], ps.map(p => [esc(p[0]), `<span class="small">${esc(p[1])}</span>`,
    p[2] ? `<span class="small"><span class="flag">Former government representative</span><br>${esc(p[3])}${p[4] ? ` <span class="muted">(left ${esc(p[4])})</span>` : ""}</span>` : "",
    `<span class="small">${esc(p[5] || "?")} → ${esc(p[6] || "now")}</span>`]));
  function lobbyCard(lob) {
    if (!lob) return "";
    let h = "";
    if (lob.firm) {
      const [name, since, until, ps, cs] = lob.firm;
      h += `<p><span class="flag">Registered lobbying firm</span> ${esc(name)} · on the register ${esc(since || "?")} → ${esc(until || "now")}</p>
        <h3>Lobbyists (${ps.length})</h3>${lobbyistTable(ps)}<h3>Clients (${cs.length})</h3>` +
        table(["Client", "ABN", "Listed"], cs.map(c => [c[1] ? `<a href="/e/#${esc(c[1])}">${esc(c[0])}</a>` : esc(c[0]), `<span class="small">${esc(c[1] || "")}</span>`, `<span class="small">${esc(c[2] || "?")} → ${esc(c[3] || "now")}</span>`]));
    }
    for (const [firm, cname, how, since, until, ps] of lob.clients_of || [])
      h += `<h3><span class="flag">Lobbyist client</span> represented by ${esc(firm)}</h3><p class="small muted">Listed as "${esc(cname)}" ${esc(since || "?")} → ${esc(until || "now")} · matched on ${how === "abn" ? "ABN" : "exact name (check)"}</p>${lobbyistTable(ps)}`;
    return `<div class="card" style="border-left: 4px solid var(--p-other)"><h2>Register of Lobbyists</h2><p class="sub">${LOBBY_NOTE}</p>${h}</div>`;
  }
  const MATCH_NOTE = "Automated name matches with people in office at the time: leads to check, not findings.";

  function grant(id, g) {
    const alts = g.alternatives_json ? JSON.parse(g.alternatives_json).map(a => `${esc(a[0])} (${Math.round(a[1] * 100)}%)`).join(", ") : "";
    return `<p class="small"><a href="/grants/">← Grants</a></p>
      <h1>${esc(g.recipient_name || id)}</h1>${g.lobbying ? `<p>${lobbyTags(g.lobbying)}</p>` : ""}
      <p class="sub">${esc(id)} <a href="${srcUrl(id)}" target="_blank" rel="noopener">View on GrantConnect ↗</a> · ${money(g.total_value ?? g.value)}${g.variation_value ? ` <span class="small">(originally ${money(g.value)}, varied by ${money(g.variation_value)})</span>` : ""} · ${esc(g.agency)}</p>
      ${g.flags ? `<div class="card" style="border-left: 4px solid #fbb315"><h2>Why this grant is flagged</h2><p class="sub">Automated checks for unusual features: reasons to look closer, not evidence of wrongdoing. <a href="/unusual/">How flags work</a></p>${table(["Flag", "Detail"], g.flags.map(f => [`<span class="flag"${f[0] === "Marginal seat" ? ` title="${esc(f[1])}"` : ""}>${esc(f[0])}</span>`, `<span class="small">${esc(f[1] || "")}</span>`]))}</div>` : ""}
      <div class="grid2">
      ${card("Political context", kv([
        ["Date used", `${esc(g.basis_date || "–")} <span class="muted small">(${esc((g.basis_field || "").replace("_", " "))})</span>`],
        ["Parliament", esc(g.parliament || "–") + (g.period === "caretaker" ? " · <b>caretaker period</b>" : "")],
        ["Government", g.prime_minister ? `${esc(pmName(g.prime_minister))} <span class="muted">${esc(g.government_group === "COALITION" ? "Coalition" : g.government_group === "ALP" ? "Labor" : g.government_group || "")}</span>` : "–"],
        ["Electorate", g.electorate ? `${elecLink(g.electorate)} <span class="muted small">confidence ${Math.round((g.confidence || 0) * 100)}% · ${esc((g.method || "").replaceAll("_", " "))}</span>` : '<span class="muted">could not be placed</span>'],
        ["Also overlaps", alts],
        ["Local member", `${esc(g.member_name || "–")}${g.party_name ? " · " + esc(g.party_name) : ""}`],
        ["Member's side", pill(g.alignment)],
      ]))}
      ${card("Grant", kv([
        ["Program", esc(g.program || "–") + (g.sub_program ? " / " + esc(g.sub_program) : "")],
        ["Category", esc(g.category)], ["Selection process", esc(g.selection_process)], ["Purpose", esc(g.purpose)],
        ["Approved / published", `${esc(g.approval_date || "–")} / ${esc(g.publish_date || "–")}`],
        ["Term", `${esc(g.start_date || "?")} → ${esc(g.end_date || "?")}`],
        ["Recipient location", esc([g.recipient_suburb, g.recipient_state, g.recipient_postcode].filter(Boolean).join(", "))],
        ["Delivery location", esc(g.activity_location)],
        ["Opportunity", g.go_id ? `<a href="${srcUrl(g.go_id)}" target="_blank" rel="noopener">${esc(g.go_id)} ↗</a>${g.go_title ? ": " + esc(g.go_title) : ""}` : ""],
      ]) + (g.versions ? "<h3>Variations</h3>" + table(["ID", "Published", "#Change", "Reason"], g.versions.map(v => [`${esc(v[0])} ${ext(v[0])}`, esc(v[1] || ""), money(v[2]), `<span class="small">${esc(v[3] || "")}</span>`])) : ""))}
      </div>
      ${g.recipient_abn ? card("Recipient", `<p><a href="/e/#${esc(g.recipient_abn)}">ABN ${esc(g.recipient_abn)}: registration, all grants, contracts and donations →</a></p>`) : ""}
      ${card("Possible name matches", table(["Person", "Office at the time", "Match", "#Score", "Status"], (g.matches || []).map(m => [esc(m[0]), `<span class="small">${esc(m[1])}</span>`, esc(m[2]), m[3], esc(m[4])])), MATCH_NOTE)}`;
  }

  function contract(id, c) {
    return `<p class="small"><a href="/tenders/">← Contracts</a></p>
      <h1>${esc(id)} · ${money(c.value)}</h1><p class="sub"><a href="${srcUrl(id)}" target="_blank" rel="noopener">View on AusTender ↗</a> · ${esc(c.agency)} · ${esc(c.description || "")}</p>
      ${c.value_note ? `<div class="note"><b>${c.withdrawn ? "Withdrawn notice." : "Value corrected."}</b> ${esc(c.value_note)}</div>` : ""}
      <div class="grid2">
      ${card("Contract", kv([["Signed", esc(c.date_signed)], ["Published", esc(c.publish_date)], ["Term", `${esc(c.start_date || "?")} → ${esc(c.end_date || "?")}`],
        ["Procurement", esc(c.procurement_method)], ["UNSPSC", esc(c.unspsc)], ["Status", esc(c.status)]]))}
      ${card("Political context", kv([["Parliament", esc(c.parliament || "–") + (c.period === "caretaker" ? " · <b>caretaker period</b>" : "")],
        ["Prime Minister", esc(c.prime_minister)], ["Supplier electorate", c.electorate ? elecLink(c.electorate) : ""], ["Local member", esc(c.member_name)], ["Member's side", c.alignment ? pill(c.alignment) : ""]]))}
      </div>
      ${card("Suppliers", table(["Name", "ABN", "Address"], (c.suppliers || []).map(s => [esc(s[0]), s[1] ? `<a href="/e/#${esc(s[1])}">${esc(s[1])}</a>` : "", `<span class="small">${esc(s[2])}</span>`])))}`;
  }

  // officer: [name, role, body, appointed, former_mp, former_mp_detail, aec_donor, aec_donor_detail, source_url, notes,
  //           candidate, candidate_detail]
  const MP_FLAG = {yes: ["Former/current MP", ""], possible: ["Possible MP match", " weak"], name_match_only: ["Shares a name with an MP", " weak"]};
  const CANDIDATE_FLAG = {possible: ["Former candidate?", ""], possible_weak: ["Shares a candidate's name (common name)", " weak"], namesake: ["Shares a candidate's name", " weak"]};
  const DONOR_FLAG = {possible: ["Possible donor", ""], possible_weak: ["Possible donor (common name)", " weak"], name_match_only: ["Donor shares name", " weak"]};
  function officerRow(o) {
    const [name, role, body, appointed, mp, mpd, donor, donord, src, notes, cand, candd] = o;
    const f = (m, d) => m ? `<span class="flag${m[1]}" title="${esc(d)}">${esc(m[0])}</span>` : "";
    const why = mpd || donord || candd ? `<details><summary>Why flagged</summary>${mpd ? `<div class="flagdetail"><b>MP:</b> ${esc(mpd)}</div>` : ""}${donord ? `<div class="flagdetail"><b>AEC:</b> ${esc(donord)}</div>` : ""}${candd ? `<div class="flagdetail"><b>Candidate:</b> ${esc(candd)}</div>` : ""}</details>` : "";
    return [esc(name) + (notes ? `<div class="muted small">${esc(notes)}</div>` : ""), `<span class="small">${esc(role)}</span>`, `<span class="small">${esc(body)}</span>`,
            `<span class="small">${esc(appointed)}</span>`, f(MP_FLAG[mp], mpd) + f(CANDIDATE_FLAG[cand], candd) + f(DONOR_FLAG[donor], donord) + why,
            src ? `<a class="ext" href="${esc(src)}" target="_blank" rel="noopener">source ↗</a>` : ""];
  }

  function entity(abn, e) {
    const abr = e.abr || {}, asic = e.asic || {}, [ng, gv, nc, cv] = e.totals || [0, 0, 0, 0];
    const display = abr.name || (e.names || [])[0] || abn;
    const prev = asic.previous_names ? JSON.parse(asic.previous_names).map(p => esc(p.name)).join("; ") : "";
    const donated = (e.donations || []).filter(d => /^Donation/.test(d[3] || "")).reduce((s, d) => s + (+d[4] || 0), 0);
    const roles = [e.lobbying && e.lobbying.firm ? "lobbying_firm" : "", e.lobbying && e.lobbying.clients_of ? "client" : ""].filter(Boolean).join(",");
    return `<h1>${esc(display)}</h1>${roles ? `<p>${lobbyTags(roles)}</p>` : ""}
      <p class="sub">ABN ${esc(abn)} · ${ng} grants (${money(gv)}) · ${nc} contracts (${money(cv)})${donated ? ` · <b>${money(donated)} disclosed political donations</b> under matching names` : ""}</p>
      <div id="entity-money"></div>
      ${card("Registration", kv([
        ["ABN", `${esc(abn)} ${abr.status ? `(${esc(abr.status)}${abr.status_from ? " since " + esc(abr.status_from) : ""})` : ""} · <a href="https://abr.business.gov.au/ABN/View?abn=${esc(abn)}" rel="noopener">ABN Lookup</a>`],
        ["Entity type", esc(abr.entity_type)], ["Legal name", esc(abr.name)],
        ["Names used", esc((e.names || []).join("; "))],
        ["Other names", esc((e.other_names || []).map(n => n[1]).join("; "))],
        ["Location", esc([abr.state, abr.postcode].filter(Boolean).join(" "))], ["ACN", esc(abr.acn || asic.acn)],
        ["ASIC", asic.name ? `${esc(asic.name)} · ${esc(asic.company_type || "")}/${esc(asic.company_class || "")} · ${esc(asic.status || "")}${asic.registered ? " · registered " + esc(asic.registered) : ""}` : ""],
        ["Previous names", prev], ["GST", abr.gst_from ? "from " + esc(abr.gst_from) : ""], ["DGR", abr.dgr_from ? "from " + esc(abr.dgr_from) : ""],
      ]))}
      ${lobbyCard(e.lobbying)}
      ${card("Directors and officers", table(["Name", "Role", "Body", "Appointed", "Flags", "Source"], (e.officers || []).map(officerRow)),
        "Compiled from the sources linked below. Flags are name matches to check, not findings. <a href=\"/people/\">All organisations</a>")}
      ${card("Possible name matches", table(["Award", "Person", "Office at the time", "Match", "#Score", "Status"], (e.name_matches || []).map(m => [`<a href="/${m[1] === "grant" ? "g" : "c"}/#${esc(m[0])}">${esc(m[0])}</a>`, esc(m[2]), `<span class="small">${esc(m[3])}</span>`, esc(m[4]), m[5], esc(m[6])])), MATCH_NOTE)}
      ${card("Political donations disclosed under a matching name", (e.donor_matches ? table(["Name in AEC returns", "Tier", "Matched on", "Status"], e.donor_matches.map(m => [esc(m[0]), esc(m[1]), esc(m[2]), esc(m[3])])) : "") +
        (e.donations ? "<h3>Disclosed receipts</h3>" + table(["FY", "To", "Party group", "Type", "#Value"], e.donations.map(d => [esc(d[0]), `<span class="small">${esc(d[1])}</span>`, esc(d[2] || "–"), `<span class="small">${esc(d[3])}</span>`, money(d[4])])) : ""),
        "From AEC annual returns, matched by name: \"high\" means an exact name or the same trust.")}
      ${card("State and territory political donations under a matching name", (e.state_donor_matches ? table(["Name in state disclosures", "Tier", "Matched on", "Status"], e.state_donor_matches.map(m => [esc(m[0]), esc(m[1]), esc(m[2]).replace(/_/g, " "), esc(m[3])])) : "") +
        (e.state_donations ? "<h3>Disclosed donations</h3>" + table(["Jurisdiction", "Date", "From", "To", "Party group", "Type", "#Amount"], e.state_donations.map(d => [
          esc(d[0]) + (d[1] === "local" ? ' <span class="muted small">local</span>' : ""), esc(d[3] || d[4] || ""), `<span class="small">${esc(d[5])}</span>`,
          `<span class="small">${d[10] ? `<a href="${esc(d[10])}" target="_blank" rel="noopener">${esc(d[6])}</a>` : esc(d[6])}${d[2] === "made" ? ' <span class="muted">(donor\'s return)</span>' : ""}</span>`,
          esc(d[7] || "–"), `<span class="small">${esc(d[8] || "")}</span>`, money(d[9])])) : ""),
        "From state and territory electoral commissions (QLD, NSW, VIC, WA, TAS, NT), matched by name or published ABN. Thresholds and definitions differ between jurisdictions.")}
      ${card(`Grants (${ng})`, table(["Grant", "#Value", "Date", "Government", "Agency", "Electorate", "Side"], (e.grants || []).sort((a, b) => (b[2] || "").localeCompare(a[2] || "")).map(g => [`<a href="/g/#${esc(g[0])}">${esc(g[0])}</a> ${ext(g[0])}`, money(g[1]), esc(g[2] || ""), (() => { const gv = g[2] ? govAt(g[2]) : null; return gv ? `<span class="small">${esc(gv.name)}<br><span class="muted">${esc(gv.government_group === "COALITION" ? "Coalition" : govParty(gv))}</span></span>` : "–"; })(), `<span class="small">${esc(g[3])}</span>`, g[4] ? elecLink(g[4]) : "", pill(g[5])])))}
      ${card(`Contracts (${nc})`, table(["CN", "#Value", "Signed", "Agency"], (e.contracts || []).sort((a, b) => (b[2] || "").localeCompare(a[2] || "")).map(c => [`<a href="/c/#${esc(c[0])}">${esc(c[0])}</a> ${ext(c[0])}`, money(c[1]), esc(c[2] || ""), `<span class="small">${esc(c[3])}</span>`])))}`;
  }

  async function showDetail() {
    const el = document.getElementById("detail");
    const id = decodeURIComponent(location.hash.slice(1)).trim();
    if (!id) { el.innerHTML = '<p class="muted">No ID given. Try <a href="/search/">search</a>.</p>'; return; }
    const k = {g: "g", c: "c", e: "e"}[kind];
    const rec = await load(k, k === "e" ? id.replace(/\D/g, "") : id.toUpperCase());
    if (!rec) { el.innerHTML = `<h1>${esc(id)}</h1><p class="muted">Not found in this build. <a href="/search/">Search</a></p>`; return; }
    document.title = `${id} · RortSnort`;
    el.innerHTML = (kind === "g" ? grant : kind === "c" ? contract : entity)(id, rec);
    if (kind === "e" && window.renderEntityMoney) {
      // only donations reached through high/medium matches count toward totals
      const ok = new Set((rec.donor_matches || []).filter(m => m[1] !== "low" && m[3] !== "false_positive").map(m => m[0]));
      window.RS_REDRAW = [];
      // state_donations rows: [jurisdiction, level, direction, date, period, donor, recipient, party group, type, amount, url];
      // a gift can be in both the donor's and the recipient's return, so count it once.
      const okState = new Set((rec.state_donor_matches || []).filter(m => m[1] !== "low" && m[3] !== "false_positive").map(m => m[0]));
      const seen = new Set();
      const state = (rec.state_donations || []).filter(d => okState.has(d[5]))
        .sort((a, b) => (a[2] === "made") - (b[2] === "made"))
        .filter(d => { const k = [d[3], (d[6] || "").toLowerCase(), d[9]].join("|"); return !seen.has(k) && seen.add(k); })
        .map(d => [d[3], d[6], d[7], d[9], d[0]]);
      renderEntityMoney(document.getElementById("entity-money"), {grants: rec.grants, contracts: rec.contracts,
        donations: ok.size ? rec.donations : [], state_donations: state});
    }
  }

  async function search() {
    const q = document.getElementById("q"), out = document.getElementById("results");
    const idx = await fetch("/data/search.json").then(r => r.json());
    const lower = idx.map(r => r[0].toLowerCase());
    const render = () => {
      const s = q.value.trim().toLowerCase();
      const digits = s.replace(/\D/g, "");
      let hits = [];
      if (s.length >= 2) {
        for (let i = 0; i < idx.length && hits.length < 200; i++)
          if (lower[i].includes(s) || (digits.length >= 6 && idx[i][1].includes(digits))) hits.push(idx[i]);
      } else hits = idx.slice(0, 50);
      out.innerHTML = hits.map(r => `<tr><td><a href="/e/#${r[1]}">${esc(r[0])}</a></td><td>${r[1]}</td><td class="num">${money(r[2])}</td><td class="num">${money(r[3])}</td><td>${r[4] ? "yes" : ""}</td></tr>`).join("")
        || '<tr><td colspan="5" class="muted">No matches.</td></tr>';
    };
    q.addEventListener("input", render);
    q.value = new URLSearchParams(location.search).get("q") || "";
    render();
  }

  if (kind === "search") search();
  else { showDetail(); addEventListener("hashchange", showDetail); }
})();
