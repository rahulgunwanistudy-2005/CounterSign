# Design

**Idea.** The duplicate copy of an Indian shop bill. A pink carbon slip with a perforated edge, violet carbon ink, and a rubber stamp that lands once the rule has decided. A case is a bill the buyer and the creator both keep a copy of.

**One bold thing.** The slip and its stamp. Everything around them stays quiet: white panels on a cool grey page, one ink colour, no gradients.

## Type

| Role | Face | Size |
| --- | --- | --- |
| Headings and text | Anek Latin (Ek Type), variable width. A second family file carries ₹ | 17 px body on a 1.25 scale, headings up to 4.1 rem |
| Hashes, ids and code | IBM Plex Mono | 0.85 rem |

Both fonts are under the SIL Open Font License and bundled through Fontsource, so no page calls a font server. Plex Mono is only for things a person might compare character by character.

## Colour

| Token | Value | Use |
| --- | --- | --- |
| page | `#f1f3f6` | page background |
| surface | `#ffffff` | panels and tables |
| ink | `#1c1f33` | text |
| muted | `#5a6074` | quiet text, 6.25:1 on white and 5.62:1 on the page |
| rule | `#d3d8e1` | lines |
| carbon | `#3b3f8f` | actions, links, focus, the carbon ink on the slip and the Refunded stamp (7.18:1 on the slip) |
| slip | `#f8dde5` | the duplicate bill |
| final | `#2d6a4c` on `#e3f0e8` | Kept final, a check passed (5.46:1) |
| review | `#87580b` on `#f6ecd8` | waiting for a person (5.22:1) |
| danger | `#a3262a` | a check failed, an error |

Every text pair meets WCAG AA. Axe runs on five pages in the browser tests.

## Words

- Plain sentences in sentence case. No all caps, no eyebrow labels above headings, no arrows or mid-dots as separators, no em dashes.
- Say what happened and to whom: "Refunded ₹1,499 from Pixel Patch Studio's held payout", not "Resolution processed".
- Every simulated payment says "Razorpay simulator". Every page carries the disclosure in the footer.

## Motion

Two movements, both off when the reader asks for reduced motion:

- The stamp lands on the slip when a verdict arrives, once.
- The spinner on a step that is running.

## Layout

A 1120 px page, text measured at 64 characters. The case page reads top to bottom in the order the agents work: the trace, the slip, the listing with its promise marked, the file counted line by line, the money, the ledger. Tables scroll sideways on a phone instead of shrinking.
