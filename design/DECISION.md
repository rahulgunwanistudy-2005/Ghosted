# Design decision

- Date: 2026-12-11
- Source: `@arcana-ui/claude-design-pack` 0.1.0 (MIT), 14 DESIGN.md presets. Used as a specification and token source only; no Arcana runtime dependency (the project is marked as an unmaintained proof of concept).

## Brief

"Precise, editorial, data-dense instrument for founders." Flight tracker or observability console crossed with a well-set magazine page. Calm, exact, dry. The ghost idea lives in one place: the unanswered state.

## Shortlist

| Preset | For | Against |
| --- | --- | --- |
| **Editorial** | Serif display and body with IBM Plex Mono for telemetry; zero radius; flat, border-led hierarchy. Reads as a well-set report, which is what a founder receives. | Muted foreground `#a8a29e` fails AA (2.38:1). Single near-black accent leaves no hue for states. |
| Midnight | Finance-grade dark instrument, Bloomberg feel. | Gold accent competes with a "ghosted" accent; default Inter with little typographic hierarchy, which the brief bans. |
| Brutalist | Strong structure, Swiss poster feel. | Red accent everywhere would dilute the one colour we reserve for the ghosted state; Arial Black display is loud for a calm instrument. |

## Choice: Editorial, with four documented changes

1. **Muted text darkened** to `#66605a` (5.85:1 on background, 6.20:1 on white). The preset's `#a8a29e` fails AA.
2. **One accent, reserved for "ghosted"**: vermilion `#c2361b` light (5.16:1) and `#f2694c` dark (6.10:1). It is used only for unanswered doors, contradicted claims and revenue at risk. Nowhere else.
3. **Reply-kind palette** for the Door Timeline, all AA on background: human `#1f6f4a`, automated `#3b5b8c`, warning/blocked `#8a5a00`; dark equivalents `#5bbf8e`, `#8fb0e0`, `#e0b44c`. Bot and marketing replies use shape (hollow marker, square) plus the automated hue, so colour is never the only signal.
4. **UI chrome in IBM Plex Sans** (labels, buttons, nav), sharing metrics with the preset's IBM Plex Mono for data. Playfair Display stays for display headings, Source Serif 4 for prose. Tabular numerals everywhere numbers align.

Dark theme is derived, not taken from another preset: background `#141311`, surface `#1c1b18`, foreground `#ede8e1`, muted `#a39d95` (6.91:1).

Contrast ratios were computed with the WCAG 2.1 relative-luminance formula (script in `design/contrast.py`).
