(() => {
  const canvas = document.querySelector("#division-map");
  const setPicker = document.querySelector("#map-boundaries");
  const divisionPicker = document.querySelector("#map-division");
  const status = document.querySelector("#map-status");
  const totals = document.querySelector("#division-totals");
  const money = new Intl.NumberFormat("en-AU", {style: "currency", currency: "AUD", maximumFractionDigits: 0});
  const count = new Intl.NumberFormat("en-AU");
  const context = canvas.getContext("2d");
  const picking = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
  const selection = d3.select(canvas);
  let data, paths = [], path, colour, selected, width, height, pixelRatio;
  let transform = d3.zoomIdentity;
  let requestNumber = 0;

  const slug = name => name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  function divisionURL(d) {
    const name = window.RS_STATIC ? slug(d.electorate) : encodeURIComponent(d.electorate);
    const state = d.state ? "/" + (window.RS_STATIC ? d.state.toLowerCase() : d.state) : "";
    return "/electorates/" + name + state + (window.RS_STATIC ? "/" : "");
  }

  function draw() {
    context.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    context.clearRect(0, 0, width, height);
    picking.resetTransform();
    picking.clearRect(0, 0, width, height);
    for (const target of [context, picking]) {
      target.save();
      target.translate(transform.x, transform.y);
      target.scale(transform.k, transform.k);
    }
    context.lineWidth = 0.65 / transform.k;
    context.strokeStyle = css("--surface-1");
    paths.forEach((item, index) => {
      context.fillStyle = item.data.value > 0 ? colour(item.data.value) : css("--border");
      context.fill(item.shape);
      context.stroke(item.shape);
      const key = index + 1;
      picking.fillStyle = `rgb(${key & 255}, ${key >> 8}, 0)`;
      picking.fill(item.shape);
    });
    if (selected) {
      context.lineWidth = 2.5 / transform.k;
      context.strokeStyle = css("--text-primary");
      context.stroke(selected.shape);
    }
    context.restore();
    picking.restore();
  }

  const zoom = d3.zoom().scaleExtent([1, 100]).on("zoom", event => {
    transform = event.transform;
    draw();
  });
  selection.call(zoom);

  function layout() {
    if (!data) return;
    width = Math.max(canvas.clientWidth, 1);
    height = canvas.clientHeight;
    pixelRatio = devicePixelRatio || 1;
    canvas.width = Math.round(width * pixelRatio);
    canvas.height = Math.round(height * pixelRatio);
    picking.canvas.width = width;
    picking.canvas.height = height;
    path = d3.geoPath(d3.geoMercator().fitExtent([[12, 12], [width - 12, height - 12]], data));
    paths = data.features.map(feature => ({feature, data: feature.properties, shape: new Path2D(path(feature))}));
    reset();
  }

  function reset() {
    selected = null;
    divisionPicker.value = "";
    status.textContent = "Select a division for its total. Scroll or pinch to zoom.";
    selection.call(zoom.transform, d3.zoomIdentity);
  }

  function atPointer(event) {
    const [x, y] = d3.pointer(event, canvas).map(Math.floor);
    if (x < 0 || x >= width || y < 0 || y >= height) return null;
    const [r, g, , a] = picking.getImageData(x, y, 1, 1).data;
    return a === 255 ? paths[r + (g << 8) - 1] : null;
  }

  function showDivision(item) {
    status.replaceChildren();
    const link = document.createElement("a");
    link.href = divisionURL(item.data);
    link.textContent = item.data.electorate;
    status.append(link, ` · ${money.format(item.data.value)} · ${count.format(item.data.grants)} grants`);
  }

  canvas.addEventListener("pointermove", event => {
    if (!data || event.buttons) return;
    const item = atPointer(event);
    canvas.style.cursor = item ? "pointer" : "grab";
    if (item) showDivision(item);
    else if (selected) showDivision(selected);
  });
  canvas.addEventListener("click", event => {
    const item = data && atPointer(event);
    if (item) location.href = divisionURL(item.data);
  });
  divisionPicker.addEventListener("change", () => {
    if (!divisionPicker.value) return reset();
    selected = paths[Number(divisionPicker.value) - 1];
    const [[left, top], [right, bottom]] = path.bounds(selected.feature);
    const k = Math.max(1, Math.min(100, (width * 0.75) / (right - left), (height * 0.75) / (bottom - top)));
    const x = width / 2 - k * (left + right) / 2;
    const y = height / 2 - k * (top + bottom) / 2;
    selection.call(zoom.transform, d3.zoomIdentity.translate(x, y).scale(k));
    showDivision(selected);
  });
  document.querySelector("#map-reset").addEventListener("click", () => { if (data) reset(); });
  new ResizeObserver(() => {
    if (data && (canvas.clientWidth !== width || canvas.clientHeight !== height)) layout();
  }).observe(canvas);

  function updateTable(features) {
    const ordered = [...features].sort((a, b) => b.properties.value - a.properties.value);
    totals.replaceChildren(...ordered.map(({properties: d}) => {
      const row = document.createElement("tr");
      const link = document.createElement("a");
      link.href = divisionURL(d);
      link.textContent = d.electorate;
      row.insertCell().append(link);
      row.insertCell().textContent = d.state || "–";
      for (const value of [count.format(d.grants), money.format(d.value)]) {
        const cell = row.insertCell();
        cell.className = "num";
        cell.textContent = value;
      }
      return row;
    }));
  }

  async function load() {
    const request = ++requestNumber;
    status.textContent = "Loading map…";
    const set = setPicker.selectedOptions[0];
    const url = window.RS_STATIC ? `/data/maps/${set.value}.json` : `/api/electorate-map/${set.value}`;
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error(response.statusText);
      const nextData = await response.json();
      if (request !== requestNumber) return;
      data = nextData;
      const positive = data.features.map(d => d.properties.value).filter(value => value > 0);
      const [min, max] = d3.extent(positive);
      colour = d3.scaleSequentialLog([min || 1, max || 1], x => d3.interpolateBlues(0.25 + 0.75 * x));
      document.querySelector("#map-min").textContent = money.format(min || 0);
      document.querySelector("#map-max").textContent = money.format(max || 0);
      document.querySelector("#boundary-source").href = set.dataset.source;
      divisionPicker.replaceChildren(new Option("Select a division", ""));
      data.features.forEach((d, i) => divisionPicker.add(new Option(d.properties.electorate, i + 1)));
      updateTable(data.features);
      canvas.hidden = false;
      layout();
    } catch {
      if (request !== requestNumber) return;
      canvas.hidden = true;
      status.textContent = "This boundary set could not be loaded. The table shows the last available set.";
    }
  }

  setPicker.addEventListener("change", load);
  load();
})();
