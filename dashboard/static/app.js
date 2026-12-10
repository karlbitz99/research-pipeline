/* No remote dependencies. Research text is inserted as text, never executable HTML. */
"use strict";
const $ = (selector) => document.querySelector(selector);
const token = $('meta[name="dashboard-token"]').content;
const savedTheme = localStorage.getItem("relay-theme");
if (["light", "dark"].includes(savedTheme)) document.documentElement.dataset.theme = savedTheme;
const stageNames = ["Scope", "Discover", "Read", "Evidence", "Draft", "Verify"];
const captions = ["Define the question", "Find relevant sources", "Extract source text", "Connect claims to sources", "Build the report", "Check the support"];
const statusLabels = {awaiting_review: "Review needed", complete: "Complete", failed: "Needs attention", running: "In progress", queued: "Queued", review: "Review needed", ready: "Handoff saved"};
let state = null, current = null, selected = null, stageIndex = 0, tab = "overview";
let artifact = null, editing = false, dirty = false, busy = false, pollBusy = false;
let markdownView = "rendered";
let reportVersion = "revised";
let detailTicket = 0, artifactTicket = 0, activeJob = null, toastTimer = null;
let lastRelay = null;
let followHandoff = false;
let runKind = null, formEditor = null;
// The follow-up question whose trail the reviewer chose to follow, or null for everything.
let threadFilter = null;
const openDetails = new Set();
const relayMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2).toLowerCase(), value);
    else if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (value !== false && value != null) node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child != null && child !== false) node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}
// data-key lets a re-render hand keyboard focus back to the same control.
const button = (label, fn, cls = "button", disabled = false, key = typeof label === "string" ? label : null) =>
  el("button", {type: "button", class: cls, onclick: fn, disabled, "data-key": key}, label);
const iconPaths = {
  plus: "M12 5v14M5 12h14", search: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4", check: "M5 12.5l4.5 4.5L19 7.5",
  close: "M6 6l12 12M18 6L6 18", alert: "M12 4l9 16H3zM12 10v4M12 17v.3", clock: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM12 7.5V12l3 2",
  flag: "M6 21V4h12l-2.5 4L18 12H6", menu: "M4 7h16M4 12h16M4 17h16", file: "M14 3H6v18h12V7zM14 3v4h4",
  pencil: "M4 20l1-4.5L16 4.5l3.5 3.5L8.5 19z", report: "M6 3h12v18H6zM9 8h6M9 12h6M9 16h3", arrow: "M5 12h14M13 6l6 6-6 6",
};
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", "icon"); svg.setAttribute("aria-hidden", "true");
  path.setAttribute("d", iconPaths[name]); svg.append(path); return svg;
}
const SVG_NS = "http://www.w3.org/2000/svg";
function svgEl(tag, attrs = {}, ...children) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  for (const child of children.flat(Infinity)) if (child) node.append(child);
  return node;
}
// Six teammates in one kit, told apart by hair and skin tone (colors live in styles.css).
// Joints: hip 19,33; knee 19,44.5; shoulder 21,18.5; elbow 21,26.5. CSS rotates each limb.
const RUNNER_HAIR = ["crop", "long", "ponytail", "curls", "bun", "band"];
const HAIR_CAP = "M17.6 12.8C16.4 7.4 19.6 4.3 23.4 4.6C26.2 4.8 28 6.6 28.2 8.6C25.8 7.4 23 7.8 21.4 9.2C20.4 10.2 19.8 11.6 19.8 13.2Z";
const HAIR_EXTRA = {
  long: "M17.4 10.4C16.2 13.6 16.6 18 18.6 20.8L20.6 19.8C19.4 17 19.4 14 20 11.8Z",
  ponytail: "M18.2 7.6C14.6 6.8 12.4 9.4 12.2 13.8C13.4 11.6 15.4 10.6 18 10.6Z",
};
function runnerFigure(i) {
  const style = RUNNER_HAIR[i];
  const line = (cls, x1, y1, x2, y2) => svgEl("line", {class: cls, x1, y1, x2, y2});
  const leg = side => svgEl("g", {class: `thigh ${side}`}, line("limb", 19, 33, 19, 44.5),
    svgEl("g", {class: "shin"}, line("limb", 19, 44.5, 19, 56), line("shoe", 18.6, 56.8, 23.6, 56.8)));
  const arm = (side, baton) => svgEl("g", {class: `arm ${side}`}, line("limb", 21, 18.5, 21, 26.5),
    svgEl("g", {class: "fore"}, line("limb", 21, 26.5, 21, 34), svgEl("circle", {class: "hand", cx: 21, cy: 34.3, r: 1.9}),
      baton && svgEl("rect", {class: "baton", x: 15.6, y: 32.8, width: 11, height: 3.2, rx: 1.6})));
  return svgEl("svg", {class: `runner runner-${i}`, viewBox: "0 0 40 60", "aria-hidden": "true", focusable: "false"},
    svgEl("g", {class: "upper"}, arm("far")), leg("far"), leg("near"), line("shorts", 19, 31.5, 19, 35.5),
    svgEl("g", {class: "upper"},
      style === "curls" && svgEl("circle", {class: "hair", cx: 21.6, cy: 9, r: 7}),
      line("torso", 21.3, 17.6, 19.3, 31.4), line("kit-band", 20.7, 21.6, 20.3, 24.2),
      svgEl("circle", {class: "head", cx: 22.6, cy: 10.2, r: 5.3}), svgEl("circle", {class: "eye", cx: 25.7, cy: 9.7, r: .65}),
      style !== "curls" && svgEl("path", {class: "hair", d: HAIR_CAP}),
      HAIR_EXTRA[style] && svgEl("path", {class: "hair", d: HAIR_EXTRA[style]}),
      style === "bun" && svgEl("circle", {class: "hair", cx: 18.2, cy: 4.6, r: 2.6}),
      style === "band" && line("headband", 17.4, 9.6, 27.9, 7.6),
      arm("near", true)));
}
// Open sections stay open when polling redraws the page.
function disclosure(key, summary, ...children) {
  return el("details", {open: openDetails.has(key), ontoggle: event => { openDetails[event.target.open ? "add" : "delete"](key); }},
    el("summary", {"data-key": `details:${key}`}, summary), children);
}
function keepFocus(render) {
  const active = document.activeElement, key = active?.dataset?.key;
  const peers = () => [...document.querySelectorAll("[data-key]")].filter(node => node.dataset.key === key);
  const index = key ? peers().indexOf(active) : -1;
  render();
  if (index >= 0 && document.activeElement !== active) peers()[index]?.focus({preventScroll: true});
}
const pill = (text, tone = "") => el("span", {class: `pill ${tone}`}, text);
const toneFor = (status) => ({complete: "teal", awaiting_review: "amber", review: "amber", failed: "red", running: "blue"}[status] || "");
const modeLabel = (mode) => ({live: "Live research", demo: "Scripted demo", replay: "Saved replay"}[mode] || mode);
const stageLabel = (id) => stageNames[Number(id?.slice(0, 2)) - 1] || "Research";
// The Draft writes for this reader. "Someone else…" lets the reviewer describe one.
const AUDIENCES = ["A curious reader", "A middle school student", "A high school student", "A college student",
  "A teacher planning a lesson", "A professional in the field", "A researcher or academic",
  "A policymaker or decision-maker", "A journalist or writer"];
// Follow-up questions (F1, F2…) come from an Evidence review that sent the relay back to Discover.
// Each keeps one color and shape, the same as the report's symbols, from its sources to the report.
const MARKS = ["◆", "▲", "■", "●", "★", "⬢"];
function followUps() {
  const later = current?.summary?.inventory?.follow_ups || [], read = current?.summary?.sources?.follow_ups || [];
  return later.length >= read.length ? later : read;
}
const markOf = id => (Number(id.slice(1)) - 1) % MARKS.length + 1;
const mark = id => el("span", {class: `fmark fmark-${markOf(id)}`, "aria-hidden": "true"});
function followTag(id, prefix = "") {
  const item = followUps().find(follow => follow.id === id);
  return el("span", {class: "thread", title: item ? `${id}: ${item.question}` : id}, mark(id), prefix + id);
}
const foundFor = source => followUps().filter(follow => source?.discovery_queries?.includes(follow.question)).map(follow => follow.id);
function threadPanel() {
  const items = followUps(); if (!items.length) return null;
  const summary = current.summary, seen = new Map();
  for (const source of [summary.inventory?.sources, summary.inventory?.candidates, summary.sources?.sources, summary.sources?.candidates].flat().filter(Boolean)) seen.set(source.id, source);
  const readIds = new Set((summary.sources?.sources || []).filter(source => ["read", "partial"].includes(source.status)).map(source => source.id));
  const cited = current.draft?.traceability?.items?.map(item => item.id) || [];
  return el("section", {class: "thread-panel", "aria-labelledby": "thread-title"},
    el("div", {class: "thread-head"}, el("h3", {id: "thread-title"}, "Follow-up questions"),
      threadFilter && button("Show everything", () => { threadFilter = null; renderRun(); }, "button small")),
    el("p", {class: "muted"}, "An Evidence review raised these, and the relay searched again. Each keeps its mark on the sources found for it, the quotes that answer it, and the report. Choose one to follow its trail."),
    el("ul", {}, ...items.map(follow => {
      const found = [...seen.values()].filter(source => source.discovery_queries?.includes(follow.question));
      const quotes = (summary.evidence?.items || []).filter(item => item.answers?.includes(follow.id)).map(item => item.id);
      const used = quotes.filter(eid => cited.includes(eid));
      const trail = [plural(found.length, "source") + " found", `${found.filter(source => readIds.has(source.id)).length} read`,
        quotes.length ? `answered by ${quotes.join(", ")}` : "no quote answers it yet",
        current.draft && quotes.length && (used.length ? `cited in the draft (${used.join(", ")})` : "not cited in the draft")].filter(Boolean).join(" · ");
      const row = button([mark(follow.id), el("strong", {}, follow.id), el("span", {}, follow.question), el("small", {}, trail)],
        () => { threadFilter = threadFilter === follow.id ? null : follow.id; renderRun(); },
        `thread-row${threadFilter === follow.id ? " active" : ""}`, false, `thread:${follow.id}`);
      row.setAttribute("aria-pressed", String(threadFilter === follow.id));
      return el("li", {}, row);
    })));
}
const following = () => followUps().some(follow => follow.id === threadFilter) ? threadFilter : null;
// The research engine writes its notes for the record. Say the same things in everyday words.
const sourceTitle = id => sourceOf(id)?.title || "another source";
const shares = n => `Shares ${n} word${n === "1" ? "" : "s"} with your question`;
const PLAIN = [
  [/^(\d+) segments omitted by lexical context selection\.$/, (_, n) => `${n} passages were left out to stay within the model’s length limit.`],
  [/^Lexical relevance (\d+); education\/government domain heuristic; review quality manually\.$/, (_, n) => `${shares(n)} · a school or government site, which ranks a little higher · check the quality yourself.`],
  [/^Lexical relevance (\d+); search order used for ties; review quality manually\.$/, (_, n) => `${shares(n)} · ties keep the search engine’s order · check the quality yourself.`],
  [/^Possible copy of S[0-9a-f]+\. (.*)$/, (_, rest) => `Might be a copy of another result, so it’s kept as a backup. ${plain(rest)}`],
  [/^New follow-up find; matches (\d+) of (\d+) query words; review quality manually\.$/, (_, n, of) => `Found by a follow-up search · shares ${n} of its ${of} search words · check the quality yourself.`],
  [/^No extractable text; the file may be empty or require OCR\.$/, () => "No readable text found. It may be a video, a scanned image, or an empty page."],
  [/^Source returned HTTP (40[13])\.$/, (_, code) => `The site refused automated access (error ${code}).`],
  [/^Source returned HTTP 404\.$/, () => "The page wasn’t found (error 404)."],
  [/^Source returned HTTP 429\.$/, () => "The site asked for fewer requests (error 429). It may work later."],
  [/^Source returned HTTP (5\d\d)\.$/, (_, code) => `The site had a problem of its own (error ${code}).`],
  [/^Source returned HTTP (\d{3})\.$/, (_, code) => `The site returned error ${code}.`],
  [/^Unsupported source content type: (.*)\.$/, (_, type) => `This kind of file can’t be read (${type}).`],
  [/^Source exceeds the download size limit\.$/, () => "The file is bigger than the download size limit."],
  [/^Source download failed or timed out\.$/, () => "The download failed or took too long."],
  [/^Source hostname could not be resolved\.$/, () => "The website’s address couldn’t be found."],
  [/^Source resolves to a non-public network address\.$/, () => "The address points to a private network, so it was skipped for safety."],
  [/^Encrypted PDFs are unsupported\.$/, () => "The PDF is password-protected."],
  [/^PDF could not be parsed\.$/, () => "The PDF couldn’t be opened."],
  [/^PDF exceeds the 500-page extraction limit\.$/, () => "The PDF has more than 500 pages, the most Read will open."],
  [/^Duplicate normalized content of (S[0-9a-f]+); does not count toward coverage\.$/, (_, id) => `Same text as ${sourceTitle(id)}, so it only counts once.`],
  [/^Only (\d+) usable sources are available; the target is (\d+)\.$/, (_, n, goal) => `Only ${n} of the ${goal} sources needed have enough readable text.`],
  [/^Usable sources do not meet the baseline of two distinct source origins\.$/, () => "All the readable sources come from one website. Aim for at least two different sites."],
  [/^(.*) \(S[0-9a-f]+\) has only ([\d,]+) characters of full sentences, so it does not count\. It may be a banner, login page, or catalogue entry\.$/, (_, title, n) => `${title} has only ${n} characters of full sentences, so it doesn’t count. It may be a cookie banner, login page, or catalogue entry.`],
  [/^Reviewer pick (.*) \(S[0-9a-f]+\) has saved text that contains only (\d+) of (\d+) words from its title and search preview, so it does not count and Evidence need not quote it\. .*$/s, (_, title, n, of) => `Your pick “${title}” doesn’t match its own title: its saved text has only ${n} of the ${of} words from its title and search preview. It may be the site’s home page or a page that links to the real document. It doesn’t count, and Evidence doesn’t have to quote it.`],
  [/^(.*) \(S[0-9a-f]+\) has saved text that contains only (\d+) of (\d+) words from its title and search preview, so it does not count\. .*$/s, (_, title, n, of) => `${title} doesn’t match its own title: its saved text has only ${n} of the ${of} words from its title and search preview. It may be the site’s home page or a page that links to the real document, so it doesn’t count.`],
  [/^Reviewer pick (.*) \(S[0-9a-f]+\) was released at Evidence: (.*)$/s, (_, title, why) => `Your pick “${title}” was set aside at Evidence because nothing in it was usable: ${why}`],
  [/^Reviewer pick (.*) \(S[0-9a-f]+\) cannot be used: (.*)$/s, (_, title, why) => `Your pick “${title}” couldn’t be used. ${plain(why)}`],
  [/^Reviewer pick (.*) \(S[0-9a-f]+\) is not cited in the report\.$/, (_, title) => `Your pick “${title}” isn’t cited in the report.`],
  [/^It was not downloaded before the download budget ran out\.$/, () => "The download limit was reached before it."],
  [/^No usable source text exists\. Evidence generation is blocked\.$/, () => "No source has readable text yet, so Evidence can’t start."],
  [/^Scripted fixture: origin diversity and real research quality are not evaluated\.$/, () => "Demo: the sources are made up, so site variety and research quality aren’t checked."],
  [/^The download-attempt budget is exhausted; no additional download will be made\.$/, () => "This run has used all its downloads, so no more will be made."],
  [/^Download-attempt budget exhausted; remaining candidates were not downloaded\.$/, () => "The download limit was reached, so the remaining sources weren’t downloaded."],
  [/^Some local inputs were omitted by the source limit\.$/, () => "Some of your documents were left out because of the source limit."],
  [/^Source-count and origin checks are baselines; relevance and evidential support require review\.$/, () => "Source counts and site variety are only a starting point. Whether the sources are relevant and back up the claims is for you to judge."],
  [/^Limited source coverage explicitly accepted: (.*)$/s, (_, why) => `You went ahead with fewer sources than the goal: ${why}`],
  [/^Scripted offline fixture with synthetic teaching sources; no fresh research\.$/, () => "Demo with made-up teaching sources. No real research was done."],
  [/^Unperformed follow-up suggestion: (.*)$/s, (_, query) => `Suggested search that wasn’t run: ${query}`],
  [/^Follow-up question (F\d+) has no approved answer: (.*)$/s, (_, id, question) => `${MARKS[markOf(id) - 1]} ${id} is still open: no approved quote answers “${question}”`],
  [/^Follow-up question (F\d+) is answered by (.*), but the report cites none of them\.$/, (_, id, ids) => `${MARKS[markOf(id) - 1]} ${id} has answers (${ids}), but the report doesn’t cite them.`],
  [/^(S[0-9a-f]{12}): (.*)$/s, (_, id, note) => `${sourceTitle(id)}: ${plain(note)}`],
];
// The sections the engine adds to every report, said for a general reader.
const READER = [
  [/^Citation checks verify identifiers and exact quotations\. Semantic support remains subject to model and human review\.$/,
    "The program copied each quote below word for word from its source. Whether a quote backs up its claim was judged by the model and the reviewer; a matching quote doesn’t prove it."],
  [/(PDF page \d+); normalized segment p\d+-b\d+/, "$1"],
  [/, normalized segment p\d+-b\d+/, ""],
  [/^## Pipeline audit$/, "## The model’s review (advice only)"],
  [/^## Processing limitations$/, "## Notes from the research process"],
  [/Retrieved: (\d{4}-\d\d-\d\dT[\d:.]+(?:Z|[+-]\d\d:\d\d)?)/, (whole, when) => isNaN(new Date(when)) ? whole
    : `Retrieved ${new Date(when).toLocaleDateString([], {year: "numeric", month: "long", day: "numeric"})}`],
];
function plain(text) {
  for (const [pattern, say] of PLAIN) {
    const match = text && pattern.exec(text);
    if (match) return say(...match);
  }
  return text;
}
const money = value => value >= 0.01 ? `$${value.toFixed(2)}` : value > 0 ? `$${value.toFixed(4)}` : "$0";
const plural = (n, word, many = `${word}s`) => `${n.toLocaleString()} ${n === 1 ? word : many}`;
function usageText(step) {
  const parts = [];
  if (step.model_calls) parts.push(plural(step.model_calls, "model call") + (step.retries ? ` (${plural(step.retries, "retry", "retries")})` : ""),
    `${(step.prompt_tokens + step.completion_tokens).toLocaleString()} tokens`,
    step.unpriced < step.model_calls && money(step.cost) + (step.unpriced ? "+" : ""));
  if (step.searches) parts.push(plural(step.searches, "search", "searches"));
  if (step.downloads) parts.push(plural(step.downloads, "download"));
  return parts.filter(Boolean).join(" · ");
}
const time = (value) => value ? new Date(value).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}) : "";
const date = (value) => value ? new Date(value).toLocaleDateString([], {month: "short", day: "numeric"}) : "";

