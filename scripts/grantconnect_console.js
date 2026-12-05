// GrantConnect detail-page exporter: run in your own Chrome on https://www.grants.gov.au
//
// 1. `uv run rortsnort grants-todo` writes data/browser/ga_ids.txt (GA IDs still missing details, newest first).
// 2. Open https://www.grants.gov.au, open DevTools → Console, paste this whole file, press Enter.
// 3. Click "Choose GA ID list" (top right) and pick ga_ids.txt. It starts straight away.
// 4. Every 250 grants it downloads grants_show_<n>.csv (ga_id, uuid, fetched_at, html). Import them with
//    `uv run rortsnort import-grant-pages ~/Downloads/grants_show_*.csv`.
//
// Pace: WORKERS grants are fetched in parallel, but all workers share one limit of RATE requests per second
// (two requests per grant), so the site sees a steady RATE req/s, never a burst. It stops everything on the
// first block (HTTP 403/429 or an error page) and remembers its place in localStorage: paste it again to
// resume, or run RS_GC.reset() to start over. RS_GC.stop() stops after the grants in progress.
(() => {
  const WORKERS = 4;    // grants in flight at once (more only helps if replies are slow; RATE sets the pace)
  const RATE = 0.5;     // requests per second across all workers (≈1 grant every 4 s). 2/s got blocked within minutes.
  const BATCH = 250, KEY = "rortsnort_gc";
  const SITE = location.origin;
  const LIST = id => `${SITE}/Ga/ListResult?Type=Ga&AgencyStatus=-1&KeywordTypeSearch=AllWord&DateType=Publish%20Date&GaId=${id}`;
  if (!/grants\.gov\.au$/.test(location.hostname)) return alert("Run this on https://www.grants.gov.au");
  if (window.RS_GC && window.RS_GC.running) return console.warn("RortSnort exporter already running");

  // pos = every index below it is finished (low-water mark), so a resume never skips a grant that was in flight.
  const state = JSON.parse(localStorage.getItem(KEY) || "null") || {ids: [], pos: 0, batch: 0};
  const rows = [];
  let running = false, stopping = false, blocked = null, next = 0, finishedCount = 0, skipped = 0, started = 0;
  const finished = new Set();
  const save = () => localStorage.setItem(KEY, JSON.stringify(state));
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  // Shared rate limiter: each request reserves the next free slot, 1000/RATE ms apart.
  let nextSlot = 0;
  async function slot() {
    const now = Date.now(), at = Math.max(now, nextSlot);
    nextSlot = at + 1000 / RATE;
    if (at > now) await sleep(at - now);
  }

  // UI
  const box = document.createElement("div");
  box.style.cssText = "position:fixed;top:8px;right:8px;z-index:99999;background:#fff;color:#111;border:2px solid #333;padding:8px 10px;font:13px system-ui;max-width:360px;box-shadow:0 2px 8px rgba(0,0,0,.3)";
  box.innerHTML = `<b>RortSnort GrantConnect export</b><div id="rsgc-msg" style="margin:6px 0">Ready.</div>
    <input type="file" id="rsgc-file" accept=".txt" style="display:none"><button id="rsgc-pick">Choose GA ID list</button>
    <button id="rsgc-stop">Stop</button> <button id="rsgc-save">Save CSV now</button>`;
  document.body.appendChild(box);
  const msg = t => { box.querySelector("#rsgc-msg").textContent = t; console.log("[RortSnort]", t); };

  const csvCell = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
  function download() {
    if (!rows.length) return;
    state.batch += 1; save();
    const csv = "ga_id,uuid,fetched_at,html\n" + rows.map(r => [r.ga_id, r.uuid, r.fetched_at, r.html].map(csvCell).join(",")).join("\n") + "\n";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], {type: "text/csv"}));
    a.download = `grants_show_${String(state.batch).padStart(4, "0")}.csv`;
    document.body.appendChild(a); a.click(); a.remove();
    rows.length = 0;
  }

  async function get(url) {
    await slot();
    if (blocked) throw blocked;
    const r = await fetch(url, {credentials: "include"});
    const text = await r.text();
    if (r.status === 403 || r.status === 429 || /The request could not be satisfied|Request blocked/.test(text))
      throw (blocked = blocked || new Error(`blocked (HTTP ${r.status}) at ${url}`));
    if (!r.ok) return null;
    return text;
  }

  // Same rule as rortsnort.sources.grants_parse.ga_show_uuid: the Show link immediately before the ID's
  // result heading (the page also echoes the ID and links the last grant viewed).
  function showUuid(html, id) {
    const re = new RegExp(`\\b${id}\\b(?!-V)`, "gi");
    let m;
    while ((m = re.exec(html))) {
      const before = html.slice(Math.max(0, m.index - 300), m.index);
      const links = [...before.matchAll(/\/Ga\/Show\/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/gi)];
      if (links.length) return links[links.length - 1][1].toLowerCase();
    }
    return null;
  }

  async function fetchOne(id) {
    const list = await get(LIST(id));
    const uuid = list && showUuid(list, id);
    if (!uuid) { skipped += 1; console.warn("[RortSnort] no result for", id); return; }
    const show = await get(`${SITE}/Ga/Show/${uuid}`);
    const doc = show && new DOMParser().parseFromString(show, "text/html");
    const content = doc && doc.querySelector(".listInner");
    const shown = content && (content.textContent.match(/GA ID:?\s*(GA\d+)/i) || [])[1];
    if (content && shown && shown.toUpperCase() === id) rows.push({ga_id: id, uuid, fetched_at: new Date().toISOString(), html: content.outerHTML});
    else { skipped += 1; console.warn("[RortSnort] skipped", id, "(page shows", shown, ")"); }
  }

  function markDone(i) {
    finished.add(i); finishedCount += 1;
    while (finished.has(state.pos)) finished.delete(state.pos++);
    save();
    if (rows.length >= BATCH) download();
    const total = state.ids.length, rate = finishedCount / ((Date.now() - started) / 1000 || 1);
    const left = total - state.pos, eta = rate ? left / rate : 0;
    const etaText = eta > 86400 ? `${(eta / 86400).toFixed(1)} days` : eta > 3600 ? `${(eta / 3600).toFixed(1)} h` : `${Math.round(eta / 60)} min`;
    msg(`${state.pos.toLocaleString()} / ${total.toLocaleString()} (${(100 * state.pos / total).toFixed(2)}%) · ` +
        `${rate.toFixed(2)} grants/s · ETA ${etaText} · ${rows.length} in batch · skipped ${skipped}`);
  }

  async function worker() {
    while (!stopping && !blocked && next < state.ids.length) {
      const i = next++;
      try { await fetchOne(state.ids[i]); }
      catch (e) { if (blocked) return; console.warn("[RortSnort]", state.ids[i], e); skipped += 1; }
      markDone(i);
    }
  }

  async function run() {
    running = true; stopping = false; blocked = null;
    next = state.pos; finished.clear(); finishedCount = 0; skipped = 0; started = Date.now();
    await Promise.all(Array.from({length: WORKERS}, worker));
    download();
    running = false;
    const where = `${state.pos.toLocaleString()} / ${state.ids.length.toLocaleString()}`;
    msg(blocked ? `Stopped: ${blocked.message}. Batch saved at ${where}. Paste again later to resume.`
        : stopping ? `Stopped at ${where}. Paste again to resume.` : "Done.");
  }

  box.querySelector("#rsgc-pick").onclick = () => box.querySelector("#rsgc-file").click();
  box.querySelector("#rsgc-file").onchange = async e => {
    const ids = (await e.target.files[0].text()).split(/\s+/).map(s => s.trim().toUpperCase()).filter(s => /^GA\d+$/.test(s));
    Object.assign(state, {ids, pos: 0, batch: state.batch || 0}); save();
    msg(`Loaded ${ids.length.toLocaleString()} IDs.`); run();
  };
  box.querySelector("#rsgc-stop").onclick = () => { stopping = true; msg("Stopping after the grants in progress…"); };
  box.querySelector("#rsgc-save").onclick = download;
  window.RS_GC = {get running() { return running; }, stop: () => { stopping = true; },
                  reset: () => { localStorage.removeItem(KEY); msg("Reset."); }, state};
  if (state.ids.length && state.pos < state.ids.length) { msg(`Resuming at ${state.pos} / ${state.ids.length}`); run(); }
  else msg("Choose the GA ID list to start.");
})();
