# Research Relay Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan in this session.

**Goal:** Rebrand the local research dashboard and show an animated baton following real stage progress.

**Architecture:** Keep the current server and DOM rendering. A small `ResearchRelay`
JavaScript module derives progress and handoff decisions from server state; the dashboard
renders and animates it. No research runtime or saved format changes are needed.

**Tech Stack:** Python 3.11, vanilla JavaScript/CSS, pytest, Node's built-in test runner.

**Spec:** `docs/superpowers/specs/2026-12-02-research-relay-design.md`

## Global Constraints

- No external assets, new dependencies, sound, or artificial research delays.
- Baton follows pending stage, never the inspected stage; only complete manifests finish.
- Preserve CLI commands, package identifiers, runtime code, and saved-run formats.
- Honor reduced motion and keep all stage and review controls keyboard accessible.
- Work in the supplied checkout; leave changes uncommitted for user review.

## Review Focus

- Follow-up and rerun can return the baton to an earlier stage.
- Viewing an older stage must not move the baton or repeat a handoff.
- A queued job must not claim execution has started.
- Opening another run and reduced motion must not animate a fictional transition.
- Track labels and controls must remain usable at 390px viewport width.

## Task 1: Progress model and dashboard integration

**Files:** Create `dashboard/static/relay.js`, `tests/test_relay.cjs`, and
`tests/test_relay_ui.py`; modify `dashboard/static/app.js`, `dashboard/static/index.html`,
`dashboard/static/styles.css`, `dashboard/server.py`, and `tests/test_dashboard.py`.

**Interfaces:** `ResearchRelay.describe(data)` returns run ID, leg, phase, approved count,
and readable status. `ResearchRelay.handoff(previous, next, reducedMotion)` returns a
forward, return, or finish transition only for an actual change within one run.

- [x] Write literal state tests for the five review-focus cases and each lifecycle state.
- [x] Run `node --test tests/test_relay.cjs`; expect missing progress module failures.
- [x] Implement the pure state model and route its script with the existing CSP.
- [x] Rebrand the shell, add the track and baton, and animate actual changes after render.
- [x] Run Node tests and focused dashboard pytest; expect all checks to pass.

## Task 2: Documentation and verification

**Files:** Modify `README.md` and `docs/dashboard.md`.

- [x] Document the Research Relay name, review handoffs, return trips, and reduced motion.
- [x] Run full pytest, Ruff, JavaScript syntax checks, and `git diff --check`.
- [x] Use the local browser to verify demo review/approval, stage inspection, and mobile layout.
- [x] Obtain a fresh code review; resolve material findings and report verified results.

## Verification record

- Initial RED: all 14 Node tests failed because the new module was absent; the HTTP
  regression failed because `/relay.js` was not served.
- Final model checks: 21 Node tests passed. Seven added RED-to-GREEN regressions cover
  null-pending routing/export, rerun generations, interrupted workers, and scroll policy.
- Focused dashboard checks: 72 passed. Full suite: 172 passed, with the existing optional
  PySocks dependency warning. Ruff, JavaScript syntax, and whitespace checks passed.
- `scripts/check_submission.py` passed: both synthetic topics completed and reports
  replayed byte-identically with no external requests; `.checks/submission.json` records it.
- Browser: completed the architecture demo through all six reviews; verified independent
  stage inspection, the finish line, 1440px desktop and 390px mobile, no page overflow,
  no console errors, and preservation of horizontal track position across panel renders.
- Review found three material edge cases; all were reproduced and fixed with regressions.
  Browser inspection additionally caught offscreen handoffs and scroll reset during DOM
  reparenting; approval now reveals the track and restores its horizontal position.
- Restarted the original idle dashboard on port 8765 with its existing `.env`; the
  Research Relay title and enabled live-research control were verified without paid calls.
