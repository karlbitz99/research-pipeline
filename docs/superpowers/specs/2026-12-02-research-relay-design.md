# Research Relay design

The user chose a straight relay track and authorized implementation details without
further design questions. Rebrand the local dashboard and repository introduction as
**Research Relay**, a memorable athletics-inspired workspace for inspectable research.

## Approaches

Use a straight track above the existing six stage cards. It leaves research and review
controls easy to reach and works on narrow screens. A stadium oval was considered but
would displace the primary work. The user selected the straight track.

## Experience

Clay-red track lanes, a dark stadium-style sidebar, bold athletic typography, a gold
baton, lane numbers, and a checked finish line form the visual identity. The starting
page invites users to take a question to the finish line and try an offline practice run.
Stage names remain Scope, Discover, Read, Evidence, Draft, and Verify.

The baton follows the actual pending stage, independently of the stage being inspected.
It stays with that stage during review or failure, moves backward for follow-up or rerun,
and reaches the finish only when the manifest says complete. Animate actual transitions,
not every poll or click. Opening another run starts at its saved position without a
fictional handoff. Reduced-motion users see immediate position updates. Do not add sound,
external assets, network dependencies, or artificial research delays.

## Constraints and verification

Keep the current vanilla JavaScript/CSS and loopback Python server. Preserve CLI commands,
package identifiers, runtime code, stage contracts, recorded examples, and saved-run
formats. Add a small testable progress model, serve it under the existing CSP, and test
review, failure, follow-up, completion, run switching, and reduced motion. Verify both
desktop and mobile views in the browser and run the existing pytest/Ruff checks.
