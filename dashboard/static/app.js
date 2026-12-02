/* No remote dependencies. Research text is inserted as text, never executable HTML. */
"use strict";
const $ = (selector) => document.querySelector(selector);
const token = $('meta[name="dashboard-token"]').content;
const stageNames = ["Scope", "Discover", "Read", "Evidence", "Draft", "Verify"];
const captions = ["Define the question", "Find relevant sources", "Extract source text", "Connect claims to sources", "Build the report", "Check the support"];
const statusLabels = {awaiting_review: "Review needed", complete: "Complete", failed: "Needs attention", running: "In progress", queued: "Queued", review: "Review needed", ready: "Handoff saved"};
let state = null, current = null, selected = null, stageIndex = 0, tab = "overview";
let artifact = null, editing = false, dirty = false, busy = false, pollBusy = false;
let markdownView = "rendered";
let reportVersion = "revised";
let detailTicket = 0, artifactTicket = 0, activeJob = null, toastTimer = null;
let lastRelay = null;
let relayScrollLeft = 0;
let followHandoff = false;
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
const button = (label, fn, cls = "button", disabled = false) => el("button", {type: "button", class: cls, onclick: fn, disabled}, label);
const pill = (text, tone = "") => el("span", {class: `pill ${tone}`}, text);
const toneFor = (status) => ({complete: "teal", awaiting_review: "amber", review: "amber", failed: "red", running: "blue"}[status] || "");
const modeLabel = (mode) => ({live: "LIVE RESEARCH", demo: "SCRIPTED DEMO", replay: "SAVED REPLAY"}[mode] || mode);
const stageLabel = (id) => stageNames[Number(id?.slice(0, 2)) - 1] || "Research";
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
function sourceName(id) {
  const summary = current?.summary || {};
  const source = [...(summary.sources?.sources || []), ...(summary.inventory?.sources || [])].find(item => item.id === id);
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
  selected = current = artifact = activeJob = null;
  editing = dirty = followHandoff = false; detailTicket++; artifactTicket++;
  history.replaceState(null, "", "#new"); renderRuns(); renderComposer();
  window.scrollTo({top: 0, behavior: "instant"});
}
async function chooseRun(id) {
  if (!navigateAway()) return;
  selected = id; current = artifact = null; editing = dirty = followHandoff = false;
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
function renderRuns() {
  if (!state) return;
  $("#run-count").textContent = state.runs.length;
  const filter = $("#run-filter").value.toLowerCase();
  const runs = state.runs.filter(run => `${run.question} ${run.run_id}`.toLowerCase().includes(filter));
  $("#run-list").replaceChildren(...(runs.length ? runs.map(run => {
    const node = button("", () => chooseRun(run.run_id), `run-item${selected === run.run_id ? " selected" : ""}`);
    node.setAttribute("aria-label", `${run.question}, ${statusLabels[run.status]}`);
    if (selected === run.run_id) node.setAttribute("aria-current", "page");
    node.append(el("span", {class: "run-title"}, run.question), el("span", {class: "run-meta"},
      el("span", {class: `mini-dot ${run.status}`}), run.busy ? (run.job_status === "queued" ? "Queued" : "Working") : statusLabels[run.status],
      "·", run.mode === "demo" ? "Demo" : run.mode === "replay" ? "Replay" : "Live", "·", date(run.started_at)));
    return node;
  }) : [el("p", {class: "muted"}, filter ? "No matching runs." : "Your research will appear here.")]));
}
function pipeline(stages = null) {
  return el("div", {class: "pipeline", "aria-label": "Research pipeline stages"}, stageNames.map((label, i) => {
    const data = stages?.[i], status = data?.status || "queued";
    const node = el(stages ? "button" : "div", {class: `stage-card ${status}${stages && i === stageIndex && tab !== "report" ? " selected" : ""}`,
      ...(stages ? {type: "button", "aria-label": `${i + 1}. ${label}: ${statusLabels[status]}`, "aria-pressed": i === stageIndex && tab !== "report" ? "true" : "false", onclick: () => {
        if (!navigateAway()) return; stageIndex = i; tab = "overview"; artifact = null; editing = dirty = false; artifactTicket++; renderRun();
      }} : {})},
      el("span", {class: "stage-number"}, status === "complete" ? "✓" : String(i + 1).padStart(2, "0")),
      el("h3", {}, label), el("p", {}, captions[i]),
      el("div", {class: "stage-status"}, status === "running" && el("span", {class: "status-spinner"}), statusLabels[status], data?.edited && " · edited"));
    return node;
  }));
}
function relayBoard() {
  // Keep this element through panel renders so clicks and polls cannot restart a pass.
  const existing = $("#relay-board");
  if (existing) {
    // Moving this subtree into the next render resets native scroll positions.
    relayScrollLeft = existing.querySelector(".relay-scroll").scrollLeft;
    return existing;
  }
  return el("section", {id: "relay-board", class: "relay-board", "aria-label": "Research relay progress"},
    el("div", {class: "relay-scoreboard"},
      el("div", {class: "relay-live", role: "status", "aria-live": "polite", "aria-atomic": "true"},
        el("span", {class: "eyebrow", id: "relay-kicker"}, "THE RESEARCH RELAY"),
        el("h2", {id: "relay-title"}), el("p", {id: "relay-detail"}), el("p", {id: "relay-lap", class: "relay-lap"})),
      el("div", {class: "relay-progress", role: "progressbar", "aria-label": "Approved research legs", "aria-valuemin": "0", "aria-valuemax": "6"},
        el("strong", {id: "relay-approved"}, "0"), el("span", {}, "/ 6", el("small", {}, "LEGS APPROVED")))),
    el("div", {class: "relay-scroll", tabindex: "0", role: "region", "aria-label": "Six-leg relay track; scroll horizontally on a small screen"},
      el("div", {class: "relay-course", id: "relay-course", "data-leg": "0", "aria-hidden": "true"},
        el("div", {class: "relay-lanes"}, ...[1, 2, 3].map(n => el("span", {class: "relay-lane-number"}, n))),
        el("span", {class: "relay-start"}, "START"), el("span", {class: "relay-finish"}, el("span", {}, "FINISH")),
        el("div", {class: "relay-stations"}, ...stageNames.map((name, i) =>
          el("div", {class: "relay-station", "data-station": i}, el("span", {class: "relay-pin"}, String(i + 1).padStart(2, "0")), el("span", {class: "relay-station-name"}, name)))),
        el("div", {class: "relay-baton", id: "relay-baton"}, el("span", {class: "baton-grip"})))),
    el("div", {class: "relay-footer"}, el("span", {class: "relay-legend"}, el("i", {class: "baton-mini", "aria-hidden": "true"}), "The baton follows the work."),
      el("span", {id: "relay-event"}, "Every stage carries the evidence further.")));
}
function paintRelay(data) {
  const next = ResearchRelay.describe(data), previous = lastRelay;
  const board = $("#relay-board"), course = $("#relay-course"), baton = $("#relay-baton");
  const motion = ResearchRelay.presentation(previous, next, relayMotion.matches), pass = motion.pass;
  const changedRun = previous?.runId !== next.runId;
  board.dataset.phase = next.phase;
  board.classList.toggle("compact", Boolean(data));
  course.dataset.leg = String(next.leg);
  for (const [id, value] of [["relay-title", next.title], ["relay-detail", next.detail], ["relay-lap", next.lap || ""],
    ["relay-approved", String(next.approved)], ["relay-kicker", next.phase === "preview" ? "YOUR QUESTION, IN GOOD HANDS" : next.phase === "complete" ? "RELAY COMPLETE" : `LEG ${String(next.leg + 1).padStart(2, "0")} / 06 · ${next.phase === "review" ? "EXCHANGE ZONE" : ["failed", "interrupted"].includes(next.phase) ? "BATON HELD" : next.phase === "queued" ? "WAITING TO START" : "ON THE TRACK"}`]]) {
    const node = $(`#${id}`);
    if (node.textContent !== value) node.textContent = value;
  }
  const progress = board.querySelector(".relay-progress");
  progress.setAttribute("aria-valuenow", String(next.approved));
  progress.setAttribute("aria-valuetext", `${next.approved} of 6 legs approved. ${next.title}. ${next.detail}`);
  board.querySelectorAll(".relay-station").forEach((node, i) => {
    node.classList.toggle("has-baton", next.leg === i);
    node.classList.toggle("leg-approved", data?.stages[i]?.status === "complete");
  });
  const event = $("#relay-event");
  if (pass) event.textContent = pass === "return" ? `Back to ${stageNames[next.leg]} · another look for evidence.` : pass === "finish" ? "Final handoff approved. A question, carried all the way." : `${stageNames[previous.leg]} to ${stageNames[next.leg]} · baton passed.`;
  else if (changedRun || !previous) event.textContent = next.phase === "complete" ? "A question, carried all the way." : "Every stage carries the evidence further.";
  if (changedRun || pass || relayMotion.matches) baton.getAnimations().forEach(animation => animation.cancel());
  if (motion.animate && typeof baton.animate === "function") {
    const width = course.getBoundingClientRect().width;
    const position = leg => leg === 6 ? width - 27 : width * (leg + 0.5) / 6;
    const delta = position(previous.leg) - position(next.leg);
    baton.animate([
      {transform: `translate(calc(-50% + ${delta}px), -50%) rotate(-22deg)`},
      {transform: `translate(calc(-50% + ${delta * .52}px), calc(-50% - 17px)) rotate(${pass === "return" ? -48 : 8}deg)`, offset: .48},
      {transform: "translate(-50%, -50%) rotate(-22deg)"},
    ], {duration: 850 + Math.abs(next.leg - previous.leg) * 140, easing: "cubic-bezier(.35,0,.2,1)"});
  }
  if (motion.scroll) centerRelay(next);
  else board.querySelector(".relay-scroll").scrollTo({left: relayScrollLeft, behavior: "instant"});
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
    ($(".run-error") || $(".stage-panel"))?.scrollIntoView({behavior: relayMotion.matches ? "instant" : "smooth", block: "start"});
  };
  const moving = $("#relay-baton").getAnimations().find(animation => animation.playState === "running");
  if (moving) moving.finished.then(land, () => {}); else land();
}
// Readers who start moving on their own keep control of the page.
for (const type of ["wheel", "touchmove", "pointerdown", "keydown"])
  window.addEventListener(type, () => { followHandoff = false; }, {passive: true});
