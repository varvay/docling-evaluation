const SEVERITIES = ["PASS", "DEGRADED", "FAIL", "INVALID", "NOT_RUN"];
const ICON = { PASS: "✓", DEGRADED: "!", FAIL: "✕", INVALID: "?", NOT_RUN: "–" };
const FORMATS = ["pdf", "image", "docx", "pptx", "xlsx", "html", "md", "asciidoc", "csv"];
const FORMAT_NAMES = { pdf: "PDF", image: "Image", docx: "DOCX", pptx: "PPTX", xlsx: "XLSX", html: "HTML", md: "Markdown", asciidoc: "AsciiDoc", csv: "CSV" };
const FEATURES = {
  atom: "one element alone (baseline)", pair: "two elements together (baseline)", baseline: "a plain report page", table: "rows, columns, merges, headers", text: "paragraphs and inline formatting",
  list: "bullets, numbering, nesting", heading: "titles and heading levels", formula: "maths, inline and display",
  code: "code blocks", form: "key-value fields, checkboxes", picture: "images, charts, captions",
  references: "footnotes, contents, bibliography", "reading-order": "columns, sidebars, floats",
  page: "scan quality, fonts, scripts", markup: "format-specific constructs", composition: "one element nested in another",
};
const CONFIGS = {
  default: "Docling's default settings", "table-accurate": "slower, more accurate table model", "ocr-full": "OCR on the whole page",
  enrich: "formula, code and picture enrichment", structure: "heading levels and super/subscript recovery", vlm: "vision model: Granite Docling 258M",
  "vlm-v2-500m": "vision model: Granite Docling V2 500M", "vlm-v2-2b": "vision model: Granite Docling V2 2B",
};
const REPO = "https://github.com/varvay/docling-evaluation";
const $ = (id) => document.getElementById(id);
const PAGE = document.body.dataset.page;
let INDEX = null, ENTRY = null, RUN = null, selected = null;

