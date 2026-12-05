// Entity money summary: tiles, a timeline of awards against political money, and by-financial-year charts.
// Shared by the live server (data embedded in the page) and the static site (data from JSON shards).
//   renderEntityMoney(el, {grants: [[id, value, date, …]], contracts: [[id, value, date, …]],
//                          donations: [[fy, recipient, party_group, receipt_type, value]],   (every AEC receipt, any type)
//                          state_donations: [[date, recipient, party_group, amount, jurisdiction]]})
// Every value axis is logarithmic: one entity's amounts run from hundreds of dollars to billions. Log bars can't be
// stacked (a stacked segment's length no longer shows its value), so series sit side by side within each year.
(function () {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const fyOf = d => { if (!d) return null; const y = +d.slice(0, 4), m = +d.slice(5, 7); const s = m >= 7 ? y : y - 1; return `${s}-${String(s + 1).slice(2)}`; };
  const fyNorm = f => { const y = parseInt(String(f).slice(0, 4), 10); return isNaN(y) ? String(f) : `${y}-${String(y + 1).slice(2)}`; };
  const GROUP = {ALP: "ALP", COALITION: "COALITION", GRN: "GRN", IND: "IND", ON: "ON", KAP: "KAP"};
  const OTHER_RECEIPT = "RECEIPT";  // series key for AEC receipts that aren't donations (fees, sponsorship, payments)
  // Chart series for political money: the major parties keep their colours; minor parties and non-party recipients share
  // one grey series (two greys can't be told apart); other receipts are outlined, never filled.
  const MINOR = "OTHER";
  const chartSeries = party => GROUP[party] || MINOR;
  const DON_LABEL = p => p === MINOR ? "Minor party or non-party" : p === OTHER_RECEIPT ? "Other receipt (not a donation)" : (PARTY_LABEL[p] || p);
  const donColor = p => p === OTHER_RECEIPT ? css("--text-secondary") : css(`--p-${p.toLowerCase()}`);
  const swatch = p => p === OTHER_RECEIPT ? ' style="background:transparent;border:1.5px solid var(--text-secondary)"' : "";
  const MIN_LOG = 1;  // amounts under $1 (placeholder or rounding values) are left off the log charts
  const plural = (n, w) => `${n.toLocaleString()} ${w}${n === 1 ? "" : "s"}`;

  window.renderEntityMoney = function (el, data) {
    const grants = (data.grants || []).map(g => ({fy: fyOf(g[2]), v: +g[1] || 0, kind: "Grants"}));
    const contracts = (data.contracts || []).map(c => ({fy: fyOf(c[2]), v: +c[1] || 0, kind: "Contracts"}));
    const receipts = (data.donations || []).map(d => ({fy: fyNorm(d[0]), to: d[1], party: d[2] ? (GROUP[d[2]] || "OTHER") : "NONPARTY",
      type: d[3] || "", v: +d[4] || 0, donation: /^Donation/i.test(d[3] || "")}));
    const dons = receipts.filter(d => d.donation);
    const otherReceipts = receipts.filter(d => !d.donation);
    const nonParty = d3.sum(dons.filter(d => d.party === "NONPARTY"), d => d.v);
    const partyDons = dons.filter(d => d.party !== "NONPARTY");
    const gTot = d3.sum(grants, d => d.v), cTot = d3.sum(contracts, d => d.v), received = gTot + cTot, donated = d3.sum(partyDons, d => d.v);
    const otherTot = d3.sum(otherReceipts, d => d.v);
    const byParty = d3.rollups(partyDons, v => d3.sum(v, d => d.v), d => d.party).sort((a, b) => b[1] - a[1]);
    const roi = donated > 0 ? received / donated : null;

    const tiles = [
      ["Total received", fmtMoney(received), `${(grants.length + contracts.length).toLocaleString()} awards`],
      ["Grants", fmtMoney(gTot), plural(grants.length, "grant")],
      ["Contracts (tenders)", fmtMoney(cTot), plural(contracts.length, "contract")],
    ];
    if (donated > 0) {
      tiles.push(["Donations to parties", fmtMoney(donated), byParty.map(([p, v]) => `${PARTY_LABEL[p] || p} ${fmtMoney(v)}`).join(" · ") +
        (nonParty ? ` (plus ${fmtMoney(nonParty)} to non-party groups)` : "")]);
      tiles.push(["$ received per $1 donated", roi >= 1 ? Math.round(roi).toLocaleString() : roi.toFixed(2), "grants + contracts ÷ donations, all years"]);
    }
    if (otherTot > 0) tiles.push(["Other receipts disclosed", fmtMoney(otherTot),
      `${plural(otherReceipts.length, "AEC receipt")} that aren't donations: fees, sponsorship, payments`]);

    // By financial year: awards per kind, and political money per party (donations) or as other receipts.
    const recvRows = d3.rollups([...grants, ...contracts].filter(d => d.fy && d.v >= MIN_LOG), v => ({v: d3.sum(v, d => d.v), n: v.length}), d => d.fy, d => d.kind)
      .flatMap(([fy, ks]) => ks.map(([key, s]) => ({fy, key, ...s})));
    const politicalKey = d => d.donation ? chartSeries(d.party) : OTHER_RECEIPT;
    const donRows = d3.rollups(receipts.filter(d => d.fy && d.v >= MIN_LOG), v => ({v: d3.sum(v, d => d.v), n: v.length, to: [...new Set(v.map(d => d.to))]}),
      d => d.fy, politicalKey).flatMap(([fy, ks]) => ks.map(([key, s]) => ({fy, key, ...s})));
    const order = [...PARTIES, OTHER_RECEIPT];
    const donSeries = [...new Set(donRows.map(d => d.key))].sort((a, b) => order.indexOf(a) - order.indexOf(b));

    const tl = timelineData(data, receipts);
    const tlHas = {awards: tl.awards.length > 0, money: tl.fyDons.length + tl.dated.length > 0};
    const timelineCard = tlHas.awards || tlHas.money ? `<div class="card"><h2>${tlHas.awards && tlHas.money ? "Political money and awards over time" : tlHas.money ? "Political money over time" : "Awards over time"}</h2>
      <p class="sub">${tlHas.awards ? "Each grant and contract at the date it was approved or signed" : ""}${tlHas.awards && tlHas.money ? ", above " : ""}${tlHas.money ? "every AEC and state or territory disclosure under a name matched to this entity" : ""}${tlHas.awards && tlHas.money ? ", on the same timeline" : ""}.
        Amounts use a log scale because they range from hundreds of dollars to billions: each step up the axis is a multiple, not a fixed amount.
        Hover a mark for details${tl.dropped ? `. ${plural(tl.dropped, "record")} with no date or an amount under $1 are left out` : ""}.</p>
      ${tlHas.awards ? `<div class="legend"><span class="pill"><span class="sw s-grants" style="border-radius:50%"></span>Grant</span><span class="pill"><span class="sw s-contracts"></span>Contract</span><span class="muted">· Background:</span>${GOV_LEGEND}</div>
      <div class="chart" id="em-tl-awards"></div>` : ""}
      ${tlHas.money ? `<div class="legend">${tl.series.map(p => `<span class="pill"><span class="sw p-${p}"${swatch(p)}></span>${esc(DON_LABEL(p))}</span>`).join("")}
        ${tl.fyDons.length ? '<span class="muted">· a bar spans the financial year of an AEC disclosure (AEC returns give no date); a dot is a dated state or territory gift</span>' : ""}
        ${tlHas.awards ? "" : `<span class="muted">· Background:</span>${GOV_LEGEND}`}</div>
      <div class="chart" id="em-tl-dons"></div>` : ""}</div>` : "";

    const fyCard = (title, id, legend, rows) => rows.length ? `<h3>${title}</h3><div class="legend">${legend}</div><div class="chart" id="${id}"></div>` : "";
    const fyKeys = [...new Set([...recvRows, ...donRows].map(d => d.fy))].sort();
    const cell = (fy, key, src) => { const r = src.find(x => x.fy === fy && x.key === key); return r ? fmtMoney(r.v) : "–"; };
    const byFyCard = recvRows.length || donRows.length ? `<div class="card"><h2>By financial year</h2>
      <p class="sub">Totals for each financial year (July to June), on a log scale. Bars sit side by side rather than stacked, because stacked
        lengths can't be added on a log scale; each bar starts at the bottom of the chart.</p>
      ${fyCard("Money received", "em-recv", `<span class="pill"><span class="sw s-grants"></span>Grants</span><span class="pill"><span class="sw s-contracts"></span>Contracts</span><span class="muted">· Background:</span>${GOV_LEGEND}`, recvRows)}
      ${fyCard(donSeries.includes(OTHER_RECEIPT) && donSeries.length === 1 ? "Other receipts disclosed to the AEC (not donations)" : "Political donations and other AEC receipts", "em-don",
        donSeries.map(p => `<span class="pill"><span class="sw p-${p}"${swatch(p)}></span>${esc(DON_LABEL(p))}</span>`).join(""), donRows)}
      <details><summary>Table view</summary><table><thead><tr><th>Financial year</th><th class="num">Grants</th><th class="num">Contracts</th>${donSeries.map(p => `<th class="num">${esc(DON_LABEL(p))}</th>`).join("")}</tr></thead><tbody>
      ${fyKeys.map(fy => `<tr><td>${fy}</td><td class="num">${cell(fy, "Grants", recvRows)}</td><td class="num">${cell(fy, "Contracts", recvRows)}</td>${donSeries.map(p => `<td class="num">${cell(fy, p, donRows)}</td>`).join("")}</tr>`).join("")}
      </tbody></table></details></div>` : "";

    el.innerHTML = `
      <div class="tiles">${tiles.map(([k, v, s]) => `<div class="tile"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div><div class="k2">${esc(s)}</div></div>`).join("")}</div>
      ${donated > 0 ? `<div class="note">Donations are AEC disclosures under names matched to this entity, including donations via a party's associated entities (e.g. Labor Holdings, Cormack Foundation). The ratio shows coincidence, not cause: it is not evidence the donations bought the awards.</div>` : ""}
      ${otherTot > 0 ? `<div class="note">"Other receipts" are amounts a party or political group disclosed receiving from a name matched to this entity that were not reported as donations, such as event tickets, sponsorship or payments for services. They are not counted as donations above.</div>` : ""}
      ${timelineCard}
      ${byFyCard}`;

    const fys = fySpan(fyKeys);
    if (recvRows.length) fyLogBars("em-recv", recvRows, fys, ["Grants", "Contracts"], k => css(k === "Grants" ? "--s-grants" : "--s-contracts"),
      "received ($, log)", d => `${d.key}, ${d.fy}\n${fmtMoney(d.v)} (${plural(d.n, "award")})`);
    if (donRows.length) fyLogBars("em-don", donRows, fys, donSeries, donColor, "amount ($, log)",
      d => `${DON_LABEL(d.key)}, ${d.fy}\n${fmtMoney(d.v)} over ${plural(d.n, "receipt")} to ${d.to.slice(0, 3).join("; ")}${d.to.length > 3 ? "…" : ""}`,
      d => d.key === OTHER_RECEIPT);
    if (timelineCard) drawTimeline(tl);
  };

  // Log ticks: powers of ten ($1k, $10k, $100k …) across wide ranges; add the 2× and 5× steps when the range spans
  // too few decades to show at least three gridlines.
  const logTicks = (lo, hi) => {
    const out = [];
    for (const steps of [[1], [1, 2, 5], [1, 2, 3, 5]]) {
      out.length = 0;
      for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++)
        for (const m of steps) { const t = m * 10 ** e; if (t >= lo && t <= hi) out.push(t); }
      if (out.length >= 3) break;
    }
    return out;
  };
  const logY = (vals, label) => {
    const lo = d3.min(vals) / 1.6, hi = d3.max(vals) * 1.6;
    return {type: "log", domain: [lo, hi], ticks: logTicks(lo, hi), tickFormat: fmtMoney, grid: true, label};
  };

  // One facet per financial year, series side by side inside it, government of the day shaded behind.
  // outlined(d): draw that bar as an outline (other receipts), so it never reads as a donation by colour alone.
  function fyLogBars(id, rows, fys, series, color, label, title, outlined = () => false) {
    const present = series.filter(s => rows.some(r => r.key === s));
    const y = logY(rows.map(r => r.v), label);
    const govRows = fys.map(fy => { const sp = govsIn(...fyRange(fy)); return {fy, g: sp[0] ? sp[0].g : null, spans: sp}; }).filter(r => r.g);
    const many = fys.length > 14;
    const fill = d => outlined(d) ? "none" : color(d.key);
    mount(id, w => Plot.plot({
      width: w, height: many ? 260 : 230, marginLeft: 64, marginBottom: many ? 52 : 30, style: plotStyle(),
      fx: {domain: fys, label: null, padding: 0.12, tickRotate: many ? -45 : 0, tickFormat: fy => fys.length > 20 && parseInt(fy, 10) % 2 ? "" : fy},
      x: {domain: present, axis: null, paddingInner: 0.15, paddingOuter: 0.1},
      y,
      marks: [
        Plot.rectY(govRows, {fx: "fy", y1: y.domain[0], y2: y.domain[1], fill: r => govColor(r.g), fillOpacity: 0.07}),
        Plot.barY(rows, {fx: "fy", x: "key", y1: y.domain[0], y2: "v", fill, stroke: d => color(d.key), strokeWidth: d => outlined(d) ? 1.5 : 0,
          rx: 2, title: d => `${title(d)}\n${govText(govsIn(...fyRange(d.fy)))}`, tip: true}),
      ]}));
  }

  // ---- Awards and political money on one timeline (two panels, shared x, log y) ----
  const day = s => { if (!s) return null; const d = new Date(String(s).slice(0, 10)); return isNaN(d) ? null : d; };
  const fmtDay = d => d.toISOString().slice(0, 10);

  function timelineData(data, receipts) {
    let dropped = 0;
    const keep = (d) => { const ok = d.v >= MIN_LOG && (d.date || d.x1); if (!ok) dropped++; return ok; };
    const awards = [
      ...(data.grants || []).map(g => ({kind: "Grant", id: g[0], v: +g[1] || 0, date: day(g[2])})),
      ...(data.contracts || []).map(c => ({kind: "Contract", id: c[0], v: +c[1] || 0, date: day(c[2])})),
    ].filter(keep);
    // AEC: financial year only, so a bar spanning 1 July – 30 June. One mark per FY, recipient and series
    // (party for donations; other receipts are their own series).
    const fyDons = d3.rollups(receipts, v => ({v: d3.sum(v, d => d.v), n: v.length, types: [...new Set(v.map(d => d.type))]}),
      d => d.fy, d => d.to, d => d.donation ? chartSeries(d.party) : OTHER_RECEIPT).flatMap(([fy, tos]) =>
      tos.flatMap(([to, ps]) => ps.map(([series, s]) => { const y = parseInt(fy, 10);
        return {fy, to, series, ...s, x1: new Date(`${y}-07-01`), x2: new Date(`${y + 1}-06-30`)}; }))).filter(keep);
    const dated = (data.state_donations || []).map(d => ({date: day(d[0]), to: d[1],
      series: chartSeries(d[2]),
      v: +d[3] || 0, source: d[4]})).filter(keep);
    const order = [...PARTIES, OTHER_RECEIPT];
    const series = [...new Set([...fyDons, ...dated].map(d => d.series))].sort((a, b) => order.indexOf(a) - order.indexOf(b));
    return {awards, fyDons, dated, series, dropped};
  }

  function drawTimeline(tl) {
    const times = [...tl.awards.map(d => +d.date), ...tl.dated.map(d => +d.date), ...tl.fyDons.flatMap(d => [+d.x1, +d.x2])];
    const pad = Math.max(90 * 864e5, (d3.max(times) - d3.min(times)) * 0.02);
    const x = {type: "utc", domain: [new Date(d3.min(times) - pad), new Date(d3.max(times) + pad)], label: null, grid: false};
    const surface = css("--surface-1");
    const awardUrl = d => window.RS_STATIC ? `/${d.kind === "Grant" ? "g" : "c"}/#${d.id}` : `/${d.kind === "Grant" ? "grants" : "tenders"}/${d.id}`;
    const govLine = d => `Government: ${govLabel(govAt(d))}`;

    if (tl.awards.length) mount("em-tl-awards", w => clickable(Plot.plot({
      width: w, height: 260, marginLeft: 64, marginTop: 18, style: plotStyle(), x,
      y: logY(tl.awards.map(d => d.v), "award value ($, log)"),
      color: {domain: ["Grant", "Contract"], range: [css("--s-grants"), css("--s-contracts")]},
      symbol: {domain: ["Grant", "Contract"], range: ["circle", "square"]},
      marks: [
        ...govBandsTime(x.domain[0], x.domain[1]),
        Plot.dot(tl.awards, {x: "date", y: "v", fill: "kind", symbol: "kind", r: 4, fillOpacity: 0.8, stroke: surface, strokeWidth: 1,
          title: d => `${d.kind} ${d.id}\n${fmtMoney(d.v)} · ${fmtDay(d.date)}\n${govLine(d.date)}\nClick to open`, tip: true}),
      ]}), awardUrl));

    const vals = [...tl.fyDons, ...tl.dated].map(d => d.v);
    if (!vals.length) return;
    const other = d => d.series === OTHER_RECEIPT;
    mount("em-tl-dons", w => Plot.plot({
      width: w, height: 220, marginLeft: 64, marginTop: 18, style: plotStyle(), x,
      y: logY(vals, "amount ($, log)"),
      marks: [
        ...govBandsTime(x.domain[0], x.domain[1]),
        Plot.rectY(tl.fyDons, {x1: "x1", x2: "x2", y1: d => d.v / 1.12, y2: d => d.v * 1.12, rx: 2, insetLeft: 1, insetRight: 1,
          fill: d => other(d) ? "none" : donColor(d.series), fillOpacity: 0.75, stroke: d => donColor(d.series), strokeWidth: d => other(d) ? 1.5 : 0}),
        Plot.tip(tl.fyDons, Plot.pointer({x: d => new Date((+d.x1 + +d.x2) / 2), y: "v",
          title: d => `${DON_LABEL(d.series)}: ${fmtMoney(d.v)} (${plural(d.n, "receipt")}${other(d) ? ": " + d.types.join(", ") : ""})\nto ${d.to}\nFY ${d.fy} (AEC return, no exact date)\n${govText(govsIn(d.x1, d.x2))}`})),
        Plot.dot(tl.dated, {x: "date", y: "v", fill: d => donColor(d.series), r: 4, stroke: surface, strokeWidth: 1,
          title: d => `${DON_LABEL(d.series)}: ${fmtMoney(d.v)}\nto ${d.to}\n${fmtDay(d.date)} · ${d.source} disclosure\n${govLine(d.date)}`, tip: true}),
      ]}));
  }
})();