function centerRelay(progress) {
  const course = $("#relay-course"), scroller = $("#relay-board .relay-scroll");
  if (!course || !scroller) return;
  const target = progress.leg === 6 ? course.scrollWidth : course.scrollWidth * (progress.leg + .5) / 6;
  scroller.scrollTo({left: Math.max(0, target - scroller.clientWidth / 2), behavior: "instant"});
}
relayMotion.addEventListener("change", event => {
  if (event.matches) {
    $("#relay-baton")?.getAnimations().forEach(animation => animation.cancel());
    if (lastRelay) centerRelay(lastRelay);
  }
});
window.addEventListener("resize", () => { if (lastRelay) centerRelay(lastRelay); });
function renderComposer() {
  if (selected) return;
  const ready = state?.credentials.hugging_face && state?.credentials.serpapi;
  const form = el("form", {class: "composer-main", id: "research-form", onsubmit: startLive},
    el("label", {for: "question"}, "What would you like to understand?"),
    el("textarea", {id: "question", name: "question", placeholder: "For example: How do urban trees affect summer street temperatures?", required: true, minlength: 3, maxlength: 4000, rows: 4}),
    el("div", {class: "form-row"},
      el("div", {}, el("label", {for: "audience"}, "Who is the report for?"), el("input", {id: "audience", name: "audience", value: "A curious reader", required: true, maxlength: 1000})),
      el("div", {}, el("label", {}, "How should the relay advance?"), el("label", {class: "check-label"},
        el("input", {type: "checkbox", id: "guided", checked: true}), el("span", {}, "Pause for my review at each stage", el("small", {}, "Recommended while learning. Uncheck to advance automatically."))))),
    el("details", {class: "limits"}, el("summary", {}, "Request limits & usage"),
      el("p", {class: "muted"}, "Live research uses your existing accounts and may incur inference charges. These are per-run request caps, including retries."),
      el("div", {class: "limits-grid"}, [["models", "Model requests", 8, 1, 50], ["searches", "Search requests", 5, 1, 20], ["source-target", "Usable source target", 3, 1, 50], ["sources", "Distinct source cap", 8, 1, 50], ["fetches", "Download attempt cap", 8, 1, 200], ["candidates", "Candidate pool cap", 10, 1, 200], ["output-tokens", "Output tokens per response", 4000, 256, 8000]].map(([id, name, value, min, max]) =>
        el("div", {}, el("label", {for: id}, name), el("input", {id, type: "number", value, min, max, required: true})))),
      el("p", {class: "muted"}, "Unavailable pages consume download attempts, but do not meet the usable-source target. Reserves are tried within these caps. Sparse coverage pauses even in automatic mode. Output tokens limit each model reply.")),
    el("div", {class: "composer-controls"}, el("span", {class: "muted", text: ready ? "Hugging Face + SerpApi connected locally" : "Configure your local .env to enable live research."}),
      el("button", {class: "button primary", id: "start-research", type: "submit", disabled: !ready}, "Start research")));
  const aside = el("aside", {class: "composer-aside", "aria-label": "Research service status"},
    el("div", {}, el("span", {class: "eyebrow"}, "A STRONG TEAM OF STAGES"), el("h3", {}, "Nobody runs on a hunch."), el("p", {}, "Six stages carry your question from a promising start to a cited report. You inspect the evidence at every exchange.")),
    el("div", {}, el("h3", {}, "Local connections"), ...[["hugging_face", "Hugging Face"], ["serpapi", "SerpApi"]].map(([id, name]) =>
      el("div", {class: "connection-status"}, el("span", {class: `status-dot${state?.credentials[id] ? "" : " absent"}`}), name, pill(state?.credentials[id] ? "Key loaded" : "Not set", state?.credentials[id] ? "teal" : "amber"))),
      el("p", {}, "Key presence is shown here; successful live responses verify access.")),
    el("p", {class: "model-profile"}, `Model: ${state?.profile.model || "Loading…"}`, el("br"), `Provider: ${state?.profile.provider || "—"} · keys stay on the server`));
  $("#workspace").replaceChildren(
    el("div", {class: "page-heading relay-hero"}, el("div", {}, el("span", {class: "eyebrow"}, "CURIOSITY HAS A RUNNING START"), el("h1", {}, "Big questions.", el("br"), el("em", {}, "Great handoffs.")), el("p", {class: "muted"}, "Take a question to the finish line. Follow the evidence, review each exchange, and bring home a report you can trace.")),
      el("div", {class: "relay-bib", "aria-hidden": "true"}, el("span", {}, "RESEARCH RELAY"), el("strong", {}, "06"), el("span", {}, "LEGS · ONE CLEARER ANSWER"))),
    el("div", {class: "composer card"}, form, aside),
    relayBoard(),
    el("div", {class: "section-heading"}, el("h2", {}, "A practice lap. No keys needed."), el("span", {}, "Offline demos · real workflow · no API calls")),
    el("div", {class: "demo-grid"}, ...[["architecture", "⌘", "LangGraph + ICM", "When does a hybrid research workflow help?"], ["urban-trees", "♧", "Urban trees & summer heat", "Trace an environmental claim to its evidence."]].map(([fixture, symbol, title, description]) =>
      el("div", {class: "card demo-card"}, el("div", {class: "demo-symbol", "aria-hidden": "true"}, symbol), el("div", {}, el("h3", {}, title), el("p", {}, description)),
        button("Try demo", () => startDemo(fixture), "button small", busy)))),
    el("div", {class: "intro-pipeline"}, el("div", {class: "section-heading"}, el("h2", {}, "Meet your relay team"), button("How the relay works", () => $("#guide").showModal(), "button quiet small")), pipeline(),
      el("p", {class: "pipeline-note"}, "LangGraph routes execution. ICM scopes each stage’s context and handoffs. Evidence can trigger one follow-up discovery round.")));
  paintRelay(null);
}
async function startLive(event) {
  event.preventDefault(); if (busy) return;
  const values = {mode: "live", question: $("#question").value, audience: $("#audience").value,
    guided: $("#guided").checked, max_model_calls: Number($("#models").value), max_search_calls: Number($("#searches").value), max_sources: Number($("#sources").value), max_output_tokens: Number($("#output-tokens").value), target_sources: Number($("#source-target").value), max_fetch_calls: Number($("#fetches").value), candidate_pool: Number($("#candidates").value)};
  await createRun(values);
}
async function startDemo(fixture) {
  if (busy) return;
  await createRun({mode: "demo", fixture, guided: $("#guided")?.checked ?? true});
}
async function createRun(values) {
  busy = true;
  const start = $("#start-research"); if (start) { start.disabled = true; start.textContent = "Creating research…"; }
  // A single request ID survives a lost response. A retry cannot create a duplicate run.
  const pendingKey = JSON.stringify(values);
  let pending; try { pending = JSON.parse(sessionStorage.getItem("research-pending")); } catch { /* empty storage */ }
  if (!pending || pending.key !== pendingKey) pending = {key: pendingKey, id: crypto.randomUUID()};
  sessionStorage.setItem("research-pending", JSON.stringify(pending));
  try {
    const result = await api("/api/runs", {...values, request_id: pending.id});
    sessionStorage.removeItem("research-pending"); activeJob = result.job.id;
    await chooseRun(result.run_id); await refresh();
    toast(values.mode === "demo" ? "Scripted demo started. No external API calls." : "Research started. Progress is saved at each stage.");
  } catch (error) { toast(error.message, true); if (start) { start.disabled = false; start.textContent = "Start research"; } }
  finally { busy = false; if (current) renderRun(); }
}
function renderRun() {
  if (!current) return;
  const data = current, manifest = data.manifest, stage = data.stages[stageIndex];
  const runningJob = data.jobs.find(job => ["queued", "running"].includes(job.status));
  const failedJob = data.jobs.at(-1)?.status === "failed" ? data.jobs.at(-1) : null;
  const counts = data.source_counts;
  const evidenceCount = data.summary.evidence?.items?.length || 0;
  const root = el("div", {},
    el("div", {class: "run-heading"}, el("div", {class: "breadcrumb mono"}, `runs / ${data.run_id}`),
      el("div", {class: "page-heading"}, el("div", {}, el("span", {class: "eyebrow"}, modeLabel(manifest.mode)), el("h1", {}, data.question),
        el("div", {class: "pills"}, pill(runningJob ? runningJob.status === "queued" ? "Queued for execution" : "Working…" : statusLabels[manifest.status], toneFor(runningJob ? "running" : manifest.status)),
          pill(data.guided ? "GUIDED REVIEW" : "AUTOMATIC"), pill(`Generation ${manifest.generation}`),
          data.guardrails ? pill("SOURCE GUARDRAILS", "teal") : pill("LEGACY RUNTIME", "amber"),
          manifest.report_format === "structured-v1" && pill("STRUCTURED REPORT", "teal"),
          manifest.acquisition_round > 0 && pill("SOURCE RECOVERY", "blue"),
          (manifest.semantic_round > 0 || !data.guardrails && manifest.round > 0) && pill("EVIDENCE FOLLOW-UP", "blue"))),
        data.report_available && button("Read report ↗", () => openReport(), "button"))),
    manifest.mode !== "live" && el("div", {class: "notice completion"}, manifest.mode === "demo" ? "SCRIPTED OFFLINE DEMO · Authored teaching sources and fixed model responses. This is a workflow demonstration, not fresh research." : "SAVED REPLAY · Responses and reviewed edits are being reproduced from this run’s saved records. No live API calls."),
    !data.guardrails && manifest.mode !== "replay" && el("div", {class: "notice amber completion"},
      el("p", {}, "This run uses its original runtime so saved checkpoints and replay remain compatible. Create a guarded copy to use reserve sources, bounded downloads, and the coverage gate. Its approved Scope and saved responses will be inherited; the original run stays intact."),
      button("Create guarded copy", () => confirmRerun(null, "guarded_copy"), "button small", busy || !!runningJob || !manifest.reviews.some(review => review.stage === "01_scope"))),
    manifest.derived_from && el("p", {class: "muted mono"}, `Derived from ${manifest.derived_from} · Scope approval inherited · cached responses reused where inputs match`),
    data.guardrails && manifest.report_format !== "structured-v1" && manifest.mode !== "replay" && el("div", {class: "notice completion"},
      el("p", {}, "This saved run retains its original report generator. All new runs automatically use structured reports and source traceability. Create a copy to use the new generator with this approved Scope; later stages may need new model responses."),
      button("Create automated copy", () => confirmRerun(null, "guarded_copy"), "button small", busy || !!runningJob || !manifest.reviews.some(review => review.stage === "01_scope"))),
    (manifest.error || (failedJob && !runningJob && manifest.status !== "complete")) && el("div", {class: "notice red run-error", role: "alert"}, data.diagnostic?.message || manifest.error || failedJob.error),
    relayBoard(), pipeline(data.stages), el("p", {class: "pipeline-note"}, `${data.guided ? "Paused at each review gate" : "Automatic mode pauses when coverage is insufficient"} · ${data.guardrails ? "One source-recovery round and one evidence follow-up, within shared budgets" : "At most one follow-up discovery round"}`),
    el("div", {class: "stats"}, ...[
      ["Usable sources", counts.usable, `target ${counts.target} · ${counts.selected} selected · ${counts.unavailable} unavailable${counts.short ? ` · ${counts.short} with little text` : ""}`], ["Evidence records", evidenceCount, data.evidence_validation ? quoteSummary(data.evidence_validation) : "awaiting quote checks"],
      [manifest.mode === "replay" ? "Saved responses reused" : "Model requests", manifest.mode === "replay" ? manifest.usage.cache_hits : manifest.usage.model_requests, manifest.mode === "live" ? `of ${manifest.settings.limits.model_requests} max` : "no paid inference"],
      ["Search requests", manifest.usage.search_requests, manifest.mode === "live" ? `of ${manifest.settings.limits.search_requests} max` : manifest.mode === "replay" ? "no live searches" : "fixture responses"],
      ["Download attempts", manifest.usage.fetch_requests, data.guardrails ? `of ${manifest.settings.limits.fetch_requests} max` : "original source policy"]
    ].map(([label, value, suffix]) => el("div", {class: "card stat"}, el("div", {class: "stat-label"}, label), el("div", {class: "stat-value"}, value, el("small", {}, suffix))))),
    el("div", {class: "run-layout"},
      el("section", {class: "card stage-panel", "aria-label": "Stage detail"},
        el("div", {class: "panel-heading"}, el("div", {}, el("span", {class: "eyebrow"}, tab === "report" ? "Final export" : `Stage ${String(stageIndex + 1).padStart(2, "0")} · ${stage.kind}`),
          el("h2", {}, tab === "report" ? "Research report" : stage.caption), el("p", {}, tab === "report" ? "Citations link findings to approved evidence and extracted sources." : stage.description)),
          pill(tab === "report" ? markdownView === "source" ? "MARKDOWN SOURCE" : artifact?.revision && reportVersion === "revised" ? "EDITORIAL REVISION" : "RENDERED REPORT" : statusLabels[stage.status], toneFor(stage.status))),
        el("div", {class: "tabs", role: "tablist", "aria-label": "Stage views"}, ...["overview", "artifacts", ...(data.report_available ? ["report"] : [])].map(name =>
          el("button", {type: "button", role: "tab", "aria-selected": tab === name ? "true" : "false", class: `tab${tab === name ? " active" : ""}`, onclick: () => changeTab(name)}, name[0].toUpperCase() + name.slice(1)))),
        el("div", {class: "panel-body", id: "panel-body"}), controls(data, runningJob)), activity(data)));
  $("#workspace").replaceChildren(root);
  paintRelay(data);
  renderPanel();
  followWork();
}
function changeTab(name) {
  if (!navigateAway()) return;
  editing = dirty = false; tab = name;
  if (name === "report") return openReport();
  renderRun();
}
function controls(data, runningJob) {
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
    if (invalidEvidence) {
      message = "Evidence has citation errors. Compare each excerpt with its source, then correct or remove unsupported records in evidence.json. Validation uses saved text and makes no model calls.";
      row.append(button("Edit evidence handoff", () => loadArtifact("04_evidence/evidence.json"), "button primary", busy || dirty));
    }
    row.append(button(stageIndex === data.stages.findIndex(s => s.id === manifest.pending_stage) ? (stageIndex === 5 ? "Approve & finish" : "Approve & pass baton") : `Review ${stageLabel(manifest.pending_stage)}`, () => {
      if (stage.id !== manifest.pending_stage) { if (!navigateAway()) return; stageIndex = data.stages.findIndex(s => s.id === manifest.pending_stage); tab = "overview"; artifact = null; editing = dirty = false; renderRun(); }
      else runAction("approve");
    }, invalidEvidence ? "button" : "button primary", busy || dirty || !!invalidEvidence));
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
    row.append(button("Replay saved responses", () => runAction("replay"), "button primary", busy));
  }
  if (!runningJob && stage.status !== "queued" && manifest.mode !== "replay") row.append(button(`Rerun ${stage.label}`, () => confirmRerun(stage), "button small", busy || dirty));
  return el("div", {class: "review-controls"}, el("p", {}, message), row);
}
function reviewChange(review) {
  const {before_hashes: before, after_hashes: after} = review;
  const changed = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(path => before[path] !== after[path]);
  if (!changed.length) return "";
  return changed.every(path => path === "03_read/coverage.json") ? " · coverage decision saved" : " · edited";
}
function activity(data) {
  const reviews = [...data.manifest.reviews].reverse();
  const events = el("div", {}, ...reviews.map(review => el("div", {class: "activity-item"},
    el("strong", {}, `${stageLabel(review.stage)} ${review.inherited_from ? "inherited" : "approved"}${reviewChange(review)}`),
    el("small", {}, `${date(review.approved_at)} · ${time(review.approved_at)} · generation ${review.generation}, round ${review.round}`))),
    el("div", {class: "activity-item"}, el("strong", {}, "Research created"), el("small", {}, `${date(data.manifest.started_at)} · ${time(data.manifest.started_at)}`)));
  return el("aside", {class: "card activity", "aria-label": "Run activity"}, el("h3", {}, "Review activity"), events,
    el("div", {class: "run-info"}, el("div", {}, el("strong", {}, "Audience"), el("br"), data.brief.audience),
      el("div", {}, el("strong", {}, "Model profile"), el("br"), data.manifest.settings.model, el("br"), `Provider: ${data.manifest.settings.provider}`),
      el("div", {}, el("strong", {}, "Response allowance"), el("br"), `${data.manifest.settings.limits.max_output_tokens.toLocaleString()} output tokens per model reply`),
      el("div", {}, el("strong", {}, "Usage"), el("br"), `${data.manifest.usage.external_requests} external requests · ${data.manifest.usage.fetch_requests} fetches`, el("br"), `${data.manifest.usage.prompt_tokens} input / ${data.manifest.usage.completion_tokens} output tokens`),
      button("Inspect run manifest", () => loadArtifact("manifest.json"), "button quiet small"),
      button("Pipeline guide ↗", () => $("#guide").showModal(), "button quiet small")));
}
function renderPanel() {
  const panel = $("#panel-body"); if (!panel || !current) return;
  if (tab === "artifacts" || tab === "report") return renderArtifact(panel);
  const stage = current.stages[stageIndex], summary = current.summary;
  const contents = [];
  if (stage.status === "failed") {
    contents.push(el("div", {class: "notice red"}, el("strong", {}, current.can_reopen_evidence ? "Evidence is saved; its review needs corrections." : "This stage stopped before completing its handoff."),
      el("p", {}, current.diagnostic?.message || current.manifest.error || "Inspect the saved attempt and retry when the cause is resolved.")));
    if (current.diagnostic?.attempts) contents.push(...current.diagnostic.attempts.map(attempt => el("article", {class: "source-card"},
      el("h3", {}, `Attempt ${attempt.attempt + 1}: ${attempt.completion_tokens.toLocaleString()} / ${attempt.max_tokens.toLocaleString()} output tokens`),
      el("p", {}, attempt.parse_error), button("Inspect saved response", () => loadArtifact(attempt.path), "button small"))));
  }
  if (stage.status === "queued") {
    contents.push(el("div", {class: "empty"}, el("div", {class: "empty-symbol"}, "◇"), el("h3", {}, "Waiting for upstream work"),
      el("p", {}, `${stage.label} receives only its declared inputs after the previous handoff is approved. Its output will appear here.`)));
  } else if (stageIndex === 0 && summary.plan?.subquestions) {
    contents.push(el("h3", {}, "Research subquestions"), el("ol", {}, summary.plan.subquestions.map(text => el("li", {}, text))),
      el("h3", {}, "Planned search queries"), ...summary.plan.queries.map(text => el("pre", {class: "artifact-code"}, text)),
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
          el("strong", {}, `${coverage.usable_sources} usable sources · target ${coverage.target_sources}`),
          el("p", {}, `${coverage.distinct_origins ?? coverage.independent_origins} distinct origins · ${current.source_counts.unavailable} unavailable · ${current.source_counts.reserves} reserves. Count and origin checks do not establish relevance or truth.`),
          ...coverage.issues.map(issue => el("p", {}, issue)),
          coverage.decision === "continue_limited" && el("p", {}, `Limited coverage accepted: ${coverage.reason}`)));
      }
      if (inventory.notes?.length) {
        const budget = current.search_budget;
        const notes = inventory.notes.map(note => note.includes("Search request limit") ?
          `Saved discovery note: some queries were omitted by this run’s search cap. ${budget.omitted_queries.length ? `${budget.omitted_queries.length} of ${budget.planned_queries.length} planned initial queries were skipped. ` : ""}This run has used ${budget.used} of ${budget.limit} allowed search requests. These are local run limits; your SerpApi account quota is separate. Viewing this note makes no new searches. Raise the cap and rerun Discover to revisit omitted queries.` : note);
        contents.push(el("div", {class: "notice amber"}, ...notes.map(note => el("p", {}, note))));
      }
      // Newer runs do not count these sources, and the coverage issues above name each one.
      if (stageIndex === 2 && current.source_counts.short && current.manifest.schema_version < 4) contents.push(el("div", {class: "notice amber"},
        el("strong", {}, `${current.source_counts.short} of ${current.source_counts.usable} usable sources ${current.source_counts.short === 1 ? "has" : "have"} very little text`),
        el("p", {}, "A cookie banner, login wall, or catalogue page still counts as usable. Check the marked sources below before you approve.")));
      contents.push(...inventory.sources.map(source => el("article", {class: "source-card"}, el("div", {class: "pills"}, pill(sourceLabel(source), ["failed", "unavailable"].includes(source.status) ? "red" : ["read", "partial"].includes(source.status) ? "teal" : "amber"),
        stageIndex === 2 && current.source_text[source.id]?.short && pill(current.source_text[source.id].usable ? "Very little text" : "Very little text · not counted", "amber"), el("span", {class: "muted mono"}, source.id)),
        el("h3", {}, source.title), externalLink(source.location, source.location),
        stageIndex === 1 && snippet(source), source.note && el("p", {class: "muted"}, source.note),
        stageIndex === 2 && extractedText(current.source_text[source.id]),
        stageIndex === 2 && current.files.some(file => file.path === `03_read/texts/${source.id}.md`) && button("Inspect extracted text →", () => {
          const file = current.files.find(file => file.path.startsWith("03_read/texts/") && file.path.includes(source.id));
          if (file) loadArtifact(file.path); else toast("No extracted text is available for this source.");
        }, "button quiet small"))));
      if (stageIndex === 2 && inventory.sources.some(source => source.status === "partial")) contents.push(el("p", {class: "muted"},
        `Word matching chose which segments Evidence sees, and it can miss a passage that uses different words. Open a source's text to see what was left out${canPin() ? " and add it" : ""}.`));
      if (stageIndex === 1) {
        contents.push(el("div", {class: "notice"}, "Search snippets are discovery metadata. Evidence is extracted only after source pages have been read."));
        if (inventory.candidates?.length) contents.push(el("h3", {}, `${inventory.candidates.length} reserve candidates`), el("p", {class: "muted"}, "Read tries these in order when coverage is insufficient, within the download and source caps. Ranking is a heuristic for review."),
          ...inventory.candidates.map(source => el("article", {class: "source-card"}, el("h3", {}, source.title), externalLink(source.location, source.location), snippet(source), el("p", {class: "muted"}, source.rank_reason))));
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
    contents.push(...summary.evidence.items.map(item => {
      const check = validation?.items.find(record => record.id === item.id);
      return el("article", {class: "evidence-card", id: item.id},
        el("div", {class: "pills"}, pill(item.id, check?.valid === false ? "red" : "teal"), pill(item.kind), check && pill(check.valid ? "Quote found in source · claim not checked" : "Citation correction required", check.valid ? "" : "red")),
        el("h3", {}, item.claim), el("blockquote", {}, item.excerpt),
        el("p", {class: "muted"}, `From ${sourceName(item.source_id)} `, el("span", {class: "mono"}, `(${item.source_id}, ${item.segment_id})`)), item.explanation && el("p", {class: "muted"}, item.explanation),
        check?.valid === false && el("div", {class: "notice amber"},
          el("strong", {}, "Compare with the cited source segment"),
          el("p", {}, check.segment_text || "The cited source or segment is missing. Choose an existing source/segment or remove this item."),
          el("p", {}, "Copy an exact contiguous passage only if it supports the claim. Remove unsupported evidence and record the gap; do not change source text to fit a quotation.")),
        check?.segment_text && button("Inspect source text", () => loadArtifact(check.source_path), "button small"));
    }));
    if (summary.evidence.gaps.length) contents.push(el("h3", {}, "Unanswered questions & limitations"), el("ul", {}, summary.evidence.gaps.map(text => el("li", {}, text))));
    if (summary.evidence.followup_queries.length) contents.push(el("div", {class: "notice amber"}, "Proposed follow-up queries: ", summary.evidence.followup_queries.join("; "),
      current.guardrails && current.manifest.semantic_round >= current.manifest.settings.limits.followup_rounds ? ". The follow-up allowance is already used; these remain open questions. Approving this Evidence proceeds to Draft." : ". Discovery runs again only when the single follow-up round and budgets are available."));
  } else if (stageIndex === 5 && summary.audit?.semantic_review) {
    const audit = summary.audit;
    contents.push(el("div", {class: `notice ${audit.mechanical_issues.length ? "red" : ""}`},
      el("strong", {}, audit.mechanical_issues.length ? "Citation issues found" : "Mechanical citation checks passed"), el("p", {}, `${audit.citation_count} citation markers · ${audit.evidence_count} evidence records`)),
      ...audit.mechanical_issues.map(text => el("p", {}, text)), el("h3", {}, "Semantic review · advisory"), el("p", {}, audit.semantic_review.summary),
      ...audit.semantic_review.issues.map(issue => el("div", {class: `notice ${issue.severity === "error" ? "red" : "amber"}`}, issue.description)),
      el("h3", {}, "Limits of this report"), el("ul", {}, audit.limitations.map(text => el("li", {}, text))));
  } else if (stageIndex === 4 && stage.files.some(file => file.path.endsWith("draft.md"))) {
    contents.push(el("div", {class: "notice"}, "Select a marker such as [E1] to compare that sentence with its evidence. Verify checks that every marker exists; judging whether the evidence supports the sentence is up to you."),
      current.draft ? markdown(current.draft.content, {path: "05_draft/draft.md", traceability: current.draft.traceability}) :
        button("Read the draft →", () => loadArtifact("05_draft/draft.md"), "button"));
  }
  if (!contents.length) contents.push(el("div", {class: "empty"}, el("span", {class: "status-spinner"}), el("p", {}, "This stage is preparing its handoff. Saved artifacts will appear as work finishes.")));
  if (stage.status !== "queued") contents.push(el("h3", {}, "Authoritative handoff"), el("div", {class: "file-list"}, ...stage.handoffs.filter(path => current.files.some(file => file.path === path)).map(path =>
    button(path.split("/").at(-1) + (current.editable.includes(path) ? " · editable" : ""), () => loadArtifact(path), "file-button"))));
  contents.push(el("div", {class: "context-label"}, "◇", "ICM contract: ", el("code", {}, `stages/${stage.id}/CONTEXT.md`)));
  panel.replaceChildren(...contents);
}
function snippet(source) {
  return source.snippet && el("p", {}, el("span", {class: "muted"}, "Search snippet: "), source.snippet);
}
function extractedText(text) {
  if (!text?.characters) return null;
  return [el("p", {class: "muted"}, `${text.characters.toLocaleString()} characters available to Evidence${text.pinned.length ? ` · ${text.pinned.length} added by you` : ""}`),
    text.short && el("blockquote", {class: "source-opening"}, text.opening, text.characters > text.opening.length && "…")];
}
function canPin() {
  return current.manifest.schema_version >= 4 && current.editable.includes("03_read/sources.json");
}
// A saved segment says whether Evidence sees it. At the Read gate the reviewer can add one.
function segmentMarker(id, view) {
  const marker = el("div", {id, class: "source-marker"}, `Normalized segment ${id}`);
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
    toast(add ? `Evidence will see ${id}. Another segment may have been left out to make room.` : `${id} is no longer added by you. Ranking decides whether Evidence sees it.`);
    await refresh(true);
  } catch (error) { toast(error.message, true); }
  finally { busy = false; renderRun(); }
}
function sourceLabel(source) {
  if (source.http_status === 403 || /HTTP 403/.test(source.note || "")) return "Access denied (403)";
  if (source.status === "partial") return source.total_segments ? `Downloaded · ${source.selected_segments}/${source.total_segments} segments selected` : "Downloaded · context selected";
  return ({read: "Downloaded", discovered: "Selected candidate", temporary_error: "Temporary download failure", unsupported: "Unsupported text", unavailable: "Unavailable", failed: "Processing error", duplicate: "Duplicate content"})[source.status] || source.status;
}
async function loadArtifact(path) {
  if (!navigateAway()) return;
  editing = dirty = false; markdownView = "rendered"; reportVersion = "revised"; tab = path === "report.md" ? "report" : "artifacts"; artifact = null;
  const artifactStage = current.stages.findIndex(stage => path.startsWith(stage.id + "/"));
  if (artifactStage >= 0) stageIndex = artifactStage;
  const run = selected, ticket = ++artifactTicket; renderRun();
  try {
    const result = await api(`/api/runs/${encodeURIComponent(run)}/artifact?path=${encodeURIComponent(path)}`);
    if (ticket !== artifactTicket || run !== selected) return;
    artifact = result; renderRun();
  } catch (error) { if (ticket === artifactTicket) toast(error.message, true); }
}
function openReport() { return loadArtifact("report.md"); }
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
    el("h2", {id: "citation-title"}, `Evidence ${id}`),
    el("p", {}, item.claim || "Missing evidence record"),
    el("div", {class: "pills"}, pill(item.kind || "unknown"), pill(item.valid ? "Quote found in source · claim not checked" : "Citation needs review", item.valid ? "" : "red")),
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
      el("p", {class: "mono"}, source.id), el("p", {}, source.note || "Source text processed."),
      el("div", {class: "action-row"}, ...source.evidence_ids.map(id => button(id, () => openCitation(id), "button small"))))));
}
function renderArtifact(panel) {
  const files = tab === "report" ? [] : current.files.filter(file => file.path.startsWith(current.stages[stageIndex].id + "/"));
  const nodes = [el("div", {class: "file-list"}, ...files.map(file => {
    const chip = button(fileLabel(file.path), () => loadArtifact(file.path), `file-button${artifact?.path === file.path ? " active" : ""}`);
    chip.title = file.path; return chip;
  }))];
  if (!artifact) {
    nodes.push(el("div", {class: "empty"}, el("p", {}, files.length ? "Choose a handoff or supporting artifact above." : tab === "report" ? "Loading report…" : "No artifacts have been saved for this stage yet.")));
    panel.replaceChildren(...nodes); return;
  }
  const view = readingView(), isReport = artifact.path === "report.md";
  const controls = el("div", {class: "action-row"});
  if (editing) {
    controls.append(button("Cancel edit", () => { if (!navigateAway()) return; editing = dirty = false; renderPanel(); }, "button small"),
      button("Validate & save", saveArtifact, "button primary small", busy));
  } else if (artifact.editable && !artifact.truncated) controls.append(button("Edit handoff", () => { editing = true; renderPanel(); $("#artifact-editor").focus(); }, "button small", busy));
  if (!editing && artifact.path.endsWith(".md")) controls.append(button(markdownView === "rendered" ? "Show Markdown source" : "Show rendered view", () => {
    markdownView = markdownView === "rendered" ? "source" : "rendered"; renderRun();
  }, "button small"));
  if (artifact.revision) controls.append(button(reportVersion === "revised" ? "View original report" : "View editorial revision", () => {
    reportVersion = reportVersion === "revised" ? "original" : "revised"; markdownView = "rendered"; renderRun();
  }, "button small"));
  const download = (content, name) => {
    const url = URL.createObjectURL(new Blob([content], {type: artifact.path.endsWith(".md") ? "text/markdown;charset=utf-8" : "text/plain;charset=utf-8"}));
    const link = el("a", {href: url, download: name}); link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  controls.append(button(artifact.path.endsWith(".md") ? "Download Markdown" : "Download", () => download(view.raw, view.path.split("/").at(-1)), "button small"));
  if (!artifact.revision && artifact.presentation) controls.append(button("Download reading copy", () => download(artifact.presentation.content, "report.reading.md"), "button small"));
  nodes.push(el("div", {class: "artifact-toolbar"}, el("span", {class: "artifact-path mono"}, view.path), controls));
  if (artifact.truncated) nodes.push(el("p", {class: "notice amber"}, "Preview limited to 200,000 characters. Open the full artifact in the run directory."));
  if (editing) {
    nodes.push(el("p", {class: "notice"}, "Save validates this handoff before writing it. Approval records the edit and reloads it for the next stage. Keep record IDs and source segment markers intact."),
      el("label", {class: "sr-only", for: "artifact-editor"}, "Handoff content"));
    const editor = el("textarea", {id: "artifact-editor", class: "artifact-editor", spellcheck: "false", oninput: () => {
      dirty = true; document.querySelectorAll(".review-controls button").forEach(control => { control.disabled = true; });
    }});
    editor.value = artifact.content; nodes.push(editor);
  } else if (artifact.path.endsWith(".md") && markdownView === "rendered") {
    if (view.note) nodes.push(el("p", {class: "notice"}, view.note));
    if (isReport && view.traceability) nodes.push(reportGuide(view.traceability));
    nodes.push(markdown(view.content));
    if (isReport && view.traceability) nodes.push(reportSources(view.traceability));
  }
  else nodes.push(el("pre", {class: "artifact-code"}, view.raw));
  panel.replaceChildren(...nodes);
}
async function saveArtifact() {
  if (busy) return; busy = true;
  try {
    artifact = await api(`/api/runs/${encodeURIComponent(selected)}/artifact`, {path: artifact.path, content: $("#artifact-editor").value, expected_sha256: artifact.sha256});
    editing = dirty = false; toast("Handoff validated and saved. Approve it when you’re ready."); await refresh(true);
  } catch (error) { toast(error.message, true); }
  finally { busy = false; if (!editing) renderRun(); }
}
async function confirmRerun(stage, action = "rerun", documentFile = null) {
  if (busy || action === "rerun" && !stage) return;
  const data = current, limits = data.manifest.settings.limits, usage = data.manifest.usage;
  const dialog = $("#rerun-settings");
  const copying = action !== "rerun";
  const suggested = copying ? Math.max(4000, limits.max_output_tokens) : data.diagnostic?.kind === "output_token_limit" ? Math.min(8000, limits.max_output_tokens * 2) : limits.max_output_tokens;
  const form = el("form", {onsubmit: async event => {
    event.preventDefault();
    if (selected !== data.run_id || current.review_token !== data.review_token) { toast("The run changed. Reopen the rerun controls.", true); dialog.close(); return; }
    const values = {max_model_calls: Number($("#rerun-models").value), max_search_calls: Number($("#rerun-searches").value), max_output_tokens: Number($("#rerun-tokens").value)};
    if (copying || data.guardrails) Object.assign(values, {
      target_sources: Number($("#rerun-target").value), max_sources: Number($("#rerun-sources").value),
      max_fetch_calls: Number($("#rerun-fetches").value), candidate_pool: Number($("#rerun-candidates").value)
    });
    dialog.close();
    if (documentFile) await uploadDocument(documentFile, values, data);
    else await runAction(action, stage?.id, values);
  }},
    el("div", {class: "dialog-heading"}, el("span", {class: "eyebrow"}, "Review execution limits"), button("✕", () => dialog.close(), "icon-button")),
    el("h2", {id: "rerun-title"}, copying ? documentFile ? "Add document in a guarded copy" : "Create guarded copy" : `Rerun ${stage.label}`),
    el("p", {}, copying ? "This creates a new run with the approved Scope and saved responses. The original run stays intact. Counters start at zero for the new run; matching saved responses are reused without external calls. Guided review pauses at Discover." : "Earlier revisions will be archived and downstream outputs invalidated. Request counts are cumulative across reruns. This starts a new checkpoint generation and preserves the previous settings."),
    documentFile && el("p", {class: "notice"}, `Document: ${documentFile.name}. Live research sends approved source text to the configured inference service when you advance to Evidence.`),
    el("div", {class: "limits-grid"}, ...[
      ["rerun-models", "Model request cap", limits.model_requests, copying ? 1 : Math.max(1, usage.model_requests), 200],
      ["rerun-searches", "Search request cap", copying ? Math.max(5, limits.search_requests) : limits.search_requests, copying ? 1 : Math.max(1, usage.search_requests), 100],
      ["rerun-tokens", "Output tokens per response", suggested, 256, 8000],
      ...(copying || data.guardrails ? [
        ["rerun-target", "Usable source target", copying ? 3 : limits.target_sources, 1, 50],
        ["rerun-sources", "Distinct source cap", copying ? 8 : limits.sources, 1, 50],
        ["rerun-fetches", "Download attempt cap", copying ? 8 : limits.fetch_requests, copying ? 1 : Math.max(1, usage.fetch_requests), 200],
        ["rerun-candidates", "Candidate pool cap", copying ? 10 : limits.candidate_pool, 1, 200]
      ] : [])
    ].map(([id, label, value, min, max]) => el("div", {}, el("label", {for: id}, label), el("input", {id, type: "number", value, min, max, required: true})))),
    el("p", {class: "muted"}, copying ? "Review the new run's caps. Source count is a coverage target; unsuccessful downloads still consume attempts." : `${usage.model_requests} model requests, ${usage.search_requests} searches, and ${usage.fetch_requests} downloads already used. Raising output tokens changes reply length, not the number of allowed requests.`),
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
  const container = el("span");
  const regex = /\[([^\]]+)\]\(([^)]+)\)|\*\*([^*]+)\*\*|`([^`]+)`|\[(E[1-9]\d*)\]/g;
  let previous = 0, match;
  while ((match = regex.exec(text))) {
    container.append(document.createTextNode(text.slice(previous, match.index)));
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
          container.append(button(match[1], () => openCitation(fragment.toUpperCase()), "artifact-link"));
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
      container.append(known ? button(match[0], () => openCitation(id, view.traceability), "artifact-link") : document.createTextNode(match[0]));
    } else container.append(el(match[3] ? "strong" : "code", {}, match[3] || match[4]));
    previous = regex.lastIndex;
  }
  container.append(document.createTextNode(text.slice(previous))); return container;
}
function markdown(text, view = readingView()) {
  const root = el("div", {class: "markdown"}), lines = text.split("\n"); let i = 0;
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
    if (/^[-*] |^\d+\. /.test(line)) { const list = el(/^\d/.test(line) ? "ol" : "ul"); while (i < lines.length && /^[-*] |^\d+\. /.test(lines[i])) list.append(el("li", {}, inline(lines[i++].replace(/^[-*] |^\d+\. /, ""), view))); root.append(list); continue; }
    if (line.startsWith("> ")) { root.append(el("blockquote", {}, inline(line.slice(2), view))); i++; continue; }
    if (/^---+$/.test(line)) { root.append(el("hr")); i++; continue; }
    const paragraph = [line]; i++; while (i < lines.length && lines[i].trim() && !/^(#|```|\||> |[-*] |\d+\. )/.test(lines[i])) paragraph.push(lines[i++]);
    root.append(el("p", {}, inline(paragraph.join(" "), view)));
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
$("#guide-button").addEventListener("click", () => $("#guide").showModal());
$("#close-guide").addEventListener("click", () => $("#guide").close());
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
