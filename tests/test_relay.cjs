"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const relay = () => require("../dashboard/static/relay.js");
const ids = ["01_scope", "02_discover", "03_read", "04_evidence", "05_draft", "06_verify"];
function run(pending = "01_scope", status = "awaiting_review", extra = {}) {
  return {
    run_id: "run-a",
    manifest: {pending_stage: pending, status},
    stages: ids.map((id) => ({id, status: id < pending ? "complete" : id === pending ? "review" : "queued"})),
    jobs: [],
    ...extra,
  };
}

test("a review holds the baton at the pending stage", () => {
  const result = relay().describe(run("03_read"));
  assert.equal(result.leg, 2);
  assert.equal(result.phase, "review");
  assert.equal(result.approved, 2);
});
test("inspecting another stage cannot move the baton", () => {
  assert.equal(relay().describe({...run("04_evidence"), stageIndex: 0}).leg, 3);
});
test("a failure keeps the baton at the failed stage", () => {
  const result = relay().describe(run("04_evidence", "failed"));
  assert.equal(result.leg, 3);
  assert.equal(result.phase, "failed");
});
test("a queued job does not claim that a leg is running", () => {
  assert.equal(relay().describe(run("02_discover", "running", {jobs: [{status: "queued"}]})).phase, "queued");
});
test("an executing job runs even while its prior review manifest is saved", () => {
  assert.equal(relay().describe(run("02_discover", "awaiting_review", {jobs: [{status: "running"}]})).phase, "running");
});
test("six prior approvals do not finish a new follow-up round", () => {
  const data = run("02_discover");
  data.stages = ids.map((id) => ({id, status: "complete"}));
  assert.equal(relay().describe(data).leg, 1);
  assert.equal(relay().describe(data).phase, "review");
});
test("only a completed manifest carries the baton over the finish line", () => {
  const result = relay().describe(run(null, "complete"));
  assert.equal(result.leg, 6);
  assert.equal(result.phase, "complete");
});
test("follow-up returns from Evidence to Discover", () => {
  const before = relay().describe(run("04_evidence"));
  const after = relay().describe(run("02_discover"));
  assert.equal(relay().handoff(before, after), "return");
});
test("approval passes the baton forward", () => {
  assert.equal(relay().handoff(relay().describe(run()), relay().describe(run("02_discover"))), "forward");
});
test("final approval has its own finish transition", () => {
  assert.equal(relay().handoff(relay().describe(run("06_verify")), relay().describe(run(null, "complete"))), "finish");
});
test("polling and view changes do not repeat a handoff", () => {
  const before = relay().describe(run());
  assert.equal(relay().handoff(before, relay().describe(run("01_scope", "running"))), null);
});
test("switching runs never invents a baton pass", () => {
  const before = relay().describe(run());
  const after = relay().describe(run("05_draft", "running", {run_id: "run-b"}));
  assert.equal(relay().handoff(before, after), null);
  assert.equal(relay().handoff(null, after), null);
});
test("reduced motion keeps the real position without an animation", () => {
  const before = relay().describe(run());
  const after = relay().describe(run("02_discover"));
  assert.equal(after.leg, 1);
  assert.equal(relay().handoff(before, after, true), null);
});
test("the starting view is a preview rather than a running research task", () => {
  const result = relay().describe(null);
  assert.equal(result.phase, "preview");
  assert.equal(result.approved, 0);
});
test("export holds the last approved leg until the completed manifest is saved", () => {
  const data = run(null, "running");
  data.manifest.reviews = [{stage: "06_verify", generation: 1}];
  data.manifest.generation = 1;
  data.stages = ids.map(id => ({id, status: "complete"}));
  assert.equal(relay().describe(data).leg, 5);
});
test("routing after Evidence approval does not invent a Draft leg", () => {
  const data = run(null, "running");
  data.manifest.reviews = [{stage: "04_evidence", generation: 1}];
  data.manifest.generation = 1;
  assert.equal(relay().describe(data).leg, 3);
});
test("a new rerun generation starts at its entry stage, not an old approval", () => {
  const data = run(null, "running");
  data.manifest = {...data.manifest, generation: 2, entry_stage: "05_draft", reviews: [{stage: "06_verify", generation: 1}]};
  assert.equal(relay().describe(data).leg, 4);
});
test("a saved running manifest without an active worker is interrupted", () => {
  const result = relay().describe(run("05_draft", "running"));
  assert.equal(result.leg, 4);
  assert.equal(result.phase, "interrupted");
});
test("reduced motion skips the animation but reports the real handoff", () => {
  const before = relay().describe(run());
  const after = relay().describe(run("06_verify"));
  assert.deepEqual(relay().presentation(before, after, true), {
    pass: "forward", animate: false,
  });
});
test("opening a saved later leg never shows a fictional pass", () => {
  const after = relay().describe(run("06_verify"));
  assert.deepEqual(relay().presentation(null, after, false), {
    pass: null, animate: false,
  });
});
test("stable polling leaves the track alone", () => {
  const before = relay().describe(run("03_read"));
  assert.deepEqual(relay().presentation(before, relay().describe(run("03_read")), false), {
    pass: null, animate: false,
  });
});
function lapFor(pending, rounds, extra = {}) {
  const data = run(pending, "awaiting_review", {guardrails: true, ...extra});
  Object.assign(data.manifest, rounds);
  return relay().describe(data).lap;
}
test("an evidence follow-up explains why the approved count dropped", () => {
  for (const stage of ["02_discover", "03_read", "04_evidence"])
    assert.match(lapFor(stage, {semantic_round: 1, acquisition_round: 0}), /^Follow-up lap/);
});
test("source recovery explains its own shorter lap", () => {
  assert.match(lapFor("02_discover", {semantic_round: 0, acquisition_round: 1}), /^Extra lap for sources/);
  assert.equal(lapFor("04_evidence", {semantic_round: 0, acquisition_round: 1}), "");
});
test("a first pass, a rerun with reset rounds, and later legs show no lap message", () => {
  assert.equal(lapFor("02_discover", {semantic_round: 0, acquisition_round: 0}), "");
  assert.equal(lapFor("02_discover", {generation: 2, semantic_round: 0, acquisition_round: 0}), "");
  assert.equal(lapFor("05_draft", {semantic_round: 1, acquisition_round: 1}), "");
});
test("runs on the original runtime use their single round counter", () => {
  assert.match(lapFor("02_discover", {round: 1}, {guardrails: false}), /^Follow-up lap/);
  assert.equal(lapFor("02_discover", {round: 0}, {guardrails: false}), "");
});
test("each leg has its own runner, and exactly one holds the baton", () => {
  for (const data of [null, run(), run("04_evidence"), run("04_evidence", "running"), run("03_read", "failed"), run(null, "complete")]) {
    const team = relay().team(relay().describe(data));
    assert.equal(team.length, 6);
    assert.equal(team.filter(member => member.baton).length, 1);
  }
});
test("at review the runner reaches the exchange zone and the next one waits to receive", () => {
  const team = relay().team(relay().describe(run("04_evidence")));
  assert.deepEqual(team.map(member => member.pose), ["done", "done", "done", "handoff", "receive", "stand"]);
  assert.equal(team[3].baton, true);
  assert.equal(team[3].percent, team[4].percent);
  assert.ok(team[3].order < team[4].order);
});
test("the runner with the baton runs its leg while the stage works", () => {
  const team = relay().team(relay().describe(run("02_discover", "awaiting_review", {jobs: [{status: "running"}]})));
  assert.equal(team[1].pose, "run");
  assert.equal(team[1].spot, "middle");
  assert.equal(relay().team(relay().describe(run("02_discover", "failed")))[1].pose, "hold");
});
test("a follow-up sends later runners back to the start of their legs", () => {
  const team = relay().team(relay().describe(run("02_discover")));
  assert.deepEqual(team.slice(2).map(member => member.spot), ["home", "home", "home", "home"]);
});
test("the whole team celebrates a finished relay", () => {
  const team = relay().team(relay().describe(run(null, "complete")));
  assert.ok(team.every(member => member.pose === "cheer"));
  assert.equal(team[5].baton, true);
});
