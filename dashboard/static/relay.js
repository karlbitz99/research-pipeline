/* Progress comes from saved workflow state, never from the stage a reader selects. */
"use strict";
const ResearchRelay = (() => {
  const names = ["Scope", "Discover", "Read", "Evidence", "Draft", "Verify"];
  function describe(data) {
    if (!data) return {runId: null, leg: 0, phase: "preview", approved: 0,
      title: "Six legs. One clearer answer.", detail: "A good handoff makes the next discovery possible."};
    const {manifest, stages, jobs = []} = data;
    const approved = stages.filter(stage => stage.status === "complete").length;
    if (manifest.status === "complete") return {runId: data.run_id, leg: 6, phase: "complete", approved,
      title: "Across the finish line.", detail: "All six handoffs approved. Your report is ready to read."};
    let leg = stages.findIndex(stage => stage.id === manifest.pending_stage);
    // Approval clears pending_stage before routing. Do not guess that route from files:
    // Evidence may return to Discover, and Verify may still be exporting the report.
    const entry = Math.max(0, stages.findIndex(stage => stage.id === manifest.entry_stage));
    if (leg < 0) {
      const reviewed = (manifest.reviews || []).filter(review =>
        review.generation === manifest.generation && stages.findIndex(stage => stage.id === review.stage) >= entry).at(-1);
      leg = reviewed ? stages.findIndex(stage => stage.id === reviewed.stage) : entry;
    }
    if (leg < 0) leg = 0;
    const job = jobs.find(item => ["running", "queued"].includes(item.status));
    const phase = job?.status || ({awaiting_review: "review", failed: "failed", running: "interrupted"})[manifest.status] || "ready";
    const detail = {
      review: "Your handoff. Review the work, then pass the baton.",
      failed: "Baton held safely. Check the issue before restarting this leg.",
      queued: "Waiting for the track. This leg has not started yet.",
      running: "On the move. The next handoff is taking shape.",
      interrupted: "Baton held safely. Execution stopped; inspect this leg and retry when ready.",
      ready: "On your marks. The next leg is ready.",
    }[phase];
    return {runId: data.run_id, leg, phase, approved, title: `Baton at ${names[leg]}`, detail, lap: lap(data, leg)};
  }
  // A follow-up reopens approved stages, so the count falls. Say why, or it reads as lost work.
  function lap({manifest, guardrails}, leg) {
    const followup = guardrails ? manifest.semantic_round > 0 : manifest.round > 0;
    if (followup && leg >= 1 && leg <= 3) return "Follow-up lap: Discover, Read, and Evidence run again to look for more evidence, so the count drops back. Earlier approvals stay saved.";
    if (manifest.acquisition_round > 0 && leg >= 1 && leg <= 2) return "Extra lap for sources: Discover and Read run again, so the count drops back. Earlier approvals stay saved.";
    return "";
  }
  function handoff(previous, next, reducedMotion = false) {
    if (reducedMotion || !previous || !next.runId || previous.runId !== next.runId || previous.leg === next.leg) return null;
    if (next.phase === "complete") return "finish";
    return next.leg < previous.leg ? "return" : "forward";
  }
  function presentation(previous, next, reducedMotion = false) {
    const pass = handoff(previous, next);
    return {pass, animate: Boolean(pass) && !reducedMotion};
  }
  // Runner i runs leg i. It waits at the start of its leg, runs while its stage works, and reaches
  // the next exchange zone when the work is ready for review. Approval hands the baton on.
  // Positions are a share of the track plus a few pixels, so runners meet inside each zone.
  const LEG = 100 / 6;
  function spot(kind, i) {
    if (kind === "home") return {spot: kind, percent: i * LEG, offset: i ? 16 : 24};
    if (kind === "middle") return {spot: kind, percent: (i + .5) * LEG, offset: 0};
    return {spot: kind, percent: (i + 1) * LEG, offset: i === 5 ? -40 : -16};
  }
  function team({leg, phase}) {
    return names.map((name, i) => {
      let pose, place;
      if (phase === "preview") [pose, place] = [i ? "stand" : "set", "home"];
      else if (phase === "complete") [pose, place] = ["cheer", "out"];
      else if (i < leg) [pose, place] = ["done", "out"];
      else if (i > leg) [pose, place] = [phase === "review" && i === leg + 1 ? "receive" : "stand", "home"];
      else {
        pose = {review: "handoff", running: "run", queued: "run", failed: "hold", interrupted: "hold"}[phase] || "set";
        place = {handoff: "out", set: "home"}[pose] || "middle";
      }
      const at = spot(place, i);
      return {name, pose, ...at, order: at.percent + at.offset / 100,
        baton: phase === "complete" ? i === 5 : phase === "preview" ? i === 0 : i === leg};
    });
  }
  return {describe, handoff, presentation, team};
})();
if (typeof module !== "undefined" && module.exports) module.exports = ResearchRelay;