function toast(message, error = false) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").className = `toast${error ? " error" : ""}`;
  toastTimer = setTimeout(() => $("#toast").classList.add("hidden"), error ? 12000 : 5000);
}
async function api(path, data) {
  const response = await fetch(path, {method: data === undefined ? "GET" : "POST", cache: "no-store", headers: {
    "X-Dashboard-Token": token, ...(data === undefined ? {} : {"Content-Type": "application/json"})
  }, ...(data === undefined ? {} : {body: JSON.stringify(data)})});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `Request failed (${response.status}).`);
  return result;
}
function iconButton(name, label, fn) {
  const node = button([icon(name)], fn, "icon-button", false, label); node.setAttribute("aria-label", label); return node;
}
function safeHref(value) {
  try { const url = new URL(value); return ["http:", "https:"].includes(url.protocol) && !url.username && !url.password ? url.href : null; }
  catch { return null; }
}
function externalLink(text, value) {
  const href = safeHref(value);
  return href ? el("a", {href, target: "_blank", rel: "noopener noreferrer"}, text) : el("span", {}, text);
}
const hostOf = (value) => { const href = safeHref(value); return href ? new URL(href).hostname.replace(/^www\./, "") : ""; };
// People recognise a title and a site, not a hash. IDs stay available as secondary text.
function sourceOf(id) {
  const summary = current?.summary || {};
  return [...(summary.sources?.sources || []), ...(summary.inventory?.sources || [])].find(item => item.id === id);
}
function sourceName(id) {
  const source = sourceOf(id);
  return source ? [source.title, hostOf(source.location)].filter(Boolean).join(" · ") : id;
}
function fileLabel(path) {
  const name = path.split("/").slice(1).join("/"), id = /^texts\/(S[0-9a-f]+)\.md$/.exec(name)?.[1];
  return id && sourceName(id) !== id ? `Text: ${sourceName(id)}` : name;
}
function quoteSummary(validation) {
  return `${validation.valid} of ${validation.total} quotes found in their source`;
}
function navigateAway() {
  return !dirty || window.confirm("Discard the unsaved changes to this handoff?");
}
function showNew() {
  if (!navigateAway()) return;
  closeRunsMenu();
  selected = current = artifact = activeJob = null;
  editing = dirty = followHandoff = false; formEditor = null; detailTicket++; artifactTicket++;
  history.replaceState(null, "", "#new"); renderRuns(); renderComposer();
  window.scrollTo({top: 0, behavior: "instant"});
}
async function chooseRun(id) {
  if (!navigateAway()) return;
  selected = id; current = artifact = formEditor = threadFilter = null; editing = dirty = followHandoff = false;
  const listed = state?.runs.find(run => run.run_id === id);
  if (listed) runKind = kindOf(listed);
  artifactTicket++; const ticket = ++detailTicket;
  history.replaceState(null, "", `#run=${encodeURIComponent(id)}`); renderRuns();
  $("#workspace").replaceChildren(el("div", {class: "empty"}, el("span", {class: "status-spinner"}), el("p", {}, "Opening saved research…")));
  try {
    const data = await api(`/api/runs/${encodeURIComponent(id)}`);
    if (ticket !== detailTicket) return;
    current = data; stageIndex = Math.max(0, data.stages.findIndex(s => s.id === data.manifest.pending_stage));
    if (data.manifest.status === "complete") stageIndex = 5;
    tab = "overview"; renderRun();
    if (data.report_available) await openReport();
  } catch (error) { if (ticket === detailTicket) { toast(error.message, true); $("#workspace").replaceChildren(el("p", {}, error.message)); } }
}
// History cleanup. Removing moves runs into a hidden folder in this project, where they wait
// until the reviewer restores them or deletes them for good. Nothing leaves this computer.
let historyPicks = new Set(), historyNote = "", purgeArmed = false;
function openHistory(preselect = null) {
  if (!state) return;
  closeRunsMenu(); historyPicks = new Set(preselect ? [preselect] : []); historyNote = ""; purgeArmed = false;
  renderHistory(); $("#history-dialog").showModal();
}
function renderHistory() {
  const dialog = $("#history-dialog"), removed = state.removed ?? [];
  const runs = state.runs.filter(run => !run.busy);
  historyPicks = new Set([...historyPicks].filter(id => runs.some(run => run.run_id === id)));
  const remove = button("", () => changeHistory("remove", [...historyPicks]), "button danger", busy, "history-remove");
  const sync = () => {
    remove.textContent = historyPicks.size ? `Remove ${historyPicks.size} run${historyPicks.size === 1 ? "" : "s"}` : "Remove selected";
    remove.disabled = busy || !historyPicks.size;
    for (const box of dialog.querySelectorAll("[data-pick]")) box.checked = historyPicks.has(box.dataset.pick);
  };
  const pick = (test) => () => { historyPicks = new Set(runs.filter(test).map(run => run.run_id)); sync(); };
  const meta = run => [run.status === "running" ? "Stopped early" : statusLabels[run.status], run.mode !== "live" && modeLabel(run.mode), date(run.started_at)].filter(Boolean).join(" · ");
  const groups = [["live", "Research"], ["practice", "Demos & replays"]].map(([kind, label]) => [label, state.runs.filter(run => kindOf(run) === kind)]).filter(([, items]) => items.length);
  const list = el("div", {class: "history-list", role: "group", "aria-label": "Runs in your history"}, groups.length ? groups.flatMap(([label, items]) => [el("h3", {}, label), ...items.map(run =>
    el("div", {class: "history-item"}, el("label", {},
      el("input", {type: "checkbox", "data-pick": run.run_id, "data-key": `pick:${run.run_id}`, disabled: run.busy, onchange: event => { if (event.target.checked) historyPicks.add(run.run_id); else historyPicks.delete(run.run_id); sync(); }}),
      el("span", {}, run.question, el("small", {}, run.busy ? "Working · can’t be removed until it stops" : meta(run))))))]) : el("p", {class: "muted"}, "Your history is empty."));
  const trash = removed.length === 0 ? [] : [el("h3", {}, `Removed (${removed.length})`),
    el("div", {class: "history-list"}, ...removed.map(run => el("div", {class: "history-item"},
      el("div", {}, run.question, el("small", {}, [run.removed_at && `Removed ${date(run.removed_at)}`, run.mode !== "live" && modeLabel(run.mode)].filter(Boolean).join(" · "))),
      button("Restore", () => changeHistory("restore", [run.run_id]), "button small", busy, `restore:${run.run_id}`)))),
    purgeArmed ? el("div", {class: "notice red", role: "alert"},
      el("p", {}, el("strong", {}, `Delete ${removed.length} removed run${removed.length === 1 ? "" : "s"} for good?`), ` Their files are erased from this computer and can’t be restored.`),
      el("div", {class: "action-row"}, button("Delete permanently", () => changeHistory("purge", removed.map(run => run.run_id)), "button danger", busy, "history-purge"),
        button("Keep them", () => { purgeArmed = false; renderHistory(); dialog.querySelector('[data-key="history-arm"]')?.focus(); }, "button", false, "history-keep")))
      : button("Delete removed runs permanently…", () => { purgeArmed = true; renderHistory(); dialog.querySelector('[data-key="history-keep"]')?.focus(); }, "button small danger", busy, "history-arm")];
  keepFocus(() => dialog.replaceChildren(
    el("div", {class: "dialog-heading"}, el("span", {class: "eyebrow"}, "Clean up history"), iconButton("close", "Close", () => dialog.close())),
    el("h2", {id: "history-title"}, "Choose runs to remove"),
    el("p", {}, "Removed runs leave your list and wait in a hidden folder in this project (runs/.trash). You can restore them until you delete them for good."),
    el("div", {class: "action-row"}, el("span", {class: "muted"}, "Select:"),
      button("Finished demos & replays", pick(run => kindOf(run) === "practice" && run.status === "complete"), "button small"),
      button("All finished", pick(run => run.status === "complete"), "button small"),
      button("None", pick(() => false), "button small")),
    list,
    el("div", {class: "action-row"}, remove, button("Close", () => dialog.close(), "button")),
    el("p", {class: "muted", role: "status"}, historyNote),
    ...trash));
  sync();
}
async function changeHistory(kind, ids) {
  if (busy || !ids.length) return; busy = true; renderHistory();
  try {
    const result = await api(`/api/history/${kind}`, {run_ids: ids});
    const done = result.removed || result.restored || result.deleted || [];
    const verb = {remove: "Removed", restore: "Restored", purge: "Deleted"}[kind];
    historyNote = [done.length && `${verb} ${done.length} run${done.length === 1 ? "" : "s"}.`,
      ...result.skipped.map(item => `Kept “${state.runs.find(run => run.run_id === item.run_id)?.question || item.run_id}”: ${item.reason}`)].filter(Boolean).join(" ");
    if (kind === "remove" && done.includes(selected)) { dirty = false; showNew(); }
    purgeArmed = false;
    state = await api("/api/state"); renderRuns();
  } catch (error) { historyNote = error.message; }
  finally {
    busy = false; const dialog = $("#history-dialog");
    if (dialog.open) { renderHistory(); if (!dialog.contains(document.activeElement)) dialog.querySelector('[role="status"]')?.previousElementSibling?.querySelector("button:not(:disabled)")?.focus(); }
  }
}
function kindOf(run) { return run.mode === "live" ? "live" : "practice"; }
function runGroup(run) {
  if (run.busy) return "On the track";
  return run.status === "complete" ? "Finished" : "Waiting for you";
}
function renderRuns() {
  if (!state) return;
  const count = kind => state.runs.filter(run => kindOf(run) === kind).length;
  runKind ??= count("live") || !count("practice") ? "live" : "practice";
  const filter = $("#run-filter").value.trim().toLowerCase();
  // A search covers every run, whichever list is showing.
  const runs = state.runs.filter(run => filter ? `${run.question} ${run.run_id}`.toLowerCase().includes(filter) : kindOf(run) === runKind);
  const groups = ["On the track", "Waiting for you", "Finished"].map(name => [name, runs.filter(run => runGroup(run) === name)]).filter(([, items]) => items.length);
  const list = $("#run-list"), top = list.scrollTop;
  keepFocus(() => {
    $("#run-kinds").replaceChildren(...[["live", "Research"], ["practice", "Demos & replays"]].map(([kind, label]) => {
      const node = button(`${label} ${count(kind)}`, () => { runKind = kind; $("#run-filter").value = ""; renderRuns(); }, "", false, `kind:${kind}`);
      node.setAttribute("aria-pressed", String(!filter && runKind === kind)); return node;
    }));
    list.replaceChildren(...(groups.length ? groups.flatMap(([name, items]) => [el("h3", {class: "run-group"}, name), ...items.map(run => {
      const status = run.busy ? (run.job_status === "queued" ? "Queued" : "Working") : run.status === "running" ? "Stopped early" : statusLabels[run.status];
      const node = button("", () => { closeRunsMenu(); chooseRun(run.run_id); }, `run-item${selected === run.run_id ? " selected" : ""}`, false, `run:${run.run_id}`);
      node.setAttribute("aria-label", `${run.question}, ${status}`);
      if (selected === run.run_id) node.setAttribute("aria-current", "page");
      node.append(el("span", {class: "run-title"}, run.question), el("span", {class: "run-meta"},
        el("span", {class: `mini-dot ${run.busy ? "running" : run.status === "running" ? "interrupted" : run.status}`}), [status, run.mode !== "live" && (run.mode === "demo" ? "Demo" : "Replay"), date(run.started_at)].filter(Boolean).join(" · ")));
      return node;
    })]) : [el("p", {class: "muted"}, filter ? "No matching runs." : "Your research will appear here.")]));
  });
  list.scrollTop = top;
}
function closeRunsMenu() {
  $("#sidebar").classList.remove("open"); $("#runs-toggle").setAttribute("aria-expanded", "false");
}
function relayBoard(stages) {
  // Keep this element through panel renders so clicks and polls cannot restart a pass.
  const mode = stages ? "run" : "preview", existing = $("#relay-board");
  if (existing?.dataset.mode === mode) return existing;
  return el("section", {id: "relay-board", class: `relay-board ${mode}`, "data-mode": mode, "aria-label": "Research relay progress"},
    el("div", {class: "relay-scoreboard"},
      el("div", {class: "relay-live", role: "status", "aria-live": "polite", "aria-atomic": "true"},
        el("span", {class: "eyebrow", id: "relay-kicker"}), el("h2", {id: "relay-title"}), el("p", {id: "relay-detail"}), el("p", {id: "relay-lap", class: "relay-lap"})),
      el("div", {class: "relay-progress", role: "progressbar", "aria-label": "Approved research legs", "aria-valuemin": "0", "aria-valuemax": "6"},
        el("strong", {id: "relay-approved"}, "0"), el("span", {}, "/ 6"), el("small", {}, "legs approved"))),
    el("div", {class: "relay-course", id: "relay-course", "data-leg": "0", "aria-hidden": "true"},
      ...[1, 2, 3, 4, 5].map(() => el("span", {class: "relay-zone"})), el("b", {class: "relay-finish"}), stageNames.map(relayRunner)),
    el("ol", {class: "relay-legs", "aria-label": "Research stages"}, ...stageNames.map((name, i) => el("li", {},
      el(stages ? "button" : "div", {class: "relay-leg", ...(stages ? {type: "button", "data-key": `leg:${i}`, onclick: () => selectStage(i)} : {})},
        el("span", {class: "leg-number", "aria-hidden": "true"}), el("span", {class: "leg-name"}, name), el("span", {class: "leg-status"}, captions[i]))))),
    el("p", {class: "relay-event", id: "relay-event"}));
}
// A runner shows its running stride only while it is actually moving along the track.
function relayRunner(name, i) {
  const node = el("div", {class: "relay-runner", "data-runner": String(i)}, runnerFigure(i));
  const moving = on => event => { if (event.target === node && event.propertyName === "left") node.classList.toggle("moving", on); };
  node.addEventListener("transitionrun", moving(true));
  node.addEventListener("transitionend", moving(false));
  node.addEventListener("transitioncancel", moving(false));
  return node;
}
// Opening a page or switching runs places the team without a run across the track.
function paintRunners(next, still) {
  const course = $("#relay-course");
  if (still) course.classList.add("still");
  ResearchRelay.team(next).forEach((member, i) => {
    const node = course.querySelector(`[data-runner="${i}"]`); if (!node) return;
    const before = node.dataset.order === undefined ? member.order : Number(node.dataset.order);
    if (member.order !== before) node.dataset.dir = member.order < before ? "back" : "fore";
    node.dataset.order = String(member.order);
    node.dataset.pose = member.pose;
    node.toggleAttribute("data-baton", member.baton);
    node.style.setProperty("--x", `calc(${member.percent.toFixed(3)}% + ${member.offset}px)`);
  });
  if (still) { void course.offsetWidth; course.classList.remove("still"); }
}
function selectStage(i) {
  if (!navigateAway()) return;
  stageIndex = i; tab = "overview"; artifact = null; editing = dirty = false; artifactTicket++; renderRun();
}
function paintLegs(data, progress) {
  document.querySelectorAll(".relay-leg").forEach((node, i) => {
    const stage = data?.stages[i], status = stage?.status || "queued", number = node.querySelector(".leg-number");
    node.classList.toggle("has-baton", progress.leg === i);
    node.dataset.status = status;
    number.replaceChildren(status === "complete" ? icon("check") : String(i + 1));
    if (!data) return;
    const text = `${statusLabels[status]}${stage.edited ? " · edited" : ""}`, reading = i === stageIndex && tab !== "report";
    node.querySelector(".leg-status").textContent = text;
    node.setAttribute("aria-label", `${i + 1}. ${stageNames[i]}: ${text}${progress.leg === i ? ". Has the baton" : ""}`);
    node.setAttribute("aria-pressed", String(reading));
  });
}
function paintRelay(data) {
  const next = ResearchRelay.describe(data), previous = lastRelay;
  const board = $("#relay-board"), course = $("#relay-course");
  const pass = ResearchRelay.presentation(previous, next, relayMotion.matches).pass;
  const changedRun = previous?.runId !== next.runId;
  board.dataset.phase = next.phase;
  course.dataset.leg = String(next.leg);
  for (const [id, value] of [["relay-title", next.title], ["relay-detail", next.detail], ["relay-lap", next.lap || ""],
    ["relay-approved", String(next.approved)], ["relay-kicker", next.phase === "preview" ? "The research relay" : next.phase === "complete" ? "Relay complete" : `Leg ${next.leg + 1} of 6 · ${next.phase === "review" ? "Exchange zone" : ["failed", "interrupted"].includes(next.phase) ? "Baton held" : next.phase === "queued" ? "Waiting to start" : "On the track"}`]]) {
    const node = $(`#${id}`);
    if (node.textContent !== value) node.textContent = value;
  }
  const progress = board.querySelector(".relay-progress");
  progress.hidden = !data;
  progress.setAttribute("aria-valuenow", String(next.approved));
  progress.setAttribute("aria-valuetext", `${next.approved} of 6 legs approved. ${next.title}. ${next.detail}`);
  paintLegs(data, next);
  const event = $("#relay-event");
  if (pass) event.textContent = pass === "return" ? `Back to ${stageNames[next.leg]} for another look at the evidence.` : pass === "finish" ? "Final handoff approved. A question, carried all the way." : `${stageNames[previous.leg]} to ${stageNames[next.leg]}: baton passed.`;
  else if (changedRun || !previous) event.textContent = "";
  paintRunners(next, changedRun || !previous);
  lastRelay = next;
}
// After an approval, show the pass, then bring the reader to what needs review next.
// Call this once the panel is drawn: a shorter page would stop the scroll early.
function followWork() {
  if (!followHandoff || ["queued", "running"].includes(lastRelay.phase)) return;
  if (lastRelay.phase === "complete") { followHandoff = false; return; }
  const land = () => {
    if (!followHandoff) return;
    followHandoff = false;
    const target = $(".run-error") || $(".stage-panel");
    target?.scrollIntoView({behavior: relayMotion.matches ? "instant" : "smooth", block: "start"});
    // The pressed button is gone, so the next Tab should start from the new work.
    if (document.activeElement === document.body) target?.focus({preventScroll: true});
  };
  const moving = [...document.querySelectorAll(".relay-runner")].flatMap(node => node.getAnimations())
    .find(animation => animation.transitionProperty === "left" && animation.playState === "running");
  if (moving) moving.finished.then(land, () => {}); else land();
}
// Readers who start moving on their own keep control of the page.
for (const type of ["wheel", "touchmove", "pointerdown", "keydown"])
  window.addEventListener(type, () => { followHandoff = false; }, {passive: true});
