# Research Relay design system

Rules for changing the dashboard in `dashboard/static/`. The tokens themselves are at the top
of `styles.css`, which is the source of truth.

## Idea

Research is a relay. The question is the baton, each stage runs a leg, and you hold every
exchange. The look borrows from a running track: clay, gold, forest green, and painted lines.

## Constraints

- Plain HTML, CSS, and JavaScript. No build step, framework, web font, or remote asset.
- The server's content security policy blocks inline scripts and `style` attributes. Set
  changing values with `node.style.setProperty()`.
- The server serves only `/`, `/app.js`, `/relay.js`, and `/styles.css`. Draw icons as inline
  SVG with `icon()`; don't use emoji.
- Build text with `el()`, never `innerHTML`. Source and model text is untrusted.
- The dashboard stays outside `src/research_pipeline/`, so changes here never affect saved runs.

## Voice

| Where | Tone |
| --- | --- |
| Start page, track, finish | Playful, short, athletic |
| Review buttons, errors, limits, costs | Plain and exact. No metaphor beyond the button name |
| Evidence and reports | Neutral. Never imply that a matched quote proves a claim |

Keep button names stable, because the guides use them: **Try demo**, **Approve & pass baton**,
**Approve & finish**, **Edit handoff**, **Validate & save**, **Read report**.

## Color

Raw colors are primitives such as `--clay-600`. Components use semantic tokens such as
`--action`, and `light-dark()` gives each token its light and dark value. Brand artwork
(the runners, baton, track, and sidebar) may use fixed colors. The six runners share one team
kit and differ by hair and skin tone; keep them clear of the follow-up colors `--f1`…`--f6`,
which mean a question.

| Token | Use |
| --- | --- |
| `--action` | The one main action in view |
| `--accent` | Selected leg or tab, small headings |
| `--link` | Links and citations |
| `--ok`, `--warn`, `--bad`, `--info` | Status only, always with words or an icon |
| `--baton` | Where the work is, and New research |
| `--quote` | Words copied from a source |

Text needs a contrast of at least 4.5:1, or 3:1 when large. Input borders and focus rings need
3:1. Check both appearances after any color change.

## Type

| Family | Use |
| --- | --- |
| `--font-ui`, sans serif | The tool talking |
| `--font-read`, serif | Research text: quotes and reports |
| `--font-display`, condensed italic | Brand moments: name, hero, track headline, leg numbers |
| `--font-mono` | File names, IDs, JSON |

All fonts are already on the computer, so the display face varies by system. The smallest text
is 12px.

## Components

- **Track:** `relay.js` reads saved state and decides where each runner stands, its pose, and
  who holds the baton (`team()`); `styles.css` draws the poses. Never move a runner to suggest
  progress that has not been saved. Selecting a leg only changes what you are reading. A runner
  shows its running stride only while it is moving or its stage is working, and the start-page
  runner stops after a few strides, so nothing loops in view for long.
- **Action bar:** one filled button at most. Rerun is quiet and sits apart. While editing, the
  bar holds only the editing actions, so nothing can be approved by mistake.
- **Forms:** visible labels, errors beside the save button, and typed text kept after an error.
- **Meters:** requests used against a cap, always with the numbers.
- **Dialogs:** Escape closes them and focus returns to the control that opened them.
- **Page updates:** the page redraws while work runs. Give buttons a stable `data-key` so
  `keepFocus()` can restore focus. Approval keys include the stage and round, so focus never
  lands on the next stage's approval.

## Layout and motion

Breakpoints are 1240px (side column moves below), 820px (sidebar becomes a top bar), and 620px
(phone). Nothing may scroll sideways at 320px, except wide tables and code inside their own
box. Controls are at least 24px, and main buttons 44px tall. Motion shows a real change of
stage and is off when the system asks for reduced motion.

## Before you finish a change

1. Run `node --check dashboard/static/app.js` and `node --test tests/test_relay.cjs`.
2. Look at the start page, a run at review, and a finished report at 375px and 1440px, in both
   appearances.
3. Tab through each page. Every control needs a visible ring, clear of the action bar.
4. Update [the dashboard guide](dashboard.md) if a label or behavior changed.