const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const badge = (s) => `<span class="badge ${s}" aria-hidden="true">${ICON[s]}</span>`;
const title = (s) => s === "NOT_RUN" ? "Not run" : s[0] + s.slice(1).toLowerCase();
const counts = (rows) => { const c = { PASS: 0, DEGRADED: 0, FAIL: 0, INVALID: 0, NOT_RUN: 0 }; rows.forEach((r) => c[r.severity]++); return c; };
const pct = (part, total) => (total ? Math.round((100 * part) / total) : 0);
const short = (commit) => (commit ? commit.slice(0, 7) : "unknown");
const fmtName = (f) => FORMAT_NAMES[f] || f;
const dateText = (d) => (d ? new Date(d + "T00:00:00Z").toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" }) : "unknown");
const testSetText = (ts) => (ts.kaggle_version ? `test set v${ts.kaggle_version}` : `test set ${ts.fingerprint}`);

function rowsFor(config, kind = $("kind").value, query = $("search").value.trim().toLowerCase()) {
  return RUN.results[config].filter((r) => (kind === "all" || (kind === "pairwise") === r.pairwise) && (!query || r.case.includes(query)));
}

const pageUrl = (file, params = {}) => `${file}?${new URLSearchParams({ run: ENTRY.run, ...params })}`;

function renderRunBar() {
  const cases = Object.values(ENTRY.default_summary).reduce((sum, n) => sum + n, 0);
  $("runmeta").textContent = `${cases.toLocaleString()} cases · ${ENTRY.configs.length} configurations · ${ENTRY.climb === "full" ? "every case ran" : `${ENTRY.default_summary.NOT_RUN.toLocaleString()} not run`}`;
}

function renderData() {
  const ts = RUN.test_set;
  const fact = (k, v) => `<dt>${k}</dt><dd>${v}</dd>`;
  $("facts").innerHTML =
    fact("Docling", esc(RUN.docling)) +
    fact("Test set", `${ts.kaggle_version ? `<a href="https://www.kaggle.com/datasets/varvay/docling-evaluation-test-set/versions/${esc(ts.kaggle_version)}">version ${esc(ts.kaggle_version)}</a> of the test-set dataset on Kaggle` : "unpublished"}, fingerprint <code>${esc(ts.fingerprint)}</code>`) +
    fact("Environment", esc(RUN.environment)) +
    fact("Configurations", RUN.configs.map((c) => `<code>${esc(c)}</code>`).join(", ")) +
    fact("Raw results", RUN.results_version ? `<a href="https://www.kaggle.com/datasets/varvay/docling-evaluation-results/versions/${esc(RUN.results_version)}">version ${esc(RUN.results_version)}</a> of the results dataset on Kaggle` : "not archived yet") +
    fact("Code of the run", `<a href="${REPO}/tree/${esc(RUN.code_commit)}"><code>${short(RUN.code_commit)}</code></a>`) +
    fact("Graded with", `<a href="${REPO}/tree/${esc(RUN.grader_commit)}"><code>${short(RUN.grader_commit)}</code></a> on ${esc(RUN.graded)}`) +
    fact("Run finished", esc(dateText(RUN.finished)));
  const base = new URL(".", location.href).href;
  $("downloads").innerHTML =
    `<li><span><b>This run</b>: every case and configuration</span><span><a href="${ENTRY.json}">JSON</a> · <a href="${ENTRY.csv}">CSV</a></span></li>` +
    `<li><span><b>All runs</b>: an index linking each run's files</span><span><a href="data/index.json">JSON</a></span></li>` +
    `<li><span><b>Raw Docling output</b> of each run</span><span><a href="https://www.kaggle.com/datasets/varvay/docling-evaluation-results">Kaggle</a></span></li>` +
    `<li><span><b>Test documents</b> with their expected content</span><span><a href="https://www.kaggle.com/datasets/varvay/docling-evaluation-test-set">Kaggle</a></span></li>` +
    `<li><span><b>The notebook</b> that ran the evaluation</span><span><a href="https://www.kaggle.com/code/varvay/docling-evaluation-run">Kaggle</a></span></li>` +
    `<li><span><b>Code</b>: generator, runner and grader</span><span><a href="${REPO}">GitHub</a></span></li>` +
    `<li><span class="muted">From code: <code>${esc(base)}data/index.json</code></span><span></span></li>`;
}

function renderSummary() {
  const rows = RUN.results.default, c = counts(rows), total = rows.length;
  $("summarySub").textContent = `${total.toLocaleString()} cases across ${new Set(rows.map((r) => r.format)).size} formats, with Docling's default settings.`;
  $("bigbar").innerHTML = SEVERITIES.filter((s) => c[s]).map((s) => `<i class="s-${s}" style="flex:${c[s]}"></i>`).join("");
  $("bigbar").setAttribute("aria-label", SEVERITIES.filter((s) => c[s]).map((s) => `${c[s]} ${title(s).toLowerCase()}`).join(", "));
  $("stats").innerHTML = ["PASS", "DEGRADED", "FAIL"].concat(c.NOT_RUN ? ["NOT_RUN"] : []).map((s) =>
    `<div class="stat"><div class="lab">${badge(s)}${title(s)}</div><div class="num">${pct(c[s], total)}%</div><div class="cnt">${c[s].toLocaleString()} cases</div></div>`).join("");
}

function renderAccuracy() {
  const a = RUN.climb_accuracy, box = $("accuracy");
  if (!a) { box.hidden = true; box.innerHTML = ""; return; }
  const share = a.pruned ? Math.round((a.pruned_would_hold / a.pruned) * 100) : 0;
  const stat = (label, value, note) => `<div class="stat"><div class="lab">${esc(label)}</div><div class="num">${esc(String(value))}</div><div class="cnt">${esc(note)}</div></div>`;
  box.innerHTML = `<h3>How accurate is fail-fast?</h3>
    <p class="muted">Measured by the full run <code>${esc(a.full_run)}</code>, which ran every case, against the fail-fast run <code>${esc(a.fail_fast_run)}</code>: the climb is replayed on the full run's real verdicts. <a href="https://github.com/varvay/docling-evaluation/blob/master/CLIMB-ACCURACY.md">Details</a>.</p>
    <div class="stats">${stat("Pruned by fail-fast", a.pruned.toLocaleString(), "cases not run")}${stat("Pruned correctly", a.pruned_failing.toLocaleString(), "really fail")}${stat("Would have held", `${share}%`, `${a.pruned_would_hold} pruned cases pass or degrade`)}${stat("Interactions", a.interactions.toLocaleString(), "fail although every parent held")}${stat("Runs agree", `${a.agreement[0]} / ${a.agreement[1]}`, "cases both ran")}</div>`;
  box.hidden = false;
}

function groups(rows) {
  const map = {};
  rows.forEach((r) => (map[`${r.feature}|${r.format}`] ||= []).push(r));
  return Object.entries(map).map(([key, list]) => ({ key, list, pass: counts(list).PASS / list.length }));
}

function renderHighlights() {
  const ranked = groups(RUN.results.default).filter((g) => g.list.length >= 5);
  const item = (g) => { const [f, fmt] = g.key.split("|"); return `<li><a href="${esc(pageUrl("results.html", { cell: g.key }))}">${esc(f)} in ${esc(fmtName(fmt))}</a><span class="v">${pct(counts(g.list).PASS, g.list.length)}% pass <span class="n">of ${g.list.length}</span></span></li>`; };
  $("best").innerHTML = [...ranked].sort((a, b) => b.pass - a.pass || b.list.length - a.list.length).slice(0, 6).map(item).join("");
  $("worst").innerHTML = [...ranked].sort((a, b) => a.pass - b.pass || b.list.length - a.list.length).slice(0, 6).map(item).join("");
}

function cellHtml(list, key) {
  if (!list.length) return `<td class="cell na" aria-label="not tested">–</td>`;
  const c = counts(list);
  const label = `${key.replace("|", " in ")}: ${SEVERITIES.filter((s) => c[s]).map((s) => `${c[s]} ${title(s).toLowerCase()}`).join(", ")}`;
  return `<td class="cell${selected === key ? " selected" : ""}" tabindex="0" role="button" data-key="${esc(key)}" aria-label="${esc(label)}"><div class="pct">${pct(c.PASS, list.length)}%</div><div class="mini">${SEVERITIES.filter((s) => c[s]).map((s) => `<i class="s-${s}" style="flex:${c[s]}"></i>`).join("")}</div><div class="n">${list.length} case${list.length === 1 ? "" : "s"}</div></td>`;
}

const totalCell = (list, cls = "") => `<td class="${cls}"><div class="pct">${pct(counts(list).PASS, list.length)}%</div><div class="n">${list.length} cases</div></td>`;

function renderMatrix() {
  const config = $("config").value, rows = rowsFor(config);
  const features = [...new Set(rows.map((r) => r.feature))].sort();
  const formats = FORMATS.filter((f) => rows.some((r) => r.format === f));
  let html = `<thead><tr><th scope="col">Feature</th>${formats.map((f) => `<th scope="col">${fmtName(f)}</th>`).join("")}<th scope="col" class="total">All formats</th></tr></thead><tbody>`;
  for (const feature of features) {
    const own = rows.filter((r) => r.feature === feature);
    html += `<tr><th scope="row">${esc(feature)}<small>${esc(FEATURES[feature] || "")}</small></th>` + formats.map((f) => cellHtml(own.filter((r) => r.format === f), `${feature}|${f}`)).join("") + totalCell(own, "total") + "</tr>";
  }
  html += `<tr class="totals"><th scope="row">All features</th>` + formats.map((f) => totalCell(rows.filter((r) => r.format === f))).join("") + totalCell(rows, "total") + "</tr>";
  $("matrix").innerHTML = rows.length ? html + "</tbody>" : `<tbody><tr><td class="muted">No cases match the filters.</td></tr></tbody>`;
  $("configNote").textContent = config === "default" ? "" : `${config} only re-ran the ${RUN.results[config].length} PDF and image cases that did not pass with default settings, so its percentages are not comparable with default.`;
}

function axisLines(list) {
  const axes = {};
  list.filter((r) => !r.pairwise && r.severity !== "INVALID").forEach((r) => (axes[r.axis] ||= []).push(r));
  return Object.entries(axes).sort().map(([axis, items]) => {
    items.sort((a, b) => a.rank - b.rank);
    return { axis, first: items.find((r) => r.severity !== "PASS"), content: items.find((r) => r.kinds.some((k) => k !== "role")), last: items[items.length - 1].level };
  });
}

const verdict = (r) => `<span class="verdict">${badge(r.severity)}${title(r.severity)}</span>${r.kinds.length ? ` <span class="kinds">${r.kinds.join(", ")}</span>` : ""}`;

function renderDetail() {
  if (!selected) { $("detail").hidden = true; return; }
  const [feature, format] = selected.split("|"), config = $("config").value;
  const list = rowsFor(config).filter((r) => r.feature === feature && r.format === format);
  $("detail").hidden = false;
  $("detailTitle").textContent = `${feature} in ${fmtName(format)}${config === "default" ? "" : `, ${config}`}`;
  if (!list.length) { $("detailBody").innerHTML = `<p class="muted">No cases match the filters.</p>`; return; }
  const lines = axisLines(list);
  let html = "";
  if (lines.length) {
    html += `<p class="muted">Each difficulty axis goes from easy to hard. <b>Breaks at</b> is the first level that does not pass. <b>Content breaks at</b> ignores errors that only mislabel an element.</p>
      <div class="scroll"><table><thead><tr><th>Difficulty axis</th><th>Breaks at</th><th>Content breaks at</th></tr></thead><tbody>` +
      lines.map((l) => `<tr><td>${esc(l.axis)}</td>
        <td>${l.first ? `level <code>${esc(l.first.level)}</code> ${verdict(l.first)}` : `<span class="good">passes every level, up to <code>${esc(l.last)}</code></span>`}</td>
        <td>${l.content ? `level <code>${esc(l.content.level)}</code> ${verdict(l.content)}` : `<span class="good">holds up to <code>${esc(l.last)}</code></span>`}</td></tr>`).join("") +
      `</tbody></table></div>`;
  }
  html += `<h3 style="margin:20px 0 8px">Cases (${list.length})</h3><div class="scroll"><table><thead><tr><th>Case</th><th>Verdict</th><th>Findings</th></tr></thead><tbody>` +
    [...list].sort((a, b) => a.case.localeCompare(b.case)).map((r) => `<tr><td><code>${esc(r.case)}</code></td><td>${verdict(r)}</td><td>${r.reasons.length ? `<details class="why"><summary>${r.reasons.length} finding${r.reasons.length > 1 ? "s" : ""}</summary><ul>${r.reasons.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>` : `<span class="muted">none</span>`}</td></tr>`).join("") +
    `</tbody></table></div>`;
  $("detailBody").innerHTML = html;
}

function renderConfigs() {
  const reruns = RUN.configs.filter((c) => c !== "default");
  if (!reruns.length) { $("configs").innerHTML = `<tbody><tr><td class="muted">This run used only the default settings.</td></tr></tbody>`; return; }
  const def = Object.fromEntries(RUN.results.default.map((r) => [r.case, r.severity]));
  const rank = { PASS: 0, DEGRADED: 1, FAIL: 2, INVALID: 3, NOT_RUN: 4 };
  let html = `<thead><tr><th>Configuration</th><th class="num">Cases re-run</th><th class="num">Now pass</th><th class="num">Better than default</th><th class="num">Worse than default</th></tr></thead><tbody>`;
  for (const config of reruns) {
    const list = RUN.results[config], c = counts(list);
    const better = list.filter((r) => def[r.case] && rank[r.severity] < rank[def[r.case]]).length;
    const worse = list.filter((r) => def[r.case] && rank[r.severity] > rank[def[r.case]]).length;
    html += `<tr><td><code>${esc(config)}</code> <span class="muted">${esc(CONFIGS[config] || "")}</span></td><td class="num">${list.length}</td><td class="num">${c.PASS}</td><td class="num good">${better}</td><td class="num bad">${worse}</td></tr>`;
  }
  $("configs").innerHTML = html + "</tbody>";
}

function render() {
  renderMatrix(); renderDetail();
  const params = {};
  if ($("config").value !== "default") params.config = $("config").value;
  if (selected) params.cell = selected;
  history.replaceState(null, "", pageUrl("results.html", params));
}

function select(key) { selected = key; render(); $("detail").scrollIntoView({ behavior: "smooth", block: "start" }); }

function showTooltip(cell, event) {
  const [feature, format] = cell.dataset.key.split("|");
  const c = counts(rowsFor($("config").value).filter((r) => r.feature === feature && r.format === format));
  $("tooltip").innerHTML = `<b>${esc(feature)} in ${esc(fmtName(format))}</b>` + SEVERITIES.filter((s) => c[s]).map((s) => `<div>${badge(s)}${title(s)}: ${c[s]}</div>`).join("");
  $("tooltip").style.display = "block";
  $("tooltip").style.left = `${Math.min(event.clientX + 14, window.innerWidth - 200)}px`;
  $("tooltip").style.top = `${event.clientY + 14}px`;
}

function startResults() {
  $("legend").innerHTML = SEVERITIES.filter((s) => s !== "INVALID").map((s) => `<span>${badge(s)}${title(s)}</span>`).join("") + "<span>The number is the share that pass; the bar splits the rest.</span>";
  ["config", "kind"].forEach((id) => $(id).addEventListener("change", render));
  $("search").addEventListener("input", render);
  const pick = (e) => { const cell = e.target.closest("[data-key]"); return cell && !cell.classList.contains("na") ? cell : null; };
  $("matrix").addEventListener("mousemove", (e) => { const cell = pick(e); cell ? showTooltip(cell, e) : ($("tooltip").style.display = "none"); });
  $("matrix").addEventListener("mouseleave", () => ($("tooltip").style.display = "none"));
  $("matrix").addEventListener("click", (e) => { const cell = pick(e); if (cell) select(cell.dataset.key); });
  $("matrix").addEventListener("keydown", (e) => { const cell = pick(e); if (cell && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); select(cell.dataset.key); } });
  $("closeDetail").addEventListener("click", () => { selected = null; render(); $("matrix").scrollIntoView({ behavior: "smooth" }); });
}

function renderResults(config, cell) {
  $("config").innerHTML = RUN.configs.map((c) => `<option value="${esc(c)}">${esc(c)}: ${esc(CONFIGS[c] || "")}</option>`).join("");
  $("config").value = RUN.configs.includes(config) ? config : "default";
  selected = RUN.results.default.some((r) => `${r.feature}|${r.format}` === cell) ? cell : null;
  render();
  if (selected) $("detail").scrollIntoView();
}

// What each page shows. A page with `report` loads that rendered report of the run; the others load the run's verdicts.
const SHOW = {
  overview: { render: () => { renderSummary(); renderAccuracy(); renderHighlights(); } },
  findings: { report: "findings" },
  results: { start: startResults, render: renderResults },
  lines: { report: "lines" },
  configurations: { render: renderConfigs },
  data: { render: renderData },
};

async function get(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: ${response.status}`);
  return response;
}

async function loadReport(name, anchor) {
  const run = ENTRY.run;
  let html;
  try { html = await (await get(`data/${encodeURIComponent(run)}-${name}.html`)).text(); }
  catch (error) { html = `<p class="muted">This run's report could not be loaded, or is not written yet.</p>`; }
  if (run !== ENTRY.run) return;
  $("report").innerHTML = html;
  if (name === "lines") { showSection(anchor); return; }
  const target = anchor && document.getElementById(anchor);
  if (target) target.scrollIntoView();
}

// The Breaking points page shows one feature at a time; the introduction stays above it.
function showSection(anchor) {
  const headings = [...document.querySelectorAll("#report h2")];
  if (!headings.length) return;
  const chosen = headings.find((h) => h.id === anchor) || headings[0];
  for (const heading of headings) {
    for (let node = heading; node && (node === heading || node.tagName !== "H2"); node = node.nextElementSibling) node.hidden = heading !== chosen;
  }
  document.querySelectorAll("#report .contents a").forEach((a) => (a.hash === `#${chosen.id}` ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")));
}

async function loadRun(runId, { config, cell, anchor } = {}) {
  ENTRY = INDEX.runs.find((r) => r.run === runId) || INDEX.runs[0];
  document.querySelectorAll("a[data-keep-run]").forEach((a) => (a.href = pageUrl(a.getAttribute("href").split("?")[0])));
  const show = SHOW[PAGE];
  if (!show) return;
  $("run").value = ENTRY.run;
  history.replaceState(null, "", pageUrl(location.pathname.split("/").pop() || "index.html") + (anchor ? `#${anchor}` : ""));
  renderRunBar();
  if (show.report) return loadReport(show.report, anchor);
  const run = ENTRY.run, loaded = await (await get(ENTRY.json)).json();
  if (run !== ENTRY.run) return;
  RUN = loaded;
  show.render(config, cell);
}

async function init() {
  const params = new URLSearchParams(location.search);
  const hash = decodeURIComponent(location.hash.slice(1));
  try { INDEX = await (await get("data/index.json")).json(); }
  catch (error) { if ($("runmeta")) $("runmeta").innerHTML = `Could not load <code>data/index.json</code>. Open this page through a web server, for example <code>python -m http.server -d docs</code>.`; return; }
  if (!INDEX.runs.length) { if ($("run")) { $("runmeta").textContent = "No runs published yet."; $("run").hidden = true; } return; }
  // Links to the former single page look like #run/config/cell: they keep working.
  const [oldRun, oldConfig, oldCell] = hash.split("/");
  if (PAGE === "overview" && INDEX.runs.some((r) => r.run === oldRun)) {
    if (oldCell || (oldConfig && oldConfig !== "default")) { location.replace(`results.html?${new URLSearchParams({ run: oldRun, config: oldConfig, cell: oldCell || "" })}`); return; }
    params.set("run", oldRun);
  }
  if (SHOW[PAGE]) {
    $("run").innerHTML = INDEX.runs.map((r, i) => `<option value="${esc(r.run)}">Docling ${esc(r.docling)}, ${esc(testSetText(r.test_set))}, ${esc(r.climb === "full" ? "full run" : "fail-fast")}, ${esc(dateText(r.finished))}${i === 0 ? " (latest)" : ""}</option>`).join("");
    $("run").addEventListener("change", () => loadRun($("run").value, PAGE === "results" ? { config: $("config").value, cell: selected } : { anchor: decodeURIComponent(location.hash.slice(1)) }));
    if (SHOW[PAGE].start) SHOW[PAGE].start();
  }
  if (PAGE === "lines") window.addEventListener("hashchange", () => showSection(decodeURIComponent(location.hash.slice(1))));
  await loadRun(params.get("run"), { config: params.get("config"), cell: params.get("cell"), anchor: PAGE === "overview" ? "" : hash });
}
init();
