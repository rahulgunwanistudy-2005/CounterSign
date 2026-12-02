# Design

**Idea.** A countersigned paper. Cool bond paper, signing-blue ink, a ruled ledger with a double rail, and a seal that stamps only when every check has passed.

**One bold thing.** The seal and the ledger rail. Everything else stays quiet.

## Type

| Role | Face | Size and line height |
| --- | --- | --- |
| Headings | Instrument Serif | 24 to 76 px, 1.02 to 1.2 |
| Text and controls | Instrument Sans | 16 px, 1.5 |
| Hashes and ids | IBM Plex Mono | 13 px, 1.5 |

Fonts are bundled, so no page calls a font server.

## Color

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| paper | `#f2f3f0` | `#161a22` | page |
| panel | `#fbfbf9` | `#1e232d` | receipts and cards |
| ink | `#1d2230` | `#e9e7df` | text |
| ink-2 | `#4d5464` | `#b3b6bd` | quiet text |
| rule | `#c9ccc6` | `#3a4150` | lines |
| edge | `#767c88` | `#858c9b` | control borders |
| accent | `#1e40a8` | `#9db8ff` | actions, the live rail, focus |
| wash | `#e6eaf5` | `#252d40` | notices |
| pass | `#1c6138` | `#8fd0a4` | a check passed |
| fail | `#a02c22` | `#ffa79e` | a check failed |

Green and red mean passed and failed, and always come with a word. A hold is not a failure, so it stays neutral.

## Layout

- Spacing: 4, 8, 12, 16, 24, 32, 48, 64, 96 px. Outer width 1240 px, text at most 66 characters wide.
- Corners: 4 px on controls, 8 px on panels. No shadows.
- One column on phones, next action first. Tables become stacked rows. Checked at 360, 768 and 1440 px.
- Targets are at least 44 px. Focus is a 2 px outline.

## Motion

Only three things move: checks appear as they finish, the seal stamps once, and new ledger entries fade into the rail. With reduced motion the final state shows at once.

## Charts

Payout times share one axis, with the 7 day hold marked. Each bar has its number beside it. Color is never the only signal.

## Words

Short sentences. Buttons say what happens. Errors say what to do next. No em dashes. Simulated results always carry the label "Stripe test-mode simulated outcome".

## Never

Purple gradients, glass panels, emoji headings, rows of identical cards, all-caps labels over headings, fake logos or quotes, stock art, stacked shadows, count-up numbers.

## Reviews

Design and accessibility reviews ran on Dec 2. Fixed: the seal sat below the fold, phone tables hid columns, the receipt title came second on phones, a "network unknown" label, a missing icon, and Stripe field names shown as evidence names. Automatic accessibility checks run on every page in both themes in CI. Lighthouse scores are in [RESULTS.md](../evals/RESULTS.md). A screen reader pass by a person is still to do.
