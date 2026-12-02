# CounterSign design

CounterSign should feel like a notarized ledger. Use margins, rules, evidence identifiers and small timestamps to make the document easy to inspect. The primary action on each screen should be visible without reading surrounding copy. The receipt and dispute timeline carry the visual identity. Give hashes, proof status and time their own alignment and spacing. Review this direction with the community pack before writing components.

## Type

Use Instrument Serif for display, Instrument Sans for UI and IBM Plex Mono for hashes, monetary values and identifiers. Use bundled font assets and include their licenses. Fall back to Georgia, system sans and a system monospace. Reserve large text for page titles and use tabular figures for comparisons.

| Role | Size / line-height | Weight |
| --- | --- | --- |
| Display | 48–76 / 1.02 | Regular |
| Page title | 36–52 / 1.08 | Regular |
| Section heading | 24–30 / 1.2 | Regular |
| Body | 16 / 1.5 | Regular |
| UI label | 14 / 1.4 | Medium |
| Identifier and timestamp | 13 / 1.5 | Regular |

## Color

| Token | Light | Dark |
| --- | --- | --- |
| Paper | `#F7F4EC` | `#191A16` |
| Panel | `#FFFCF5` | `#23241E` |
| Ink | `#24251F` | `#F3EFE2` |
| Secondary ink | `#55594D` | `#B9BCAF` |
| Rule | `#CECBBD` | `#45473F` |
| Control edge | `#777A6C` | `#838578` |
| Accent and focus | `#354E70` | `#AFC8E9` |
| Verification pass | `#245934` | `#9DCEA1` |
| Verification fail | `#932F2B` | `#FFADA7` |

Pair status colors with words and icons. Reserve green and red for verification pass and fail. Use neutral tones for holds and queued states. Use the control-edge token for borders needed to identify interactive elements.

## Layout and motion

- Use a spacing scale of 4, 8, 12, 16, 24, 32, 48, 64 and 96 pixels. Use 4 px corners on controls and 8 px on grouped surfaces. Keep tables aligned to an outer measure of 1240 px.
- Keep a single column at narrow widths. Put the next action above details. Make hashes wrap and let evidence tables scroll within named regions. Verify the layout at 360, 768 and 1440 px.
- Set minimum interactive targets to 44 px when the layout allows. Use a 2 px focus outline with a 2 px offset. Validate WCAG AA for text and control contrast in both themes.
- Use brief 120–180 ms transitions for interaction feedback. In the receipt verifier, reveal each completed cryptographic check and stamp the verified outcome after the last successful check. Finish within 1.5 s and display the final state immediately when reduced motion is requested.

## Data displays

- Draw payout holds on a shared time axis and label both the policy release time and the seven-day baseline. Show the date or duration beside its mark.
- Use an ordered event list for the dispute packet. Keep timestamps, verifier outcomes and evidence identifiers adjacent to the corresponding event.
- Display packet status, the Stripe test-mode simulation label and any checks that failed as text. Use a visible pending state while a verification or request runs.

## Design review

Exclude purple-to-blue gradients, glassmorphism, heading emoji, repeated feature cards, gradient blobs, sales CTAs, fake logos or testimonials, lorem ipsum, stock illustrations, oversized corner radii and stacked shadows. Review the dark palette independently.