function renderComposer() {
  if (selected) return;
  const form = el("form", {class: "composer card", id: "research-form", onsubmit: startLive},
    el("div", {}, el("label", {for: "question", class: "question-label"}, "What would you like to understand?"),
      el("textarea", {id: "question", name: "question", placeholder: "For example: How do urban trees affect summer street temperatures?", required: true, minlength: 3, maxlength: 4000, rows: 3})),
    el("div", {class: "form-row"},
      el("div", {}, el("label", {for: "audience"}, "Who is the report for?"),
        el("select", {id: "audience", name: "audience", onchange: event => {
          const other = $("#audience-other"), custom = !event.target.value;
          other.hidden = !custom; other.required = custom; if (custom) other.focus();
        }}, ...AUDIENCES.map(name => el("option", {value: name}, name)), el("option", {value: ""}, "Someone else…")),
        el("input", {id: "audience-other", name: "audience-other", hidden: true, maxlength: 1000, class: "audience-other",
          placeholder: "For example: A nurse who is new to research", "aria-label": "Describe who the report is for"})),
      el("div", {}, el("span", {class: "field-label"}, "How should the relay advance?"), el("label", {class: "check-label"},
        el("input", {type: "checkbox", id: "guided", checked: true}), el("span", {}, "Pause for my review at each stage", el("small", {}, "Recommended while learning. Uncheck to advance automatically."))))),
    el("details", {class: "limits"}, el("summary", {}, "Request limits & usage"),
      el("p", {class: "muted"}, "Live research uses your own accounts and may cost money. These caps apply to this run and include retries."),
      el("div", {class: "limits-grid"}, [["models", "Model requests", 8, 1, 50], ["searches", "Search requests", 5, 1, 20], ["source-target", "Usable source target", 3, 1, 50], ["sources", "Distinct source cap", 8, 1, 50], ["fetches", "Download attempt cap", 8, 1, 200], ["candidates", "Candidate pool cap", 10, 1, 200], ["output-tokens", "Output tokens per reply", 4000, 256, 8000], ["output-ceiling", "Output token ceiling", 8000, 256, 16000]].map(([id, name, value, min, max]) =>
        el("div", {}, el("label", {for: id}, name), el("input", {id, type: "number", value, min, max, required: true})))),
      el("p", {class: "muted"}, "A page that fails to download uses an attempt but doesn’t count toward the source target. Reserve sources are tried within these caps. Too few sources pauses the run, even in automatic mode."),
      el("p", {class: "muted"}, "Output tokens per reply cover three research questions. Evidence and Draft get a third more for each extra question, including follow-ups, up to the ceiling. You pay only for tokens the model writes.")),
    composerControls());
  const practice = el("section", {class: "card practice", "aria-labelledby": "practice-title"},
    el("div", {class: "practice-intro"}, el("h2", {id: "practice-title"}, "Practice laps"), el("p", {}, "The real workflow on made-up sources. No keys and no outside calls.")),
    ...[["architecture", "LangGraph + ICM", "When does a hybrid research workflow help?"], ["urban-trees", "Urban trees & summer heat", "Trace an environmental claim to its evidence."]].map(([fixture, title, description]) =>
      el("div", {class: "demo-card"}, el("h3", {}, title), el("p", {}, description), button("Try demo", () => startDemo(fixture), "button small", busy, `demo:${fixture}`))));
  for (const [i, node] of practice.querySelectorAll(".demo-card .button").entries()) node.setAttribute("aria-label", `Try demo: ${["LangGraph + ICM", "Urban trees & summer heat"][i]}`);
  $("#workspace").replaceChildren(el("div", {class: "start"},
    el("div", {class: "hero"}, el("span", {class: "eyebrow"}, "Curiosity has a running start"), el("h1", {}, "Big questions. ", el("em", {}, "Great handoffs.")),
      el("p", {}, "Take a question to the finish line. Check the evidence at every exchange, and bring home a report you can trace."), el("div", {class: "hero-runner", "data-pose": "run", "data-baton": "", "aria-hidden": "true"}, runnerFigure(2))),
    el("div", {class: "start-grid"}, form, practice),
    el("div", {}, el("div", {class: "section-heading"}, el("h2", {}, "Meet your relay team"), button("How the relay works", openGuide, "button quiet small")), relayBoard())));
  paintRelay(null);
}
// The desktop reads keys from .env. The iPhone app has no .env, so it offers a form instead
// and keeps the keys in the Keychain.
function composerControls() {
  const keys = state?.credentials || {}, ready = keys.hugging_face && keys.serpapi, device = state?.native?.keys;
  const start = button([icon("flag"), "Start research"], null, "button primary", !ready);
  start.id = "start-research"; start.type = "submit";
  return el("div", {class: "composer-controls"},
    el("div", {class: "connections"}, ...[["hugging_face", "Hugging Face"], ["serpapi", "SerpApi"]].map(([id, name]) =>
      el("span", {}, el("i", {class: `status-dot${keys[id] ? "" : " absent"}`}), `${name}: ${keys[id] ? "key loaded" : "not set"}`)),
      el("span", {}, ready ? `Model: ${state.profile.model} · ${state.profile.provider}` : device ? "Add your keys to start live research." : "Add your keys to .env to start live research."),
      device && button(ready ? "Change keys" : "Add keys", openKeys, "button small", false, "keys")),
    start);
}
function openKeys() {
  const dialog = $("#keys-dialog"), keys = state?.credentials || {};
  const field = (id, name, hint) => el("div", {}, el("label", {for: `key-${id}`}, name),
    el("input", {id: `key-${id}`, type: "password", maxlength: 512, autocomplete: "off", autocapitalize: "off", autocorrect: "off", spellcheck: "false",
      placeholder: keys[id] ? "Saved" : hint}),
    keys[id] && el("label", {class: "check-label"}, el("input", {type: "checkbox", id: `remove-${id}`}), el("span", {}, "Remove the saved key", el("small", {}, "Or type a new key above to replace it."))));
  const form = el("form", {onsubmit: async event => {
    event.preventDefault();
    const payload = {};
    for (const id of ["hugging_face", "serpapi"]) {
      const value = $(`#key-${id}`).value.trim();
      if (value) payload[id] = value; else if ($(`#remove-${id}`)?.checked) payload[id] = "";
    }
    if (!Object.keys(payload).length) { dialog.close(); return; }
    try {
      state.credentials = (await api("/api/native/keys", payload)).credentials;
      dialog.close(); $(".composer-controls")?.replaceWith(composerControls());
      toast(Object.values(payload).some(Boolean) ? "Saved in this iPhone’s Keychain." : "Removed from this iPhone’s Keychain.");
    } catch (error) { toast(error.message, true); }
  }},
    el("div", {class: "dialog-heading"}, el("span", {class: "eyebrow"}, "Live research"), iconButton("close", "Close", () => dialog.close())),
    el("h2", {id: "keys-title"}, "Your API keys"),
    el("p", {}, "Keys stay in this iPhone’s Keychain. The app sends them only to Hugging Face and SerpApi, and only for live research."),
    el("div", {class: "limits-grid"}, field("hugging_face", "Hugging Face token", "hf_…"), field("serpapi", "SerpApi key", "Your SerpApi key")),
    el("p", {class: "muted"}, "Live research uses your own accounts and may cost money."),
    el("div", {class: "action-row"}, button("Cancel", () => dialog.close(), "button"), el("button", {type: "submit", class: "button primary"}, "Save keys")));
  // Typed keys leave the page when the dialog closes, however it closes.
  dialog.addEventListener("close", () => dialog.replaceChildren(), {once: true});
  dialog.replaceChildren(form); dialog.showModal();
}
async function startLive(event) {
  event.preventDefault(); if (busy) return;
  const values = {mode: "live", question: $("#question").value, audience: $("#audience").value || $("#audience-other").value.trim(),
    guided: $("#guided").checked, max_model_calls: Number($("#models").value), max_search_calls: Number($("#searches").value), max_sources: Number($("#sources").value), max_output_tokens: Number($("#output-tokens").value), output_token_ceiling: Number($("#output-ceiling").value), target_sources: Number($("#source-target").value), max_fetch_calls: Number($("#fetches").value), candidate_pool: Number($("#candidates").value)};
  await createRun(values);
}
async function startDemo(fixture) {
  if (busy) return;
  await createRun({mode: "demo", fixture, guided: $("#guided")?.checked ?? true});
}
async function createRun(values) {
  busy = true;
  const start = $("#start-research"); if (start) { start.disabled = true; start.replaceChildren(el("span", {class: "status-spinner"}), "Creating research…"); }
  // A single request ID survives a lost response. A retry cannot create a duplicate run.
  const pendingKey = JSON.stringify(values);
  let pending; try { pending = JSON.parse(sessionStorage.getItem("research-pending")); } catch { /* empty storage */ }
  if (!pending || pending.key !== pendingKey) pending = {key: pendingKey, id: crypto.randomUUID()};
  sessionStorage.setItem("research-pending", JSON.stringify(pending));
  try {
    const result = await api("/api/runs", {...values, request_id: pending.id});
    sessionStorage.removeItem("research-pending"); activeJob = result.job.id; runKind = kindOf(values);
    await chooseRun(result.run_id); await refresh();
    toast(values.mode === "demo" ? "Scripted demo started. No external API calls." : "Research started. Progress is saved at each stage.");
  } catch (error) { toast(error.message, true); if (start) { start.disabled = false; start.replaceChildren(icon("flag"), "Start research"); } }
  finally { busy = false; if (current) renderRun(); }
}
function renderRun() {
  if (current) keepFocus(drawRun);
}
function drawRun() {
  const data = current, manifest = data.manifest, stage = data.stages[stageIndex];
  const runningJob = data.jobs.find(job => ["queued", "running"].includes(job.status));
  const failedJob = data.jobs.at(-1)?.status === "failed" ? data.jobs.at(-1) : null;
  const status = runningJob ? "running" : manifest.status;
  const noScope = !manifest.reviews.some(review => review.stage === "01_scope");
  // Redraw everything around a track that is already on the page, never the track itself:
  // taking it out mid-animation and putting it back left Safari with blank areas or a blank window.
  const page = $("#workspace > .run"), kept = $("#relay-board");
  const keep = !!page && kept?.parentNode === page && kept.dataset.mode === "run";
  const spot = keep ? document.createComment("relay") : relayBoard(data.stages);
  const root = el("div", {class: "run"},
    el("header", {class: "run-heading"}, el("h1", {}, data.question),
      data.report_available && button([icon("report"), "Read report"], () => openReport(), `button${manifest.status === "complete" && tab !== "report" ? " primary" : ""}`, false, "read-report"),
      el("div", {class: "pills"},
        el("span", {class: `pill ${toneFor(status)}`}, runningJob ? el("span", {class: "status-spinner"}) : icon({complete: "check", failed: "alert", awaiting_review: "flag"}[status] || "clock"),
          runningJob ? runningJob.status === "queued" ? "Queued" : "Working…" : manifest.status === "running" ? "Stopped early" : statusLabels[manifest.status]),
        pill(modeLabel(manifest.mode)), pill(data.guided ? "Guided review" : "Automatic"),
        manifest.acquisition_round > 0 && pill("Source recovery", "blue"),
        (manifest.semantic_round > 0 || !data.guardrails && manifest.round > 0) && pill("Evidence follow-up", "blue"))),
    manifest.mode !== "live" && el("div", {class: "notice"}, manifest.mode === "demo" ? "Scripted offline demo. Its sources are made up and its model responses are fixed, so it shows the workflow, not fresh research." : "Saved replay. Responses and reviewed edits are reproduced from this run’s saved records, with no live API calls."),
    !data.guardrails && manifest.mode !== "replay" && el("div", {class: "notice amber"},
      el("p", {}, "This run uses its original runtime so its checkpoints and replay still work. Create a guarded copy to use reserve sources, bounded downloads, and the coverage gate. The copy inherits the approved Scope and saved responses; this run stays intact."),
      button("Create guarded copy", () => confirmRerun(null, "guarded_copy"), "button small", busy || !!runningJob || noScope)),
    data.guardrails && manifest.report_format !== "structured-v1" && manifest.mode !== "replay" && el("div", {class: "notice"},
      el("p", {}, "This run keeps its original report generator. New runs use structured reports with source traceability. Create a copy to use the new generator with this approved Scope; later stages may need new model responses."),
      button("Create automated copy", () => confirmRerun(null, "guarded_copy"), "button small", busy || !!runningJob || noScope)),
    (manifest.error || (failedJob && !runningJob && manifest.status !== "complete")) && el("div", {class: "notice red run-error", role: "alert", tabindex: "-1"}, data.diagnostic?.message || manifest.error || failedJob.error),
    spot,
    el("div", {class: "run-layout"},
      el("section", {class: "card stage-panel", "aria-label": "Stage detail", tabindex: "-1"},
        el("div", {class: "panel-heading"}, el("div", {}, el("span", {class: "eyebrow"}, tab === "report" ? "Final export" : `Stage ${stageIndex + 1} · ${stage.label} · ${stage.kind}`),
          el("h2", {}, tab === "report" ? "Research report" : stage.caption), el("p", {}, tab === "report" ? "Citations link findings to approved evidence and extracted sources." : stage.description)),
          pill(tab === "report" ? markdownView === "source" ? "Markdown source" : artifact?.revision && reportVersion === "revised" ? "Editorial revision" : "Rendered report" : statusLabels[stage.status], toneFor(stage.status))),
        tabs(data),
        el("div", {class: "panel-body", id: "panel-body", role: "tabpanel", "aria-labelledby": `tab-${tab}`}), controls(data, runningJob)),
      rail(data)));
  if (keep) {
    const parts = [...root.childNodes], at = parts.indexOf(spot);
    for (const node of [...page.childNodes]) if (node !== kept) node.remove();
    kept.before(...parts.slice(0, at)); kept.after(...parts.slice(at + 1));
  } else $("#workspace").replaceChildren(root);
  paintRelay(data);
  renderPanel();
  followWork();
}
function tabs(data) {
  const names = ["overview", "artifacts", ...(data.report_available ? ["report"] : [])];
  return el("div", {class: "tabs", role: "tablist", "aria-label": "Stage views", onkeydown: event => {
    const step = {ArrowRight: 1, ArrowLeft: -1}[event.key];
    if (!step) return;
    event.preventDefault(); const name = names.at((names.indexOf(tab) + step) % names.length);
    changeTab(name); $(`#tab-${tab}`)?.focus({preventScroll: true});
  }}, ...names.map(name => el("button", {type: "button", role: "tab", id: `tab-${name}`, class: "tab", "data-key": `tab:${name}`, "aria-controls": "panel-body",
    "aria-selected": String(tab === name), tabindex: tab === name ? "0" : "-1", onclick: () => changeTab(name)}, name[0].toUpperCase() + name.slice(1))));
}
function changeTab(name) {
  if (!navigateAway()) return;
  editing = dirty = false; tab = name;
  if (name === "report") return openReport();
  renderRun();
}
// Long handoffs need their save button in reach, and nothing else to approve by mistake.
function editControls() {
  return el("div", {class: "review-controls"},
    el("p", {id: "save-error", class: "notice red hidden", role: "alert"}),
    el("p", {}, "Saving checks this handoff before writing it. Approving it records the edit and gives it to the next stage.", !formEditor && " Keep record IDs and source segment markers intact."),
    el("div", {class: "action-row"}, button("Validate & save", saveArtifact, "button primary"),
      button("Cancel edit", () => { if (!navigateAway()) return; editing = dirty = false; formEditor = null; renderRun(); }, "button"),
      formEditor && button("Edit as JSON", () => { if (!navigateAway()) return; dirty = false; formEditor = null; renderRun(); $("#artifact-editor").focus(); }, "button quiet push")));
}
function controls(data, runningJob) {
  if (editing && artifact) return editControls();
  const manifest = data.manifest, stage = data.stages[stageIndex];
  const row = el("div", {class: "action-row"}); let message;
  if (runningJob) {
    message = runningJob.status === "queued" ? "This run is queued behind another local task. Progress will appear automatically." : "A stage is working. Artifacts and request counters update as they are saved.";
    if (!data.guided) row.append(button("Pause after current stage", () => runAction("pause"), "button", busy));
  } else if (manifest.status === "awaiting_review") {
    const lowCoverage = manifest.pending_stage === "03_read" && (data.guardrails ? !data.summary.coverage?.sufficient : data.source_counts.usable < data.source_counts.target);
    if (lowCoverage) {
      message = "Source coverage needs a decision before Evidence can run. A usable source count is a baseline; inspect relevance and independence too.";
      if (!data.guardrails) row.append(button("Create guarded copy", () => confirmRerun(null, "guarded_copy"), "button primary", busy));
      else {
        row.append(button("Find replacement sources", () => runAction("approve", null, {coverage_decision: "find_more"}), "button primary", busy || dirty || !data.can_find_more));
        row.append(button("Add PDF or Markdown", chooseDocument, "button", busy || dirty));
        row.append(button("Continue with limited coverage", acceptLimited, "button", busy || dirty || data.source_counts.readable === 0));
      }
    } else {
    message = `Review ${stageLabel(manifest.pending_stage)} before continuing. Approval validates and snapshots the saved handoff.`;
    const invalidEvidence = manifest.pending_stage === "04_evidence" && data.evidence_validation?.issues.length;
    if (data.can_follow_up) message = "Review Evidence before continuing. Approving goes on to Draft. Suggested searches run only if you choose Search again first.";
    if (invalidEvidence) {
      message = "Evidence has citation errors. Compare each quote with its source, then correct or remove the records that aren’t supported. Checking uses saved text and makes no model calls.";
      row.append(button("Edit evidence handoff", () => loadArtifact("04_evidence/evidence.json", true), "button primary", busy || dirty));
    }
    // The key names the stage, so a redraw cannot move focus onto the next stage's approval.
    const approval = button(stageIndex === data.stages.findIndex(s => s.id === manifest.pending_stage) ? (stageIndex === 5 ? "Approve & finish" : "Approve & pass baton") : `Review ${stageLabel(manifest.pending_stage)}`, () => {
      if (stage.id !== manifest.pending_stage) { if (!navigateAway()) return; stageIndex = data.stages.findIndex(s => s.id === manifest.pending_stage); tab = "overview"; artifact = null; editing = dirty = false; renderRun(); }
      else runAction("approve");
    }, invalidEvidence ? "button" : "button primary", busy || dirty || !!invalidEvidence, `approve:${manifest.pending_stage}:${manifest.round}:${manifest.acquisition_round}`);
    row.append(approval);
    const handoff = data.stages.find(item => item.id === manifest.pending_stage).handoffs.find(path => data.editable.includes(path));
    if (handoff && !invalidEvidence && stage.id === manifest.pending_stage && !editing) row.append(button("Edit handoff", () => loadArtifact(handoff, true), "button", busy || dirty));
    if (data.can_follow_up && !invalidEvidence && stage.id === manifest.pending_stage && !editing) row.append(button("Search again first", () => runAction("approve", null, {follow_up: true}), "button", busy || dirty));
    if (manifest.pending_stage === "03_read" && data.guardrails) {
      row.append(button("Find more sources", () => runAction("approve", null, {coverage_decision: "find_more"}), "button small", busy || dirty || !data.can_find_more));
      row.append(button("Add PDF or Markdown", chooseDocument, "button small", busy || dirty));
    }
    }
  } else if (["failed", "running"].includes(manifest.status)) {
    message = "The last execution stopped. Inspect the error and request limits before retrying; a live retry may use paid requests.";
    if (data.can_reopen_evidence) {
      message = "Evidence generation was saved, but review failed. Reopen the existing handoff to correct excerpts or remove unsupported items. Reopening makes no model or search calls and does not approve the evidence.";
      row.append(button("Reopen Evidence review", () => runAction("reopen_evidence"), "button primary", busy));
    } else if (data.diagnostic?.kind === "output_token_limit") row.append(button("Adjust limits & rerun", () => confirmRerun(data.stages.find(s => s.id === manifest.pending_stage)), "button primary", busy));
    else row.append(button("Retry execution", () => runAction("retry"), "button primary", busy));
  } else {
    message = "All six handoffs are approved. Compare the report with its evidence and audit, or reproduce it from saved responses.";
    row.append(button("Replay saved responses", () => runAction("replay"), "button", busy));
  }
  if (!runningJob && stage.status !== "queued" && manifest.mode !== "replay") row.append(button(`Rerun ${stage.label}`, () => confirmRerun(stage), "button quiet push", busy || dirty));
  return el("div", {class: `review-controls${manifest.status === "complete" ? " settled" : ""}`}, el("p", {}, message), row);
}
function reviewChange(review) {
  const {before_hashes: before, after_hashes: after} = review;
  const changed = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(path => before[path] !== after[path]);
  if (!changed.length) return "";
  if (changed.every(path => before[path] && current.follow_up_skips[after[path]] === before[path])) return " · follow-up skipped";
  return changed.every(path => path === "03_read/coverage.json") ? " · coverage decision saved" : " · edited";
}
function meter(label, used, limit, note = "", countsUp = false) {
  const full = !countsUp && used >= limit, bar = el("i");
  bar.style.setProperty("--fill", `${Math.min(100, limit ? used / limit * 100 : 0)}%`);
  return el("div", {}, el("div", {class: "score-line"}, el("span", {}, label), el("strong", {}, countsUp ? `${used} · target ${limit}` : `${used} of ${limit}`)),
    el("div", {class: `meter${full || countsUp && used < limit ? " full" : ""}`, "aria-hidden": "true"}, bar),
    (note || full) && el("p", {class: "score-note"}, note || "Limit reached"));
}
function scoreboard(data) {
  const {manifest, source_counts: counts} = data, {usage, settings: {limits}} = manifest, records = data.summary.evidence?.items?.length;
  const line = (label, value, note) => el("div", {}, el("div", {class: "score-line"}, el("span", {}, label), el("strong", {}, value)), note && el("p", {class: "score-note"}, note));
  const sources = [counts.selected && `${counts.selected} selected`, counts.unavailable && `${counts.unavailable} unavailable`, counts.short && `${counts.short} with little text`, counts.off_topic && `${counts.off_topic} not matching their titles`].filter(Boolean).join(" · ");
  return el("section", {class: "card", "aria-labelledby": "scoreboard-title"}, el("h2", {id: "scoreboard-title"}, "Scoreboard"),
    el("div", {class: "score"},
      meter("Usable sources", counts.usable, counts.target, sources || "Counted after Read", true),
      line("Evidence records", records ?? "None yet", data.evidence_validation && quoteSummary(data.evidence_validation))),
    el("h3", {}, manifest.mode === "live" ? "Requests used" : "Requests"),
    el("div", {class: "score"}, ...(manifest.mode === "live" ? [
      meter("Model", usage.model_requests, limits.model_requests), meter("Search", usage.search_requests, limits.search_requests),
      data.guardrails ? meter("Downloads", usage.fetch_requests, limits.fetch_requests) : line("Downloads", usage.fetch_requests)]
      : manifest.mode === "replay" ? [line("Saved responses reused", usage.cache_hits, "No live calls")] : [line("Scripted responses", usage.model_requests, "No paid calls")]),
      replyBudget(data.output_budget, line)));
}
function replyBudget(budget, line) {
  if (!budget) return null;
  const grown = budget.stages["05_draft"];
  return grown > budget.base
    ? line("Reply budget", `${grown.toLocaleString()} tokens`, `Evidence and Draft, for ${budget.questions} research questions. Other stages: ${budget.base.toLocaleString()}.`)
    : line("Reply budget", `${budget.base.toLocaleString()} tokens`, budget.scaled ? `Per model reply. Grows past ${budget.base_questions} research questions, up to ${budget.ceiling.toLocaleString()}.` : "Per model reply, at every stage.");
}
function rail(data) {
  const {manifest} = data, reviews = [...manifest.reviews].reverse(), usage = data.step_usage;
  const spent = step => step && usageText(step) && el("small", {class: "activity-usage"}, usageText(step));
  const stepOf = ({generation, round, stage}) => usage?.steps.find(step => step.generation === generation && step.round === round && step.stage === stage);
  const events = reviews.map(review => el("div", {class: "activity-item"},
    el("strong", {}, `${stageLabel(review.stage)} ${review.inherited_from ? "inherited" : "approved"}${reviewChange(review)}`),
    el("small", {}, `${date(review.approved_at)} · ${time(review.approved_at)}${review.round ? ` · round ${review.round + 1}` : ""}`),
    !review.inherited_from && spent(stepOf(review))));
  // Work not approved yet: the stage waiting for review, one that stopped, or one a rerun replaced.
  const steps = usage?.steps || [], latest = steps.at(-1);
  const open = steps.filter(step => !step.approved && usageText(step)).reverse().map(step => el("div", {class: "activity-item open"},
    el("strong", {}, `${stageLabel(step.stage)} · ${step !== latest ? (step.generation < manifest.generation ? "replaced by a rerun" : "not approved")
      : manifest.status === "awaiting_review" ? "ready for your review" : manifest.status === "failed" ? "stopped with an error" : "in progress"}`),
    spent(step)));
  events.unshift(...open);
  const total = usage?.total, searchCost = total?.search_price && total.searches * total.search_price;
  const spentSoFar = total && el("div", {class: "activity-total"},
    el("strong", {}, "Used so far"),
    el("p", {}, usageText({...total, retries: 0, unpriced: total.unpriced}) || "Nothing yet"),
    el("p", {class: "score-note"}, `Model cost is what Hugging Face reported${total.unpriced ? `; ${plural(total.unpriced, "call")} had no price` : ""}. ${searchCost
      ? `Searches add about ${money(searchCost)} at ${money(total.search_price)} each.` : "Searches are billed by your SerpApi plan and aren’t included."}`));
  const created = el("div", {class: "activity-item"}, el("strong", {}, "Research created"), el("small", {}, `${date(manifest.started_at)} · ${time(manifest.started_at)}`));
  const fact = (name, ...value) => [el("dt", {}, name), el("dd", {}, ...value)];
  return el("aside", {class: "rail", "aria-label": "Run activity"}, scoreboard(data),
    el("section", {class: "card", "aria-labelledby": "activity-title"}, el("h2", {id: "activity-title"}, "Review activity"), spentSoFar,
      el("div", {}, ...events.slice(0, 5), events.length <= 5 && created),
      events.length > 5 && disclosure("activity", `${events.length - 5} earlier approval${events.length === 6 ? "" : "s"}`, ...events.slice(5), created)),
    el("section", {class: "card"}, disclosure("run-details", "Run details",
      el("dl", {class: "run-info"},
        fact("Run ID", el("span", {class: "mono"}, data.run_id)), manifest.derived_from && fact("Copied from", el("span", {class: "mono"}, manifest.derived_from), ". Scope approval inherited; saved responses reused where inputs match."),
        fact("Audience", data.brief.audience), fact("Model", manifest.settings.model, el("br"), `Provider: ${manifest.settings.provider}`),
        fact("Reply length", data.output_budget?.summary || `${manifest.settings.limits.max_output_tokens.toLocaleString()} output tokens per model reply`),
        fact("Usage", `${manifest.usage.external_requests} external requests · ${manifest.usage.fetch_requests} downloads`, el("br"), `${manifest.usage.prompt_tokens.toLocaleString()} input and ${manifest.usage.completion_tokens.toLocaleString()} output tokens`,
          usage && usage.total.unpriced < usage.total.model_calls && [el("br"), `${money(usage.total.cost)} in model calls, as reported by Hugging Face`]),
        fact("Generation", manifest.generation),
        fact("Runtime", [data.guardrails ? "Source guardrails" : "Legacy runtime", manifest.report_format === "structured-v1" && "structured report"].filter(Boolean).join(", ")),
        fact("Return laps", data.guardrails ? "One source-recovery round and one evidence follow-up, within shared limits" : "At most one follow-up discovery round")),
      el("div", {class: "action-row"}, button("Inspect run manifest", () => loadArtifact("manifest.json"), "button small"),
        button("Remove from history…", () => openHistory(data.run_id), "button small danger", busy || data.jobs.some(job => ["queued", "running"].includes(job.status)))))));
}
function renderPanel() {
  const panel = $("#panel-body"); if (!panel || !current) return;
  if (tab === "artifacts" || tab === "report") return renderArtifact(panel);
  const stage = current.stages[stageIndex], summary = current.summary, thread = following();
  const contents = [];
  if (stageIndex > 0 && stage.status !== "queued") contents.push(threadPanel());
  const opening = contents.filter(Boolean).length;
  if (stage.status === "failed") {
    contents.push(el("div", {class: "notice red"}, el("strong", {}, current.can_reopen_evidence ? "Evidence is saved; its review needs corrections." : "This stage stopped before completing its handoff."),
      el("p", {}, current.diagnostic?.message || current.manifest.error || "Inspect the saved attempt and retry when the cause is resolved.")));
    if (current.diagnostic?.attempts) contents.push(...current.diagnostic.attempts.map(attempt => el("article", {class: "source-card"},
      el("h3", {}, `Attempt ${attempt.attempt + 1}: ${attempt.completion_tokens.toLocaleString()} / ${attempt.max_tokens.toLocaleString()} output tokens`),
      el("p", {}, attempt.parse_error || attempt.note), button("Inspect saved response", () => loadArtifact(attempt.path), "button small"))));
  }
  if (stage.status === "queued") {
    contents.push(el("div", {class: "empty"}, icon("clock"), el("h3", {}, "Waiting for the baton"),
      el("p", {}, `${stage.label} starts after the previous handoff is approved. Its output will appear here.`)));
  } else if (stageIndex === 0 && summary.plan?.subquestions) {
    contents.push(el("h3", {}, "Research subquestions"), el("ol", {}, summary.plan.subquestions.map(text => el("li", {}, text))),
      el("h3", {}, "Planned search queries"), ...summary.plan.queries.map(text => el("p", {class: "query"}, text)),
      el("h3", {}, "Source selection criteria"), el("ul", {}, summary.plan.selection_criteria.map(text => el("li", {}, text))));
    const available = Math.max(0, current.search_budget.limit - current.search_budget.used);
    if (stage.status === "review" && summary.plan.queries.length > available) contents.push(el("div", {class: "notice amber"},
      `This plan has ${summary.plan.queries.length} queries and ${available} searches remaining. Reduce the query list before approval or use Rerun Scope to adjust the search cap.`));
  } else if ([1, 2].includes(stageIndex)) {
    const inventory = stageIndex === 1 ? summary.inventory : summary.sources;
    if (inventory?.sources) {
      if (stageIndex === 2 && current.guardrails && summary.coverage) {
        const coverage = summary.coverage;
        contents.push(el("div", {class: `notice ${coverage.sufficient ? "" : coverage.usable_sources ? "amber" : "red"}`},
          el("strong", {}, `${coverage.usable_sources} usable sources · goal ${coverage.target_sources}`),
          el("p", {}, `From ${plural(coverage.distinct_origins ?? coverage.independent_origins, "different website")} · ${current.source_counts.unavailable} couldn’t be read · ${plural(current.source_counts.reserves, "reserve")} left. These counts don’t show whether a source is relevant or accurate.`),
          ...coverage.issues.map(issue => el("p", {}, plain(issue))),
          coverage.decision === "continue_limited" && el("p", {}, `Limited coverage accepted: ${coverage.reason}`)));
      }
      if (inventory.notes?.length) {
        const budget = current.search_budget;
        const notes = inventory.notes.map(note => note.includes("Search request limit") ?
          `Saved discovery note: some queries were omitted by this run’s search cap. ${budget.omitted_queries.length ? `${budget.omitted_queries.length} of ${budget.planned_queries.length} planned initial queries were skipped. ` : ""}This run has used ${budget.used} of ${budget.limit} allowed search requests. These are local run limits; your SerpApi account quota is separate. Viewing this note makes no new searches. Raise the cap and rerun Discover to revisit omitted queries.` : plain(note));
        contents.push(el("div", {class: "notice amber"}, ...notes.map(note => el("p", {}, note))));
      }
      // Newer runs do not count these sources, and the coverage issues above name each one.
      if (stageIndex === 2 && current.source_counts.short && current.manifest.schema_version < 4) contents.push(el("div", {class: "notice amber"},
        el("strong", {}, `${current.source_counts.short} of ${current.source_counts.usable} usable sources ${current.source_counts.short === 1 ? "has" : "have"} very little text`),
        el("p", {}, "A cookie banner, login wall, or catalogue page still counts as usable. Check the marked sources below before you approve.")));
      // Newer runs read the whole selected list and use reserves only to fill in. Older ones stop
      // once coverage is met, so there order decides what gets read. New choices go first.
      const line = new Map(inventory.sources.filter(source => source.status === "discovered").map((source, i) => [source.id, i + 1]));
      const target = current.manifest.settings.limits.target_sources;
      if (stageIndex === 1 && canSwap()) contents.push(el("p", {class: "muted"}, usesPicks()
        ? (line.size < inventory.sources.length
          ? "Sources already read stay. Read tries any new source on this list, then the reserves in order until the follow-up has enough. Use this source makes a reserve your pick: it’s read, Evidence must quote it, and the report must cite it."
          : `Read tries every source on this list, and uses the reserves only to replace one that fails until ${target} sources have usable text. Use this source makes a reserve your pick: it’s read along with the others, Evidence must quote it, and the report must cite it. Move to reserves takes a source off the list.`)
        : line.size < inventory.sources.length
          ? "Sources already read stay. Read then tries the new sources in this order, then the reserves, until the follow-up has enough. Use this source puts a reserve ahead of the other new sources; Move to reserves sends one to the back of the line."
          : `Read goes down this list, then the reserves, and stops once ${target} sources have usable text. Use this source puts a reserve at the top so it’s read first; Move to reserves sends one to the back of the line.`));
      if (thread) contents.push(el("p", {class: "notice"}, followTag(thread), ` Showing the sources found for ${thread}. `, button("Show everything", () => { threadFilter = null; renderRun(); }, "button small")));
      contents.push(...inventory.sources.filter(source => !thread || foundFor(source).includes(thread)).map(source => el("article", {class: "source-card"}, el("div", {class: "pills"}, pill(sourceLabel(source), ["failed", "unavailable"].includes(source.status) ? "red" : ["read", "partial"].includes(source.status) ? "teal" : "amber"),
        source.reviewer_pick && pill("Your pick", "blue"), ...foundFor(source).map(id => followTag(id, "Found for ")),
        stageIndex === 1 && canSwap() && line.has(source.id) && pill(`Read order ${line.get(source.id)}`),
        stageIndex === 2 && current.source_text[source.id]?.short && pill(current.source_text[source.id].usable ? "Very little text" : "Very little text · not counted", "amber"),
        stageIndex === 2 && current.source_text[source.id]?.off_topic && pill("Doesn’t match its title · not counted", "amber"), el("span", {class: "muted mono"}, source.id)),
        el("h3", {}, source.title), externalLink(source.location, source.location),
        stageIndex === 1 && snippet(source), source.note && el("p", {class: "muted"}, source.status === "partial" && source.total_segments
          ? `Evidence gets ${source.selected_segments} of ${source.total_segments} passages from this page: the ones that share the most words with your question. The rest were left out to stay within the model’s length limit.`
          : plain(source.note)),
        stageIndex === 1 && canSwap() && source.status === "discovered" && button("Move to reserves", () => moveSource(source.id, false), "button small", busy || dirty || inventory.sources.length < 2, `reserve:${source.id}`),
        stageIndex === 2 && extractedText(current.source_text[source.id]),
        stageIndex === 2 && current.files.some(file => file.path === `03_read/texts/${source.id}.md`) && button("Inspect extracted text", () => {
          const file = current.files.find(file => file.path.startsWith("03_read/texts/") && file.path.includes(source.id));
          if (file) loadArtifact(file.path); else toast("No extracted text is available for this source.");
        }, "button small", false, `text:${source.id}`))));
      if (stageIndex === 2 && inventory.sources.some(source => source.status === "partial")) contents.push(el("p", {class: "muted"},
        `Read chose the passages that share the most words with your question, so it can miss one that says the same thing in other words. Open a source’s text to see what was left out${canPin() ? " and add it" : ""}.`));
      if (stageIndex === 1) {
        contents.push(el("div", {class: "notice"}, "A search preview is the search engine’s short summary. It isn’t evidence: quotes come only from the full page, after Read downloads it."));
        const full = inventory.sources.length >= current.manifest.settings.limits.sources;
        if (inventory.candidates?.length) contents.push(el("h3", {}, plural(inventory.candidates.length, "reserve")), el("p", {class: "muted"}, `${usesPicks() ? "If a chosen source can’t be read, Read swaps in the next reserve," : "If too few chosen sources can be read, Read tries these next,"} as long as downloads remain. Reserves are ranked by how many words they share with your question, with a small boost for school and government sites. The ranking doesn’t judge quality.${canSwap() && full ? ` All ${inventory.sources.length} source slots are in use, so move a selected source to the reserves first.` : ""}`),
          ...inventory.candidates.map((source, i) => [source, i]).filter(([source]) => !thread || foundFor(source).includes(thread)).map(([source, i]) => el("article", {class: "source-card"}, el("div", {class: "pills"}, pill(`Reserve ${i + 1}`), ...foundFor(source).map(id => followTag(id, "Found for ")), el("span", {class: "muted mono"}, source.id)),
            el("h3", {}, source.title), externalLink(source.location, source.location), snippet(source), el("p", {class: "muted"}, plain(source.rank_reason)),
            canSwap() && button("Use this source", () => moveSource(source.id, true), "button small", busy || dirty || full, `use:${source.id}`))));
      }
      if (inventory.replacements?.length) contents.push(el("h3", {}, "Replacement history"), el("ul", {}, inventory.replacements.map(change => el("li", {}, `${change.source_id || "Coverage"} → ${change.replacement_id}: ${change.reason}`))));
    }
  } else if (stageIndex === 3 && summary.evidence?.items) {
    const validation = current.evidence_validation;
    const reviewed = current.reviewed_evidence;
    if (reviewed) contents.push(el("div", {class: "notice amber"},
      el("strong", {}, reviewed.count && reviewed.retained < reviewed.count ? "This pass changed earlier approved Evidence" : "Earlier reviewed Evidence is available"),
      reviewed.count && el("p", {}, `${reviewed.retained} of ${reviewed.count} previously approved records are unchanged in this candidate set. A follow-up generates new candidates; the original approval remains saved.`),
      el("p", {}, "Compare the earlier approval before accepting revised claims. Restoring it archives the current candidates and keeps newly read sources available for review. No model or search call is needed."),
      ...reviewed.issues.map(issue => el("p", {}, issue)),
      button("Inspect approved Evidence", () => loadArtifact(reviewed.path), "button small", busy || dirty),
      reviewed.can_restore && reviewed.retained < reviewed.count && button("Restore approved records", confirmRestoreEvidence, "button small", busy || dirty)));
    if (validation) contents.push(el("div", {class: `notice ${validation.issues.length ? "red" : ""}`},
      el("strong", {}, quoteSummary(validation)),
      el("p", {}, `This only checks that the quoted words appear in the cited passage.${current.manifest.report_format === "structured-v1" ? " The program copies each quote from the source, so it matches even when the model chose the wrong passage." : ""} Read each claim against its quote before approving.`),
      ...validation.issues.map(issue => el("p", {}, issue))));
    const suggested = summary.evidence.followup_queries;
    if (suggested.length) contents.push(el("div", {class: "notice amber"},
      el("strong", {}, "Suggested follow-up searches"), el("ul", {class: "suggested"}, suggested.map((query, i) => el("li", {}, followTag(`F${followUps().length + i + 1}`), " ", query))),
      current.manifest.schema_version >= 6 && el("p", {}, "If you search again, each becomes a follow-up question with the mark shown. The mark then follows it to the sources found for it, the quotes that answer it, and the report."),
      current.manifest.pending_stage === "04_evidence" && el("p", {}, current.can_follow_up ? "Approving goes on to Draft and lists these as open questions. Search again first saves this Evidence, then returns to Discover once to run them. That uses more requests."
        : "The follow-up round or a source or request limit is used up, so these can’t run. Approving goes on to Draft and lists them as open questions.")));
    // Schema 8: picks set aside because nothing in their saved text bears on the question.
    const released = summary.evidence.released_picks || [];
    if (released.length) contents.push(el("div", {class: "notice amber"},
      el("strong", {}, released.length === 1 ? "One of your picks is set aside" : `${released.length} of your picks are set aside`),
      el("ul", {}, released.map(item => el("li", {}, el("strong", {}, sourceName(item.source_id)), ` · ${item.by === "model" ? "the model found nothing usable in it" : "set aside by you"}: ${item.reason}`))),
      current.manifest.pending_stage === "04_evidence" && el("p", {}, "Approving accepts this: the report won’t have to cite these picks, and the reasons are listed with its limitations. To keep one, edit the evidence handoff, untick it, and add a quote from it.")));
    if (thread) contents.push(el("p", {class: "notice"}, followTag(thread), ` Showing the quotes that answer ${thread}. `, button("Show everything", () => { threadFilter = null; renderRun(); }, "button small")));
    contents.push(...summary.evidence.items.filter(item => !thread || item.answers?.includes(thread)).map(item => {
      const check = validation?.items.find(record => record.id === item.id);
      return el("article", {class: "evidence-card", id: item.id},
        el("div", {class: "pills"}, pill(item.id, check?.valid === false ? "red" : "teal"), pill(item.kind), ...(item.answers || []).map(id => followTag(id, "Answers ")), sourceOf(item.source_id)?.reviewer_pick && pill("Your pick", "blue"), check && pill(check.valid ? "Quote found in source · claim not checked" : "Citation correction required", check.valid ? "" : "red")),
        // Schema 9: what the quote shows, in plain English. Older records show the ID alone.
        item.title && el("div", {class: "evidence-title"}, el("span", {class: "part-label"}, "Title · a summary, not a quote"), el("h3", {}, item.title)),
        el("div", {class: "claim-pair"},
          el("div", {}, el("span", {class: "part-label"}, "Claim"), el("h3", {}, item.claim), item.explanation && el("p", {}, item.explanation)),
          el("div", {}, el("span", {class: "part-label"}, "Quote from the source"), el("blockquote", {}, item.excerpt),
            el("p", {}, `${sourceName(item.source_id)} `, el("span", {class: "mono"}, `(${item.segment_id})`),
              ...foundFor(sourceOf(item.source_id)).map(id => [" ", followTag(id, "Source found for ")])),
            check?.segment_text && button("Inspect source text", () => loadArtifact(check.source_path), "button small", false, `inspect:${item.id}`))),
        check?.valid === false && el("div", {class: "notice amber"},
          el("strong", {}, "Compare with the cited passage"),
          el("p", {}, check.segment_text || "The cited source or segment is missing. Choose an existing source/segment or remove this item."),
          el("p", {}, "Copy an exact contiguous passage only if it supports the claim. Remove unsupported evidence and record the gap; do not change source text to fit a quotation.")));
    }));
    if (summary.evidence.gaps.length) contents.push(el("h3", {}, "Unanswered questions & limitations"), el("ul", {}, summary.evidence.gaps.map(text => el("li", {}, plain(text)))));
  } else if (stageIndex === 5 && summary.audit?.semantic_review) {
    const audit = summary.audit;
    if (current.manifest.status === "complete") contents.push(el("div", {class: "notice"},
      el("strong", {}, "The report is finished"),
      el("p", {}, "Save a PDF copy to share or print. In the print window, choose Save as PDF."),
      el("div", {class: "action-row"}, button([icon("file"), "Save as PDF"], saveReportPdf, "button primary small", busy, "save-pdf"),
        button("Read the report", openReport, "button small"))));
    contents.push(el("div", {class: `notice ${audit.mechanical_issues.length ? "red" : ""}`},
      el("strong", {}, audit.mechanical_issues.length ? "Citation problems found" : "Citation checks passed"), el("p", {}, `${plural(audit.citation_count, "citation")} · ${plural(audit.evidence_count, "evidence record")}. This checks that each citation points to a saved quote, not that the quote proves the sentence.`)),
      ...audit.mechanical_issues.map(text => el("p", {}, text)), el("h3", {}, "The model’s review · advice only"), el("p", {}, audit.semantic_review.summary),
      ...audit.semantic_review.issues.map(issue => el("div", {class: `notice ${issue.severity === "error" ? "red" : "amber"}`}, issue.description)),
      el("h3", {}, "Limits of this report"), el("ul", {}, audit.limitations.map(text => el("li", {}, inline(plain(text), {path: ""})))));
  } else if (stageIndex === 4 && stage.files.some(file => file.path.endsWith("draft.md"))) {
    contents.push(el("div", {class: "notice"}, "Select a marker such as [E1] to compare that sentence with its evidence. Verify checks that every marker exists; judging whether the evidence supports the sentence is up to you."),
      current.draft ? markdown(current.draft.content, {path: "05_draft/draft.md", traceability: current.draft.traceability, everyday: true}) :
        button("Read the draft", () => loadArtifact("05_draft/draft.md"), "button"));
  }
  if (contents.filter(Boolean).length === opening) contents.push(el("div", {class: "empty"}, el("span", {class: "status-spinner"}), el("p", {}, "This stage is preparing its handoff. Saved artifacts will appear as work finishes.")));
  if (stage.handoffs.some(path => current.files.some(file => file.path === path))) contents.push(el("section", {class: "handoff"}, el("h3", {}, "Handoff files"), el("div", {class: "file-list"}, ...stage.handoffs.filter(path => current.files.some(file => file.path === path)).map(path =>
    button([icon(current.editable.includes(path) ? "pencil" : "file"), path.split("/").at(-1) + (current.editable.includes(path) ? " · editable" : "")], () => loadArtifact(path), "file-button", false, `file:${path}`))),
    el("p", {}, "The next stage reads these files. This stage’s rules (its ICM contract): ", el("code", {}, `stages/${stage.id}/CONTEXT.md`))));
  panel.replaceChildren(...contents.filter(Boolean));
}
function snippet(source) {
  return source.snippet && el("p", {}, el("span", {class: "muted"}, "Search preview: "), source.snippet);
}
function extractedText(text) {
  if (!text?.characters) return null;
  return [el("p", {class: "muted"}, `${text.characters.toLocaleString()} characters available to Evidence${text.pinned.length ? ` · ${text.pinned.length} added by you` : ""}`),
    // The search found a document, but Read saved something else: often the site's home page.
    text.off_topic && el("p", {class: "notice amber"}, `The saved text has only ${text.topic_words_found} of the ${text.topic_words} words from this source’s title and search preview, so it may be the site’s home page or a page that links to the real document, such as a PDF. It doesn’t count toward the source target${usesPicks() ? ", and if you picked it, Evidence doesn’t have to quote it" : ""}. To use the real document, add it with Add PDF or Markdown.`),
    (text.short || text.off_topic) && el("blockquote", {class: "source-opening"}, text.opening, text.characters > text.opening.length && "…")];
}
// At the Discover gate the reviewer can trade a selected source for a reserve. Read takes the
// saved lists as they are, and the server checks every save.
// From schema 5 a reserve the reviewer adds is marked as a pick: Read always tries it, Evidence
// must quote it and the Draft must cite it. Older runs reject the mark, so they never get it.
function usesPicks() {
  return current.manifest.schema_version >= 5;
}
function canSwap() {
  const {manifest} = current;
  return current.guardrails && manifest.status === "awaiting_review" && manifest.pending_stage === "02_discover"
    && current.editable.includes("02_discover/sources.json");
}
async function moveSource(id, use) {
  if (busy || dirty) return; busy = true;
  const url = `/api/runs/${encodeURIComponent(selected)}/artifact`, path = "02_discover/sources.json";
  try {
    const file = await api(`${url}?path=${encodeURIComponent(path)}`);
    if (file.truncated) throw new Error("The source list is too large to edit here.");
    const inventory = JSON.parse(file.content), from = use ? "candidates" : "sources";
    const source = inventory[from].find(item => item.id === id);
    if (!source) throw new Error("That source moved. Check the current lists.");
    inventory[from] = inventory[from].filter(item => item.id !== id);
    const picks = usesPicks();
    if (picks) source.reviewer_pick = use;
    if (use) { // Ahead of the unread choices, behind anything a follow-up carries over as read.
      const at = inventory.sources.findIndex(item => item.status === "discovered");
      inventory.sources.splice(at < 0 ? inventory.sources.length : at, 0, source);
    } else inventory.candidates.push(source); // Last, so Read tries the other reserves first.
    await api(url, {path, content: JSON.stringify(inventory, null, 2) + "\n", expected_sha256: file.sha256});
    toast(use ? (picks ? `“${source.title}” is your pick. It will be read with the others, and the report must use it.` : `“${source.title}” will be read first.`)
      : `“${source.title}” moved to the end of the reserves.`);
    await refresh(true);
  } catch (error) { toast(error.message, true); }
  finally { busy = false; if (current && !editing) renderRun(); }
}
function canPin() {
  return current.manifest.schema_version >= 4 && current.editable.includes("03_read/sources.json");
}
// A saved segment says whether Evidence sees it. At the Read gate the reviewer can add one.
function segmentMarker(id, view) {
  const marker = el("div", {id, class: "source-marker"}, `Passage ${id}`);
  const sourceId = /^03_read\/texts\/(S[0-9a-f]+)\.md$/.exec(view.path || "")?.[1], text = current?.source_text[sourceId];
  if (!text?.characters) return marker;
  const pinned = text.pinned.includes(id), sent = text.selected.includes(id);
  marker.append(" · ", pinned ? "sent to Evidence, added by you" : sent ? "sent to Evidence" : "left out");
  if (!sent) marker.classList.add("omitted");
  if (canPin() && (pinned || !sent)) marker.append(" ", button(pinned ? "Remove" : "Add to Evidence", () => pinSegment(sourceId, id, !pinned), "button small", busy || dirty));
  return marker;
}
async function pinSegment(sourceId, id, add) {
  if (busy || dirty) return; busy = true;
  const url = `/api/runs/${encodeURIComponent(selected)}/artifact`, path = "03_read/sources.json";
  try {
    const file = await api(`${url}?path=${encodeURIComponent(path)}`);
    if (file.truncated) throw new Error("The source list is too large to edit here.");
    const inventory = JSON.parse(file.content), source = inventory.sources.find(item => item.id === sourceId);
    source.pinned_segments = source.pinned_segments.filter(item => item !== id).concat(add ? [id] : []);
    await api(url, {path, content: JSON.stringify(inventory, null, 2) + "\n", expected_sha256: file.sha256});
    toast(add ? `Evidence will see ${id}. Another passage may have been left out to make room.` : `${id} is no longer added by you. Ranking decides whether Evidence sees it.`);
    await refresh(true);
  } catch (error) { toast(error.message, true); }
  finally { busy = false; renderRun(); }
}
function sourceLabel(source) {
  if (source.http_status === 403 || /HTTP 403/.test(source.note || "")) return "Access denied (403)";
  if (source.status === "partial") return source.total_segments ? `Downloaded · ${source.selected_segments} of ${source.total_segments} passages used` : "Downloaded · some passages used";
  return ({read: "Downloaded", discovered: "Chosen to read", temporary_error: "Download failed for now", unsupported: "No readable text", unavailable: "Couldn’t download", failed: "Couldn’t process", duplicate: "Same text as another source"})[source.status] || source.status;
}
async function loadArtifact(path, edit = false) {
  if (!navigateAway()) return;
  editing = dirty = false; markdownView = "rendered"; reportVersion = "revised"; tab = path === "report.md" ? "report" : "artifacts"; artifact = formEditor = null;
  const artifactStage = current.stages.findIndex(stage => path.startsWith(stage.id + "/"));
  if (artifactStage >= 0) stageIndex = artifactStage;
  const run = selected, ticket = ++artifactTicket; renderRun();
  try {
    const result = await api(`/api/runs/${encodeURIComponent(run)}/artifact?path=${encodeURIComponent(path)}`);
    if (ticket !== artifactTicket || run !== selected) return;
    artifact = result;
    if (edit && result.editable && !result.truncated) await startEditing(); else renderRun();
  } catch (error) { if (ticket === artifactTicket) toast(error.message, true); }
}
function openReport() { return loadArtifact("report.md"); }
// The browser's print window saves the finished report as a PDF, with its links and any
// language intact. Only the report is printed, in dark ink on white.
async function saveReportPdf() {
  const data = current, root = $("#print-root");
  try {
    const file = await api(`/api/runs/${encodeURIComponent(data.run_id)}/artifact?path=report.md`);
    const copy = file.revision || file.presentation || file, audit = data.summary.audit;
    const printable = copy.content.replace(/ ?\[Saved source text\]\([^)]*\)(?: · \[Evidence record\]\([^)]*\))?\.?/g, "")
      .replace(/^\[Source library\]\(sources\.md\).*$/m, ""), reviewed = /^## Pipeline audit$/m.test(printable);
    const verified = [...data.manifest.reviews].reverse().find(review => review.stage === "06_verify")?.approved_at;
    root.replaceChildren(...[
      el("p", {class: "print-meta"}, ["Research Relay", data.manifest.mode === "live" ? "Live research" : "Scripted demo with made-up sources",
        verified && `Verified ${new Date(verified).toLocaleDateString([], {year: "numeric", month: "long", day: "numeric"})}`,
        `For ${data.brief.audience.replace(/^A /, "a ")}`].filter(Boolean).join(" · ")),
      markdown(printable, {path: copy.path || "report.md", traceability: copy.traceability || file.traceability, everyday: true}),
      audit?.semantic_review && el("section", {class: "print-checks"}, el("h2", {}, "How this report was checked"),
        el("p", {}, audit.mechanical_issues.length ? `The citation check found ${plural(audit.mechanical_issues.length, "problem")}.`
          : `Each of the ${plural(audit.citation_count, "citation")} points to a saved quote from its source.`),
        !reviewed && el("p", {}, `The model’s review, which is advice only: ${audit.semantic_review.summary}`),
        el("p", {}, "A matching quote shows the words appear in the source. It doesn’t prove the claim, or that the source is right."))].filter(Boolean));
    const title = document.title;
    document.title = `${(data.question || "Research report").replace(/[\\/:*?"<>|]+/g, " ").slice(0, 90)} - Research Relay`;
    if (state?.native?.share) {
      // The iPhone app lays this page out with the same print styles and opens the share sheet.
      try { await api("/api/native/pdf", {title: document.title}); }
      finally { document.title = title; root.replaceChildren(); }
      return;
    }
    window.addEventListener("afterprint", () => { document.title = title; root.replaceChildren(); }, {once: true});
    window.print();
  } catch (error) { toast(error.message, true); }
}
function readingView() {
  const revised = artifact?.path === "report.md" && artifact.revision && reportVersion === "revised";
  return revised ? {content: artifact.revision.content, raw: artifact.revision.content, path: artifact.revision.path,
    note: artifact.revision.note, traceability: artifact.revision.traceability} : {
    content: artifact?.presentation?.content || artifact?.content, raw: artifact?.content, path: artifact?.path,
    note: artifact?.presentation?.note, traceability: artifact?.presentation?.traceability || artifact?.traceability};
}
function openCitation(id, traceability = readingView().traceability) {
  const item = traceability?.items.find(record => record.id === id);
  if (!item) return toast("This citation has no saved evidence record.", true);
  const dialog = $("#citation-inspector"), source = item.source;
  dialog.replaceChildren(el("div", {class: "dialog-heading"}, el("span", {class: "eyebrow"}, "Claim → excerpt → source"),
    button("Close", () => dialog.close(), "button small")),
    el("h2", {id: "citation-title"}, item.title ? `${id} — ${item.title}` : `Evidence ${id}`),
    item.title && el("p", {class: "muted"}, "The title is a summary of what the quote shows, not a quote."),
    el("p", {}, item.claim || "Missing evidence record"),
    el("div", {class: "pills"}, pill(item.kind || "unknown"), ...(item.answers || []).map(fid => followTag(fid, "Answers ")), pill(item.valid ? "Quote found in source · claim not checked" : "Citation needs review", item.valid ? "" : "red")),
    el("h3", {}, "Supporting excerpt"), el("blockquote", {class: "citation-excerpt"}, item.excerpt || "No excerpt available."),
    el("h3", {}, "Source and location"), source ? el("div", {}, externalLink(source.title, source.location),
      el("p", {class: "mono"}, source.id), el("p", {}, item.location),
      el("p", {}, `Retrieved ${source.retrieved_at ? new Date(source.retrieved_at).toLocaleString() : "date not recorded"}.`)) : el("p", {}, "The cited source is missing."),
    item.explanation && el("p", {}, item.explanation),
    el("p", {class: "notice"}, "A matching excerpt establishes a link to saved source text. It does not prove the claim follows from it or that the source is accurate."),
    ...item.issues.map(issue => el("p", {class: "notice red"}, issue)),
    source?.content_sha256 && el("details", {}, el("summary", {}, "Provenance details"), el("p", {class: "mono"}, `Downloaded content SHA-256: ${source.content_sha256}`)),
    el("div", {class: "action-row"}, button("Back to reading", () => dialog.close(), "button primary"),
      item.source_path && button("Inspect saved passage", async () => { dialog.close(); await loadArtifact(item.source_path); document.getElementById(item.segment_id)?.scrollIntoView({block: "center"}); }, "button"),
      button("Inspect evidence record", async () => { dialog.close(); await loadArtifact("04_evidence/evidence.md"); document.getElementById(id.toLowerCase())?.scrollIntoView({block: "center"}); }, "button")));
  dialog.showModal();
}
function reportGuide(trace) {
  const labels = [["main_claim", "Main claim", "main-claim"], ["supporting_analysis", "Supporting paragraphs", "supporting-analysis"], ["conclusion", "Conclusion", "conclusion"], ["references", "References", "references"]];
  return el("div", {class: "report-guide"}, el("strong", {}, "Read the argument, inspect the evidence"),
    el("p", {}, `${trace.sources.length} cited sources · ${trace.items.length} evidence records · ${trace.items.filter(item => item.valid).length} quotes found in their source`),
    el("div", {class: "action-row"}, ...labels.map(([key, label, anchor]) => button(label + (trace.structure[key] ? "" : " · not identified"), () => {
      const heading = document.getElementById(anchor) || document.getElementById(key === "supporting_analysis" ? "findings" : key === "conclusion" ? "conclusions" : key === "references" ? "sources-cited" : "thesis");
      heading?.scrollIntoView({block: "start", behavior: "smooth"});
    }, "button small", !trace.structure[key]))),
    ...trace.issues.map(issue => el("p", {class: "notice red"}, issue)));
}
function reportSources(trace) {
  return el("section", {class: "report-sources", "aria-label": "Report source traceability"},
    el("h2", {}, "Trace claims to sources"), el("p", {}, "Select an evidence identifier to see its exact excerpt, interpretation, source, and saved passage. Unread sources are excluded from this cited-source list."),
    ...trace.sources.map(source => el("article", {class: "source-card"}, el("h3", {}, externalLink(source.title, source.location)),
      el("p", {class: "mono"}, source.id), foundFor(source).length > 0 && el("div", {class: "pills"}, ...foundFor(source).map(id => followTag(id, "Found for "))),
      el("p", {}, plain(source.note) || "Source text processed."),
      el("div", {class: "action-row"}, ...source.evidence_ids.map(id => button(evidenceLabel(id, trace), () => openCitation(id), "button small", false, id))))));
}
// Schema 9 gives each evidence record a plain-English title: "E3 — what it shows". Older
// records have none and show the ID alone.
const evidenceTitle = (id, traceability) => traceability?.items.find(record => record.id === id)?.title || "";
const evidenceLabel = (id, traceability) => evidenceTitle(id, traceability) ? `${id} — ${evidenceTitle(id, traceability)}` : id;
function renderArtifact(panel) {
  const stage = current.stages[stageIndex], files = tab === "report" ? [] : current.files.filter(file => file.path.startsWith(stage.id + "/"));
  // The ICM view comes first: it is what the stage was given, and the files after it are what it made.
  const icmChip = tab !== "report" && button("ICM architecture and inputs", showIcm, `file-button icm-chip${artifact ? "" : " active"}`, false, "file:icm");
  const nodes = [tab !== "report" && el("div", {class: "file-list"}, icmChip, ...files.map(file => {
    const chip = button(fileLabel(file.path), () => loadArtifact(file.path), `file-button${artifact?.path === file.path ? " active" : ""}`, false, `file:${file.path}`);
    chip.title = file.path; return chip;
  }))].filter(Boolean);
  if (!artifact) {
    nodes.push(tab === "report" ? el("div", {class: "empty"}, el("p", {}, "Loading report…")) : icmPanel(stage, files));
    panel.replaceChildren(...nodes); return;
  }
  const view = readingView(), isReport = artifact.path === "report.md";
  const controls = el("div", {class: "action-row"});
  if (!editing && artifact.editable && !artifact.truncated) controls.append(button("Edit handoff", startEditing, "button small", busy, "edit-file"));
  if (!editing && artifact.path.endsWith(".md")) controls.append(button(markdownView === "rendered" ? "Show Markdown source" : "Show rendered view", () => {
    markdownView = markdownView === "rendered" ? "source" : "rendered"; renderRun();
  }, "button small"));
  if (artifact.revision) controls.append(button(reportVersion === "revised" ? "View original report" : "View editorial revision", () => {
    reportVersion = reportVersion === "revised" ? "original" : "revised"; markdownView = "rendered"; renderRun();
  }, "button small"));
  const download = (content, name) => {
    // A web view cannot save a download, so the iPhone app hands the file to the share sheet.
    if (state?.native?.share) return api("/api/native/file", {name, content}).catch(error => toast(error.message, true));
    const url = URL.createObjectURL(new Blob([content], {type: artifact.path.endsWith(".md") ? "text/markdown;charset=utf-8" : "text/plain;charset=utf-8"}));
    const link = el("a", {href: url, download: name}); link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  controls.append(button(artifact.path.endsWith(".md") ? "Download Markdown" : "Download", () => download(view.raw, view.path.split("/").at(-1)), "button small"));
  if (isReport && current.manifest.status === "complete") controls.append(button("Save as PDF", saveReportPdf, "button small"));
  if (!artifact.revision && artifact.presentation) controls.append(button("Download reading copy", () => download(artifact.presentation.content, "report.reading.md"), "button small"));
  nodes.push(el("div", {class: "artifact-toolbar"}, el("span", {class: "artifact-path mono"}, view.path), controls));
  if (artifact.truncated) nodes.push(el("p", {class: "notice amber"}, "Preview limited to 200,000 characters. Open the full artifact in the run directory."));
  if (editing) {
    if (formEditor) nodes.push(formEditor.node);
    else {
      const editor = el("textarea", {id: "artifact-editor", class: "artifact-editor", spellcheck: "false", "aria-label": "Handoff content", oninput: markDirty});
      editor.value = artifact.content; nodes.push(editor);
    }
  } else if (artifact.path.endsWith(".md") && markdownView === "rendered") {
    if (view.note) nodes.push(el("p", {class: "notice"}, view.note));
    if (isReport) nodes.push(threadPanel());
    if (isReport && view.traceability) nodes.push(reportGuide(view.traceability));
    nodes.push(markdown(view.content, {...view, everyday: isReport}));
    if (isReport && view.traceability) nodes.push(reportSources(view.traceability));
  }
  else nodes.push(el("pre", {class: "artifact-code"}, view.raw));
  panel.replaceChildren(...nodes.filter(Boolean));
}
// ICM: each stage sees five layers of context. The server reads the bundle frozen on the stage's
// first attempt, so this shows what the stage was actually given, not today's contract.
const icmCache = new Map();
const ICM_ABOUT = ["Who the workspace is and the rules every stage keeps", "How the six stages fit together",
  "This stage's one job, its declared inputs and its output", "Stable standards the contract names", "This run's own handoffs"];
const ICM_ROLES = {reference: ["Reference", "blue"], working: ["Working", "teal"], mechanical: ["Mechanical", ""]};
function showIcm() {
  if (!navigateAway()) return;
  editing = dirty = false; artifact = formEditor = null; artifactTicket++; renderRun();
}
function icmPanel(stage, files) {
  const key = [selected, stage.id, current.manifest.generation, stage.status, files.length].join("|"), saved = icmCache.get(key);
  if (!saved) loadIcm(key, selected, stage.id);
  const body = !saved || saved.loading ? el("p", {class: "muted"}, "Loading this stage's ICM context…")
    : saved.error ? el("p", {class: "notice amber"}, saved.error) : icmView(saved.data);
  return el("section", {class: "icm", "aria-label": "ICM architecture and inputs"}, body,
    files.length === 0 && el("p", {class: "muted"}, "No artifacts have been saved for this stage yet."));
}
async function loadIcm(key, run, stageId) {
  if (icmCache.size > 60) icmCache.clear();
  icmCache.set(key, {loading: true});
  try { icmCache.set(key, {data: await api(`/api/runs/${encodeURIComponent(run)}/icm?stage=${encodeURIComponent(stageId)}`)}); }
  catch (error) { icmCache.set(key, {error: error.message}); }
  if (run === selected && tab === "artifacts" && !artifact && current?.stages[stageIndex]?.id === stageId) renderPanel();
}
function icmView(data) {
  const model = data.model, where = layer => layer < 4 ? (model ? "Sent in the system message" : "Frozen for the record")
    : (model ? "Sent in a second message, marked untrusted" : "Read by Python");
  const openLayer = source => {
    const node = [...document.querySelectorAll(".icm-layer[data-source]")].find(item => item.dataset.source === source);
    if (node) { node.open = true; node.scrollIntoView({block: "nearest", behavior: "smooth"}); }
  };
  const layer = item => {
    const box = disclosure(`icm:${data.stage}:${item.source}`, [el("span", {class: "icm-badge"}, `Layer ${item.layer}`),
      el("strong", {}, item.name), el("span", {class: "icm-source mono"}, item.source), el("span", {class: "icm-where"}, where(item.layer))],
      el("p", {class: "icm-about"}, ICM_ABOUT[item.layer]), markdown(item.content, {}));
    box.classList.add("icm-layer"); box.dataset.source = item.source; return box;
  };
  const runFiles = el("div", {class: "icm-layer static"}, el("span", {class: "icm-badge"}, "Layer 4"), el("strong", {}, "Run files"),
    el("span", {class: "icm-source mono"}, `runs/${data.run_id}/`), el("span", {class: "icm-where"}, where(4)));
  // Paths may wrap only after a slash, so a file name is never split.
  const path = text => text.split("/").flatMap((part, i, parts) => i < parts.length - 1 ? [`${part}/`, el("wbr")] : [part]);
  const row = input => {
    const [label, tone] = ICM_ROLES[input.role];
    const open = input.saved ? () => loadArtifact(input.path) : input.role === "reference" ? () => openLayer(input.path) : null;
    const file = open ? el("button", {type: "button", class: "artifact-link mono", "data-key": `icm-input:${input.path}`, onclick: open}, path(input.path))
      : el("span", {class: "mono"}, path(input.path));
    return el("tr", {}, el("td", {}, pill(label, tone)), el("td", {}, file), el("td", {}, input.delivery), el("td", {}, input.use));
  };
  return el("div", {class: "icm-body"},
    el("div", {class: "icm-head"}, el("p", {class: "eyebrow"}, "ICM architecture and inputs"),
      el("h3", {}, model ? "What the model was given at this stage" : "What this stage works from"),
      el("p", {}, data.frozen ? ["Frozen when the stage first ran, in ", el("span", {class: "mono"}, data.bundle),
        data.rounds.length > 1 ? `. The stage ran ${data.rounds.length} times; this is the latest` : "",
        ". Editing a contract now cannot change what this run received."]
        : "Not frozen yet. This is the live contract; the stage freezes its own copy when it first runs."),
      !model && el("p", {class: "notice"}, "This stage makes no model call. Python does the work, so nothing here is sent to a model; the frozen contract records the files the stage uses."),
      data.note && el("p", {class: "notice amber"}, data.note)),
    el("h4", {}, "Context layers, general to specific"),
    el("ol", {class: "icm-layers"}, ...data.layers.map(item => el("li", {"data-layer": String(item.layer)}, layer(item))),
      el("li", {"data-layer": "4"}, runFiles)),
    el("h4", {}, "Declared inputs"),
    el("p", {class: "icm-about"}, model ? "The Inputs table in this stage's contract. The model's context is built from these rows and nothing else; each row's role decides where its file goes."
      : "The Inputs table in this stage's contract, as frozen for this run."),
    el("div", {class: "icm-table"}, el("table", {class: "icm-inputs"},
      el("thead", {}, el("tr", {}, ...["Role", "File", "Where it goes", "Why the stage needs it"].map(text => el("th", {scope: "col"}, text)))),
      el("tbody", {}, ...data.inputs.map(row)))));
}
function markDirty() { dirty = true; }
// The server reports schema problems as Python records. Show the field and the reason.
function readable(message) {
  const issues = [...message.matchAll(/'loc': \(([^)]*)\), 'msg': (?:'([^']*)'|"([^"]*)")/g)];
  return issues.length ? issues.map(([, where, a, b]) => `${where.replace(/'/g, "").split(",").map(part => part.trim()).filter(Boolean).join(" › ")}: ${a || b}.`).join(" ") : message;
}
async function startEditing() {
  const run = selected, ticket = artifactTicket, file = artifact;
  const form = await handoffForm(file).catch(() => null); // Fall back to the plain editor.
  if (run !== selected || ticket !== artifactTicket || artifact !== file) return;
  formEditor = form; editing = true; renderRun();
  const first = formEditor ? formEditor.node.querySelector("textarea") : $("#artifact-editor");
  $("#panel-body").scrollIntoView({block: "start"});
  first?.focus({preventScroll: true});
}
// Plain forms for the two handoffs people correct most. Saving still goes through the server's checks.
async function handoffForm(file) {
  if (!["01_scope/plan.json", "04_evidence/evidence.json"].includes(file.path)) return null;
  const data = JSON.parse(file.content);
  if (file.path.startsWith("01")) return planForm(data);
  let passages = [];
  if (current.files.some(item => item.path === "04_evidence/passage_index.json")) {
    const saved = await api(`/api/runs/${encodeURIComponent(selected)}/artifact?path=04_evidence/passage_index.json`);
    if (!saved.truncated) passages = JSON.parse(saved.content).passages;
  }
  return evidenceForm(data, passages);
}
const json = value => JSON.stringify(value, null, 2) + "\n";
function linesField(id, label, values, hint) {
  const area = el("textarea", {id, rows: Math.max(3, values.length + 1), "aria-describedby": `${id}-hint`, oninput: markDirty});
  area.value = values.join("\n");
  return {node: el("div", {}, el("label", {for: id}, label), area, el("p", {class: "field-hint", id: `${id}-hint`}, hint)),
    read: () => area.value.split("\n").map(text => text.trim()).filter(Boolean)};
}
function planForm(data) {
  const subquestions = linesField("plan-subquestions", "Research subquestions", data.subquestions, "One per line, up to 6.");
  const queries = linesField("plan-queries", "Planned search queries", data.queries, `One per line, up to 3. This run has ${Math.max(0, current.search_budget.limit - current.search_budget.used)} searches left.`);
  const criteria = linesField("plan-criteria", "Source selection criteria", data.selection_criteria, "One per line.");
  return {node: el("div", {class: "record-form"}, subquestions.node, queries.node, criteria.node),
    content: () => json({...data, subquestions: subquestions.read(), queries: queries.read(), selection_criteria: criteria.read()})};
}
function evidenceForm(data, passages) {
  const records = [], list = el("div", {class: "record-form"});
  const add = (item, isNew = false) => { const record = evidenceRecord(item, passages, isNew); records.push(record); list.append(record.node); return record; };
  data.items.forEach(item => add(item));
  const gaps = linesField("evidence-gaps", "Unanswered questions & limitations", data.gaps, "One per line. These reach the report.");
  const followups = linesField("evidence-followups", "Follow-up searches", data.followup_queries, "One per line, up to 2. They run only if you choose Search again first.");
  const released = releasedField(data);
  const highest = Math.max(0, ...data.items.map(item => Number(item.id.slice(1))));
  return {node: el("div", {class: "record-form"}, list,
    passages.length > 0 && button([icon("plus"), "Add a record"], () => {
      const id = `E${Math.max(highest, ...records.map(record => Number(record.id.slice(1)))) + 1}`;
      // Schema 9 records carry a title; an older runtime would refuse the field.
      const record = add({id, ...(current.manifest.schema_version >= 9 ? {title: ""} : {}), claim: "", source_id: "", segment_id: "", excerpt: "", kind: "supported", explanation: ""}, true);
      markDirty(); record.node.querySelector("textarea").focus();
    }, "button"), gaps.node, followups.node, released?.node),
    content: () => {
      const items = records.map(record => record.read()).filter(Boolean), unfinished = items.find(item => !item.claim.trim() || !item.excerpt.trim() || "title" in item && !item.title.trim());
      if (unfinished) throw new Error(`${unfinished.id} needs ${"title" in unfinished ? "a title, a claim" : "a claim"} and a quote. Fill them in, or remove the record.`);
      return json({...data, items, gaps: gaps.read(), followup_queries: followups.read(), ...(released ? {released_picks: released.read()} : {})});
    }};
}
// From schema 8 a pick with nothing usable can be set aside with a reason, so the Draft needn't
// cite it. Read already excuses a pick whose text doesn't match its title, so it isn't listed.
function releasedField(data) {
  if (current.manifest.schema_version < 8) return null;
  const saved = new Map((data.released_picks || []).map(item => [item.source_id, item]));
  const picks = (current.summary?.sources?.sources || []).filter(source => source.reviewer_pick
    && (saved.has(source.id) || ["read", "partial"].includes(source.status) && source.quality !== "off_topic"));
  if (!picks.length) return null;
  const rows = picks.map(source => {
    const before = saved.get(source.id), id = `release-${source.id}`;
    const reason = el("textarea", {id: `${id}-reason`, rows: 2, "aria-label": `Why nothing in ${source.title} is usable`, oninput: markDirty});
    const box = el("input", {type: "checkbox", id, onchange: () => { reason.disabled = !box.checked; markDirty(); }});
    box.checked = Boolean(before); reason.value = before?.reason || ""; reason.disabled = !box.checked;
    return {source, before, box, reason, node: el("div", {}, el("label", {for: id}, box, el("span", {}, sourceName(source.id))), reason)};
  });
  return {node: el("fieldset", {class: "answers-field"}, el("legend", {}, "Your picks with nothing usable"),
      el("p", {class: "field-hint"}, "Tick a pick only if none of its text bears on the question, and say why. The report then doesn’t have to cite it, and your reason is listed with its limitations. Otherwise each pick needs a quote."),
      ...rows.map(row => row.node)),
    read: () => rows.filter(row => row.box.checked).map(row => {
      const reason = row.reason.value.trim();
      if (!reason) throw new Error(`Say why nothing in ${row.source.title} is usable, or untick it.`);
      return {source_id: row.source.id, reason, by: row.before?.reason === reason ? row.before.by : "reviewer"};
    })};
}
function evidenceRecord(item, passages, isNew) {
  const id = `record-${item.id}`, value = {...item}; let removed = false;
  const area = (field, label, rows, cls = "") => {
    const input = el("textarea", {id: `${id}-${field}`, rows, class: cls, oninput: () => { value[field] = input.value; markDirty(); }});
    input.value = item[field];
    return {input, node: el("div", {}, el("label", {for: `${id}-${field}`}, label), input)};
  };
  const claim = area("claim", "Claim", 4), quote = area("excerpt", "Quote from the source", 4, "quote-field"), note = area("explanation", "Why it fits (optional)", 2);
  // Schema 9: one line in plain English saying what the quote shows. Python checks it on save.
  const titleInput = "title" in item && el("input", {type: "text", id: `${id}-title`, maxlength: 120, "aria-describedby": `${id}-title-hint`, oninput: () => { value.title = titleInput.value; markDirty(); }});
  if (titleInput) titleInput.value = item.title;
  const title = titleInput && el("div", {}, el("label", {for: `${id}-title`}, "Title"), titleInput,
    el("p", {class: "field-hint", id: `${id}-title-hint`}, "About 12 words saying what the quote shows. It’s a summary in plain English, not a quote, and it appears with the ID in the report."));
  const origin = el("p", {class: "field-hint"}), where = () => { origin.textContent = value.source_id ? `${sourceName(value.source_id)} (${value.segment_id}). The quote must match the source word for word.` : "Choose a passage below."; };
  where();
  const kind = el("select", {id: `${id}-kind`, onchange: () => { value.kind = kind.value; markDirty(); }}, ...[["supported", "Supported by the quote"], ["inference", "Inferred from the quote"], ["conflict", "Conflicts with other evidence"]].map(([name, label]) => el("option", {value: name}, label)));
  kind.value = item.kind;
  const choices = el("div", {class: "passage-list"}), find = el("input", {type: "search", id: `${id}-find`, placeholder: "Find words in the saved passages…", oninput: () => showPassages()});
  function showPassages() {
    const words = find.value.toLowerCase().split(/\s+/).filter(Boolean);
    // With nothing typed, start with the source this record already cites.
    const matches = passages.filter(passage => words.length ? words.every(word => passage.text.toLowerCase().includes(word)) : !value.source_id || passage.source_id === value.source_id);
    choices.replaceChildren(...matches.slice(0, 30).map(passage => el("button", {type: "button", class: "passage", onclick: () => {
      Object.assign(value, {source_id: passage.source_id, segment_id: passage.segment_id, excerpt: passage.text.slice(0, 600)});
      quote.input.value = value.excerpt; where(); picker.open = false; markDirty(); quote.input.focus();
    }}, el("small", {}, `${sourceName(passage.source_id)} (${passage.segment_id})`), passage.text)),
      el("p", {class: "field-hint", role: "status"}, matches.length > 30 ? `Showing 30 of ${matches.length}. Type more words to narrow it.` : `${matches.length} ${matches.length === 1 ? "passage" : "passages"}`));
  }
  const picker = el("details", {open: isNew, ontoggle: () => { if (picker.open) showPassages(); }}, el("summary", {}, isNew ? "Choose a passage" : "Choose a different passage"),
    el("label", {class: "sr-only", for: `${id}-find`}, `Find a passage for ${item.id}`), find, choices);
  // Which follow-up questions this quote answers. The report traces each one through these.
  const asked = followUps();
  const answering = asked.length > 0 && el("fieldset", {class: "answers-field"}, el("legend", {}, "Answers these follow-up questions"),
    ...asked.map(follow => {
      const box = el("input", {type: "checkbox", id: `${id}-answers-${follow.id}`, onchange: () => {
        value.answers = asked.map(other => other.id).filter(fid => fid === follow.id ? box.checked : (value.answers || []).includes(fid)); markDirty();
      }});
      box.checked = (item.answers || []).includes(follow.id);
      return el("label", {for: box.id}, box, mark(follow.id), el("strong", {}, follow.id), el("span", {}, follow.question));
    }));
  const body = el("div", {class: "record-form"}, title, el("div", {class: "claim-pair"}, claim.node, el("div", {}, quote.node, origin)), passages.length > 0 && picker,
    el("div", {class: "form-row"}, el("div", {}, el("label", {for: `${id}-kind`}, "How the claim relates"), kind), note.node), answering);
  const toggle = button("Remove", () => {
    removed = !removed; body.hidden = removed; node.classList.toggle("removed", removed);
    toggle.textContent = removed ? "Put back" : "Remove"; toggle.setAttribute("aria-label", `${toggle.textContent} ${item.id}`);
    heading.textContent = removed ? `${item.id} · will be removed when you save` : item.id; markDirty();
  }, "button small");
  toggle.setAttribute("aria-label", `Remove ${item.id}`);
  const heading = el("strong", {}, item.id);
  const node = el("section", {class: "record", "aria-label": `Evidence record ${item.id}`}, el("div", {class: "record-top"}, heading, toggle), body);
  return {id: item.id, node, read: () => removed ? null : value};
}
async function saveArtifact() {
  if (busy) return; busy = true;
  const form = formEditor;
  try {
    artifact = await api(`/api/runs/${encodeURIComponent(selected)}/artifact`, {path: artifact.path, content: form ? form.content() : $("#artifact-editor").value, expected_sha256: artifact.sha256});
    editing = dirty = false; formEditor = null;
    if (form) tab = "overview"; // Show the saved handoff the way it will be reviewed.
    toast("Handoff validated and saved. Approve it when you’re ready."); await refresh(true);
    if (form) { $(".stage-panel").scrollIntoView({block: "start"}); $(".stage-panel").focus({preventScroll: true}); }
  } catch (error) {
    const note = $("#save-error");
    if (!note) toast(error.message, true);
    else { note.textContent = `Not saved. ${readable(error.message)}`; note.classList.remove("hidden"); }
  }
  finally { busy = false; if (!editing) renderRun(); }
}
async function confirmRerun(stage, action = "rerun", documentFile = null) {
  if (busy || action === "rerun" && !stage) return;
  const data = current, limits = data.manifest.settings.limits, usage = data.manifest.usage;
  const dialog = $("#rerun-settings");
  const copying = action !== "rerun";
  const truncated = !copying && data.diagnostic?.kind === "output_token_limit";
  const suggested = copying ? Math.max(4000, limits.max_output_tokens) : truncated ? Math.min(8000, limits.max_output_tokens * 2) : limits.max_output_tokens;
  // A saved runtime sends one budget everywhere, so only the current runtime has a ceiling to set.
  const scaling = copying || data.output_budget?.scaled;
  const ceiling = Math.max(suggested, truncated ? Math.min(16000, data.diagnostic.attempts[0].max_tokens * 2) : limits.output_token_ceiling);
  const form = el("form", {onsubmit: async event => {
    event.preventDefault();
    if (selected !== data.run_id || current.review_token !== data.review_token) { toast("The run changed. Reopen the rerun controls.", true); dialog.close(); return; }
    const values = {max_model_calls: Number($("#rerun-models").value), max_search_calls: Number($("#rerun-searches").value), max_output_tokens: Number($("#rerun-tokens").value)};
    if (scaling) values.output_token_ceiling = Number($("#rerun-ceiling").value);
    if (copying || data.guardrails) Object.assign(values, {
      target_sources: Number($("#rerun-target").value), max_sources: Number($("#rerun-sources").value),
      max_fetch_calls: Number($("#rerun-fetches").value), candidate_pool: Number($("#rerun-candidates").value)
    });
    dialog.close();
    if (documentFile) await uploadDocument(documentFile, values, data);
    else await runAction(action, stage?.id, values);
  }},
    el("div", {class: "dialog-heading"}, el("span", {class: "eyebrow"}, "Review execution limits"), iconButton("close", "Close", () => dialog.close())),
    el("h2", {id: "rerun-title"}, copying ? documentFile ? "Add document in a guarded copy" : "Create guarded copy" : `Rerun ${stage.label}`),
    el("p", {}, copying ? "This creates a new run with the approved Scope and saved responses. The original run stays intact. Counters start at zero for the new run; matching saved responses are reused without external calls. Guided review pauses at Discover." : "Earlier revisions will be archived and downstream outputs invalidated. Request counts are cumulative across reruns. This starts a new checkpoint generation and preserves the previous settings."),
    documentFile && el("p", {class: "notice"}, `Document: ${documentFile.name}. Live research sends approved source text to the configured inference service when you advance to Evidence.`),
    el("div", {class: "limits-grid"}, ...[
      ["rerun-models", "Model request cap", limits.model_requests, copying ? 1 : Math.max(1, usage.model_requests), 200],
      ["rerun-searches", "Search request cap", copying ? Math.max(5, limits.search_requests) : limits.search_requests, copying ? 1 : Math.max(1, usage.search_requests), 100],
      ["rerun-tokens", "Output tokens per reply", suggested, 256, 8000],
      ...(scaling ? [["rerun-ceiling", "Output token ceiling", ceiling, 256, 16000]] : []),
      ...(copying || data.guardrails ? [
        ["rerun-target", "Usable source target", copying ? 3 : limits.target_sources, 1, 50],
        ["rerun-sources", "Distinct source cap", copying ? 8 : limits.sources, 1, 50],
        ["rerun-fetches", "Download attempt cap", copying ? 8 : limits.fetch_requests, copying ? 1 : Math.max(1, usage.fetch_requests), 200],
        ["rerun-candidates", "Candidate pool cap", copying ? 10 : limits.candidate_pool, 1, 200]
      ] : [])
    ].map(([id, label, value, min, max]) => el("div", {}, el("label", {for: id}, label), el("input", {id, type: "number", value, min, max, required: true})))),
    el("p", {class: "muted"}, copying ? "Review the new run's caps. Source count is a coverage target; unsuccessful downloads still consume attempts." : `${usage.model_requests} model requests, ${usage.search_requests} searches, and ${usage.fetch_requests} downloads already used. Raising output tokens changes reply length, not the number of allowed requests.`),
    el("p", {class: "muted"}, scaling ? "Output tokens per reply cover three research questions. Evidence and Draft get a third more for each extra question, up to the ceiling." : "This run’s saved runtime sends the same output-token budget at every stage."),
    data.manifest.mode === "live" && el("p", {class: "notice amber"}, "Live reruns may incur inference or search charges. Check the values before starting."),
    el("div", {class: "action-row"}, button("Cancel", () => dialog.close(), "button"), el("button", {type: "submit", class: "button primary"}, copying ? "Create guarded copy" : "Start stage rerun")));
  dialog.replaceChildren(form); dialog.showModal();
}
function acceptLimited() {
  if (busy || !current) return;
  const data = current, dialog = $("#coverage-review");
  dialog.replaceChildren(el("form", {onsubmit: async event => {
    event.preventDefault();
    if (selected !== data.run_id || current.review_token !== data.review_token) { toast("The run changed. Review the current coverage.", true); dialog.close(); return; }
    const reason = $("#coverage-reason").value.trim();
    if (!reason) return;
    dialog.close(); await runAction("approve", null, {coverage_decision: "continue_limited", coverage_reason: reason});
  }}, el("h2", {id: "coverage-title"}, "Continue with limited coverage"),
  el("p", {}, `Only ${data.source_counts.usable} usable sources are available against a target of ${data.source_counts.target}. This decision and its reason will be saved in the reviewed handoff and final limitations. It does not establish evidence quality.`),
  el("label", {for: "coverage-reason"}, "Why is proceeding appropriate?"),
  el("textarea", {id: "coverage-reason", required: true, maxlength: 2000, rows: 4}),
  el("div", {class: "action-row"}, button("Cancel", () => dialog.close(), "button"), el("button", {type: "submit", class: "button primary"}, "Accept limited coverage and continue"))));
  dialog.showModal();
}
function confirmRestoreEvidence() {
  if (busy || dirty || !current?.reviewed_evidence?.can_restore) return;
  const data = current, reviewed = data.reviewed_evidence, dialog = $("#coverage-review");
  dialog.replaceChildren(el("form", {onsubmit: async event => {
    event.preventDefault(); dialog.close();
    if (selected !== data.run_id || current.review_token !== data.review_token) return toast("The review changed. Inspect it again before restoring.", true);
    await runAction("restore_evidence", null, {expected_evidence: reviewed.current_sha256});
  }}, el("h2", {id: "coverage-title"}, "Restore approved Evidence"),
  el("p", {}, `Restore ${reviewed.count} previously approved records after checking their quotations against the current source segments. The current candidate output will be archived. New source text and open questions remain available, but new findings require review before inclusion.`),
  el("p", {}, "This makes no external calls and leaves Evidence awaiting your approval."),
  el("div", {class: "action-row"}, button("Cancel", () => dialog.close(), "button"), el("button", {type: "submit", class: "button primary"}, "Restore approved records"))));
  dialog.showModal();
}
function chooseDocument() {
  if (busy || dirty) return;
  const selectedRun = selected, reviewToken = current.review_token;
  // Keep the chooser attached while the native picker is open. Stage polling
  // replaces the workspace DOM, so this input lives outside that subtree.
  $("#source-document-picker")?.remove();
  const input = el("input", {id: "source-document-picker", type: "file", accept: ".pdf,.md", hidden: true, oncancel: () => input.remove(), onchange: () => {
    const file = input.files?.[0]; input.remove(); if (!file) return;
    if (selected !== selectedRun || current?.review_token !== reviewToken) return toast("The run changed. Add the document again from its current review.", true);
    if (!file.size || file.size > Math.min(10000000, current.manifest.settings.limits.download_bytes)) return toast("Choose a nonempty PDF or Markdown document up to 10 MB.", true);
    confirmRerun(null, "guarded_copy", file);
  }});
  document.body.append(input);
  input.click();
}
async function uploadDocument(file, options, data) {
  if (busy) return; busy = true;
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    let binary = "";
    for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
    if (selected !== data.run_id) throw new Error("The selected run changed. Add the document again.");
    const result = await api(`/api/runs/${encodeURIComponent(data.run_id)}/documents`, {
      filename: file.name, content_base64: btoa(binary), expected_review: data.review_token,
      options: {action: "guarded_copy", expected_review: data.review_token, ...options}
    });
    activeJob = result.job.id; toast("Document saved for a new guarded copy. Scope approval is inherited."); await refresh(true);
  } catch (error) { toast(error.message, true); }
  finally { busy = false; if (current && !editing) renderRun(); }
}
async function runAction(action, stage, options = {}) {
  if (busy || dirty) return; busy = true;
  try {
    const result = await api(`/api/runs/${encodeURIComponent(selected)}/actions`, {action, expected_review: current.review_token, ...(stage ? {stage} : {}), ...options,
      ...(options.coverage_decision ? {expected_coverage: current.summary.coverage?.assessment_signature} : {})});
    activeJob = result.job.id; artifact = null; editing = dirty = false;
    followHandoff = action === "approve";
    if (followHandoff) $("#relay-board")?.scrollIntoView({behavior: relayMotion.matches ? "instant" : "smooth", block: "start"});
    toast(action === "pause" ? "Pause requested. The current stage will finish, then wait for review." : action === "reopen_evidence" ? "Reopening saved Evidence for review. No external calls will be made." : action === "restore_evidence" ? "Restoring approved records for review. Current candidates will be archived; no external calls will be made." : "Execution queued. Progress will update automatically.");
    await refresh(true);
  } catch (error) { toast(error.message, true); }
  finally { busy = false; if (current && !editing) renderRun(); }
}
// Small, inert Markdown renderer. HTML is displayed as text; images are never fetched.
function inline(text, view = readingView()) {
  const container = el("span"), words = value => document.createTextNode(value.replace(/\\([\\`*_{}[\]<>#!|])/g, "$1"));
  const regex = /\[([^\]]+)\]\(([^)]+)\)|\*\*([^*]+)\*\*|`([^`]+)`|\[(E[1-9]\d*)\]|[◆▲■●★⬢] (?:\*\*)?(F[1-9]\d*)(?:\*\*)?/g;
  // A citation marker shows its evidence title on hover; selecting it opens the record.
  const titled = (node, id) => { if (evidenceTitle(id, view.traceability)) node.title = evidenceLabel(id, view.traceability); return node; };
  let previous = 0, match;
  while ((match = regex.exec(text))) {
    container.append(words(text.slice(previous, match.index)));
    if (match[1]) {
      const href = safeHref(match[2]);
      if (href) container.append(externalLink(match[1], href));
      else {
        let relative, fragment;
        try {
          const resolved = new URL(match[2], `http://artifact.local/${view.path || "report.md"}`);
          relative = resolved.origin === "http://artifact.local" ? decodeURIComponent(resolved.pathname.slice(1)) : "";
          fragment = decodeURIComponent(resolved.hash.slice(1));
        } catch { relative = ""; }
        if (artifact?.path === "report.md" && relative === "04_evidence/evidence.md" && /^e[1-9]\d*$/i.test(fragment)) {
          container.append(titled(button(match[1], () => openCitation(fragment.toUpperCase()), "artifact-link"), fragment.toUpperCase()));
        } else if (relative === view.path && fragment) {
          container.append(button(match[1], () => document.getElementById(fragment)?.scrollIntoView({block: "center"}), "artifact-link"));
        } else if (relative === "report.md" && artifact?.revision && reportVersion === "revised") {
          container.append(button(match[1], () => { reportVersion = "original"; markdownView = "rendered"; renderRun(); }, "artifact-link"));
        } else if (current?.files.some(file => file.path === relative)) container.append(button(match[1], async () => {
          await loadArtifact(relative);
          if (fragment) document.getElementById(fragment)?.scrollIntoView({block: "center"});
        }, "artifact-link"));
        else container.append(document.createTextNode(match[1]));
      }
    } else if (match[5]) { // Draft markers become links only in the exported report.
      const id = match[5], known = view.path === "05_draft/draft.md" && view.traceability?.items.some(item => item.id === id);
      container.append(known ? titled(button(match[0], () => openCitation(id, view.traceability), "artifact-link"), id) : document.createTextNode(match[0]));
    } else if (match[6]) container.append(followTag(match[6]));
    else container.append(el(match[3] ? "strong" : "code", {}, match[3] || match[4]));
    previous = regex.lastIndex;
  }
  container.append(words(text.slice(previous))); return container;
}
function markdown(text, view = readingView()) {
  const root = el("div", {class: "markdown"}), lines = text.split("\n"); let i = 0;
  // Reports list the engine's notes among their limitations; readers get everyday words.
  const say = view.everyday ? plain : item => item;
  const answers = new Map((view.traceability?.items || []).map(item => [item.id, item.answers || []]));
  const threads = (node, raw) => {
    const ids = [...new Set([...raw.matchAll(/\[(E[1-9]\d*)\]/g)].flatMap(match => answers.get(match[1]) || []))];
    if (!ids.length) return node;
    node.prepend(el("span", {class: "thread-marks"}, ...ids.map(id => followTag(id))));
    const thread = following();
    if (thread && ids.includes(thread)) node.classList.add("thread-hit", `thread-${markOf(thread)}`);
    return node;
  };
  if (view.everyday) lines.forEach((line, n) => { lines[n] = READER.reduce((text, [pattern, words]) => text.replace(pattern, words), line); });
  while (i < lines.length) {
    const line = lines[i];
    if (/^<!-- report-provenance:(start|end) -->$/.test(line)) { i++; continue; }
    if (!line.trim()) { i++; continue; }
    const segment = /^<!-- segment:(p\d+-b\d+) -->$/.exec(line);
    if (segment) { root.append(segmentMarker(segment[1], view)); i++; continue; }
    if (line.startsWith("```")) { const code = []; i++; while (i < lines.length && !lines[i].startsWith("```")) code.push(lines[i++]); i++; root.append(el("pre", {}, code.join("\n"))); continue; }
    const heading = /^(#{1,6}) (.+)/.exec(line);
    if (heading) { root.append(el(`h${heading[1].length}`, {id: heading[2].toLowerCase().replace(/[^\w -]/g, "").replace(/ /g, "-")}, inline(heading[2], view))); i++; continue; }
    if (/^\|/.test(line) && i + 1 < lines.length && /^\|[\s:|\-]+\|?$/.test(lines[i + 1])) {
      const table = el("table"), cells = value => value.replace(/^\||\|$/g, "").split("|");
      table.append(el("thead", {}, el("tr", {}, cells(line).map(cell => el("th", {}, inline(cell.trim(), view)))))); i += 2;
      const body = el("tbody"); while (i < lines.length && /^\|/.test(lines[i])) body.append(el("tr", {}, cells(lines[i++]).map(cell => el("td", {}, inline(cell.trim(), view))))); table.append(body); root.append(table); continue;
    }
    if (/^[-*] |^\d+\. /.test(line)) { const list = el(/^\d/.test(line) ? "ol" : "ul"); while (i < lines.length && /^[-*] |^\d+\. /.test(lines[i])) { const item = lines[i++].replace(/^[-*] |^\d+\. /, ""); list.append(threads(el("li", {}, inline(say(item), view)), item)); } root.append(list); continue; }
    if (line.startsWith("> ")) { root.append(el("blockquote", {}, inline(line.slice(2), view))); i++; continue; }
    if (/^---+$/.test(line)) { root.append(el("hr")); i++; continue; }
    const paragraph = [line]; i++; while (i < lines.length && lines[i].trim() && !/^(#|```|\||> |[-*] |\d+\. )/.test(lines[i])) paragraph.push(lines[i++]);
    root.append(threads(el("p", {}, inline(paragraph.join(" "), view)), paragraph.join(" ")));
  }
  return root;
}
async function refresh(force = false) {
  if (pollBusy) return; pollBusy = true;
  try {
    const next = await api("/api/state"), previous = state; state = next;
    $("#connection").classList.add("hidden");
    if (!previous || previous.revision !== next.revision || force) renderRuns();
    if (!selected && !previous) renderComposer();
    if (activeJob) {
      const job = await api(`/api/jobs/${activeJob}`);
      if (job.status === "failed") { toast(job.error || "Execution failed. Inspect the run for details.", true); activeJob = null; }
      if (job.status === "finished") {
        activeJob = null;
        if (job.run_id === selected && job.target_run_id !== selected) { await chooseRun(job.target_run_id); return; }
      }
    }
    if (selected) {
      const id = selected, data = await api(`/api/runs/${encodeURIComponent(id)}`);
      if (id !== selected) return;
      if (force || current?.revision !== data.revision) {
        const oldPending = current?.manifest.pending_stage, oldStatus = current?.manifest.status;
        const reportReady = data.report_available && (!current?.report_available || oldStatus !== "complete" && data.manifest.status === "complete");
        const watched = file => ["report.md", "report.reviewed.md", "04_evidence/evidence.json", "03_read/documents.json", "03_read/sources.json", "06_verify/audit.json", "factory/report-revision.json", "factory/report-presentation.json"].includes(file.path) || file.path.startsWith("03_read/texts/");
        const signature = value => JSON.stringify(value?.files.filter(watched).map(file => [file.path, file.modified, file.size]));
        const reportChanged = artifact?.path === "report.md" && signature(current) !== signature(data);
        current = data;
        if (dirty || editing) return; // Polling must never replace an open editor.
        if (reportReady || data.report_available && reportChanged) { stageIndex = 5; $("#citation-inspector").close(); await openReport(); return; }
        if (!data.report_available && tab === "report") { tab = "overview"; artifact = null; artifactTicket++; }
        if (data.manifest.pending_stage && oldPending !== data.manifest.pending_stage) { stageIndex = data.stages.findIndex(s => s.id === data.manifest.pending_stage); tab = "overview"; artifact = null; }
        else if (data.manifest.status === "complete" && oldStatus !== "complete") { stageIndex = 5; tab = "overview"; artifact = null; }
        if (artifact && !data.editable.includes(artifact.path)) artifact.editable = false;
        renderRun();
      }
    }
  } catch (error) {
    $("#connection").textContent = `Connection interrupted: ${error.message} Your files are still saved locally. Restart the server and reload this page if needed.`;
    $("#connection").classList.remove("hidden");
  } finally { pollBusy = false; }
}
$("#new-run").addEventListener("click", showNew);
$("#brand").addEventListener("click", event => { event.preventDefault(); showNew(); });
$("#run-filter").addEventListener("input", renderRuns);
let guideStep = 0;
function showGuide(step) {
  const steps = [...document.querySelectorAll(".guide-step")];
  guideStep = Math.max(0, Math.min(step, steps.length - 1));
  steps.forEach((node, i) => { node.hidden = i !== guideStep; });
  $("#guide-count").textContent = `${guideStep + 1} of ${steps.length}`;
  $("#guide-back").disabled = guideStep === 0;
  $("#guide-next").textContent = guideStep === steps.length - 1 ? "Done" : "Next";
  $("#guide").scrollTop = 0;
}
function openGuide() { $("#guide").showModal(); showGuide(0); $("#guide-next").focus({preventScroll: true}); }
// On a phone the guide opens from the Runs menu. Close the menu afterwards, so focus has somewhere to return to.
$("#guide").addEventListener("close", () => { if ($("#sidebar").classList.contains("open")) { closeRunsMenu(); $("#runs-toggle").focus(); } });
$("#guide-button").addEventListener("click", openGuide);
$("#history-button").addEventListener("click", () => openHistory());
$("#close-guide").addEventListener("click", () => $("#guide").close());
$("#guide-back").addEventListener("click", () => { showGuide(guideStep - 1); if (guideStep === 0) $("#guide-next").focus(); });
$("#guide-next").addEventListener("click", () => { if (guideStep === document.querySelectorAll(".guide-step").length - 1) $("#guide").close(); else showGuide(guideStep + 1); });
$("#guide").addEventListener("keydown", event => {
  if (event.key === "ArrowRight") showGuide(guideStep + 1);
  if (event.key === "ArrowLeft") showGuide(guideStep - 1);
});
$("#close-guide").append(icon("close"));
$("#new-run").prepend(icon("plus"));
$("#runs-toggle").prepend(icon("menu"));
$("#run-search").prepend(icon("search"));
$("#runs-toggle").addEventListener("click", () => {
  $("#runs-toggle").setAttribute("aria-expanded", String($("#sidebar").classList.toggle("open")));
});
$("#theme").value = document.documentElement.dataset.theme || "system";
$("#theme").addEventListener("change", event => {
  const theme = event.target.value;
  if (theme === "system") { delete document.documentElement.dataset.theme; localStorage.removeItem("relay-theme"); }
  else { document.documentElement.dataset.theme = theme; localStorage.setItem("relay-theme", theme); }
});
window.addEventListener("beforeunload", event => { if (dirty) { event.preventDefault(); event.returnValue = ""; } });
function hashRun() {
  const match = /^#run=(.+)$/.exec(location.hash);
  try { return match ? decodeURIComponent(match[1]) : null; } catch { return null; }
}
window.addEventListener("hashchange", () => {
  const id = hashRun();
  if (id === selected || !id && location.hash !== "#new") return;
  if (!navigateAway()) { history.replaceState(null, "", selected ? `#run=${encodeURIComponent(selected)}` : "#new"); return; }
  dirty = false; // The discard was just confirmed; do not ask again.
  if (id) chooseRun(id); else showNew();
});
const initial = hashRun();
refresh().then(() => { if (initial) chooseRun(initial); });
setInterval(() => refresh(), 1800);
