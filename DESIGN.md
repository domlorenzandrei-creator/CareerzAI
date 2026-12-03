---
name: CareerzAI
description: A neutral, editorial technical interface that makes job and career scores readable and honest.
colors:
  ink-900: "#09090b"
  ink-850: "#0e0e11"
  ink-800: "#121215"
  ink-700: "#18181b"
  ink-600: "#27272a"
  ink-500: "#3f3f46"
  text-primary: "#fafafa"
  text-body: "#e4e4e7"
  text-muted: "#a1a1aa"
  text-subtle: "#84848e"
  score-strong: "#10b981"
  score-good: "#e4e4e7"
  score-moderate: "#a1a1aa"
  score-low: "#71717a"
  status-eligible: "#6ee7b7"
  status-warning: "#fde68a"
  status-danger: "#fda4af"
typography:
  display:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "3.75rem"
    fontWeight: 600
    lineHeight: 1.05
    letterSpacing: "-0.035em"
  headline:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.875rem"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.5
  body:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Inter, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.33
    letterSpacing: "0.025em"
  numeric:
    fontFamily: "JetBrains Mono, ui-monospace, SFMono-Regular, Consolas, monospace"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.33
rounded:
  md: "6px"
  lg: "8px"
  xl: "12px"
  full: "9999px"
components:
  button-primary:
    backgroundColor: "{colors.text-primary}"
    textColor: "{colors.ink-900}"
    rounded: "{rounded.md}"
    height: "40px"
    padding: "0 16px"
  button-secondary:
    backgroundColor: "transparent"
    textColor: "{colors.text-body}"
    rounded: "{rounded.md}"
    height: "40px"
    padding: "0 16px"
  card:
    backgroundColor: "{colors.ink-800}"
    textColor: "{colors.text-body}"
    rounded: "{rounded.lg}"
    padding: "24px"
  input:
    backgroundColor: "{colors.ink-900}"
    textColor: "{colors.text-body}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
  badge:
    backgroundColor: "transparent"
    textColor: "{colors.text-muted}"
    rounded: "{rounded.md}"
    padding: "2px 8px"
---

# Design System: CareerzAI

## Overview

**Creative North Star: "The Annotated Score"**

CareerzAI reads like good technical documentation: neutral surfaces, hairline rules and careful alignment, with the numbers and their plain-English reasons as the content. The interface exists to show *how* a score was reached, so every screen favours the working (components, weights, points, gaps) over decoration.

The palette is true neutral zinc with no brand hue. The brand is off-white on near-black. Because nothing else is coloured, green, amber and rose stand out as information.

**Key Characteristics:**
- Dark-only (`color-scheme: dark`), flat zinc surfaces. No gradients, glows or glass.
- Structure comes from 1px hairlines and alignment, not shadows.
- One solid off-white primary button carries the main action.
- Monospace for figures that get compared (weights, points, totals, ring scores).
- Honest states are visible: sample, unknown, warming up, stretch and not eligible each have their own badge.

## Colors

Near-black zinc surfaces, off-white text, and three status hues that always mean something. Tokens live in `frontend/src/index.css`; the surface scale keeps its `ink-*` names.

### Neutral
- **Ink 900** (#09090b): page, sidebar, header and input fill. Also the text on primary buttons.
- **Ink 800** (#121215): cards, dialogs, the guest banner and info alerts.
- **Ink 700** (#18181b): the active navigation item.
- **Ink 600** (#27272a): every standard 1px border, and progress tracks.
- **Ink 500** (#3f3f46): hover and emphasised borders.
- **Zinc 50 / 200** (#fafafa / #e4e4e7): headings and key values / body copy.
- **Zinc 400** (#a1a1aa): descriptions and labels.
- **Zinc 500** (#84848e, lightened from Tailwind's default): hints and captions. The change lifts it above 4.5:1 on cards.

### Semantic
- **Status:** emerald = eligible or on, amber = stretch, skill gap, warming up or sample listing, rose = not eligible or error. Badges and alerts use a 10% tint with a 30% border.
- **Score ramp:** strong ≥ 75 emerald (#10b981), good ≥ 55 zinc 200 (#e4e4e7), moderate ≥ 35 zinc 400 (#a1a1aa), low zinc (#71717a). An unknown score shows "–" with no arc.

### Named Rules
**The Colour-Means-Something Rule.** Emerald, amber and rose communicate eligibility, caution and failure. Never use them as decoration or brand accents.

**The No-Hue Brand Rule.** Emphasis comes from brightness (off-white against zinc), weight and position. There is no accent colour.

## Typography

**Display / Body Font:** Inter (system UI fallback)
**Mono Font:** JetBrains Mono (ui-monospace fallback)

Both are self-hosted variable fonts in `frontend/public/fonts`, so the app makes no third-party font requests. Their SIL Open Font License texts sit beside them.

### Hierarchy
- **Display** (600, 2.25rem mobile / 3.75rem from `sm`, −0.035em): the landing headline only.
- **Headline** (600, 1.5rem mobile / 1.875rem from `sm`): page titles.
- **Title** (600, 1–1.125rem): card and section headings, dialogs, empty states.
- **Body** (400, 0.875rem, 1.5): everything else. Descriptions cap at about `max-w-2xl`.
- **Label** (500, 0.75rem, +0.025em, uppercase): form labels in zinc 400; table heads use 11px zinc 500.
- **Numeric** (JetBrains Mono, 0.75–0.875rem): weights ("22% → 24.4%"), contributions ("+12.3"), totals ("73.5 / 100").

### Named Rules
**The Figures-in-Mono Rule.** Any number a reader might compare across rows is monospace. Prose numbers stay in Inter.

## Layout

Signed-in screens use a fixed 16rem sidebar from `lg` and a sticky top bar with a menu below that. Content sits in a centred `max-w-6xl` column with 16/24/32px side padding. Pages open with a title, a one-line description and actions on the right from `sm`.

The landing page uses the same column. Its headline is centred over the one bordered container on the page, the example score breakdown; features, steps and principles are separated by hairlines rather than boxed.

Spacing follows Tailwind's 4px scale. Cards use 20px padding, 24px from `sm`. The score table drops its weight column under `sm`.

## Elevation & Depth

Surfaces are flat and opaque, and depth is one tonal step: page (ink 900) to card (ink 800). Shadows appear only on elements that float over content: the confirm dialog (over a 70% black backdrop) and the skill picker's dropdown.

### Named Rules
**The Hairline Rule.** Structure comes from 1px borders. Do not add shadows to cards, rows or badges.

## Shapes

Corners are tight. Buttons, inputs, badges and navigation items use 6px; cards, alerts and dialogs use 8px; a few nested panels use 12px. Filter chips and progress bars are full pills. The logo mark is an off-white 6px-radius square with a near-black check.

## Components

### Buttons
- **Shape:** 6px radius; heights 32 / 40 / 48px (`sm` / `md` / `lg`). Small buttons grow to 40px on phones for easier tapping.
- **Primary:** solid zinc 50 with ink 900 text; hover zinc 200.
- **Secondary:** transparent with an ink 600 border; hover strengthens the border and adds a 4% white fill.
- **Ghost:** no border or fill; hover adds a 5% white fill.
- **Danger:** rose 10% fill, rose 30% border, rose 200 text.
- **Disabled / loading:** 50% opacity; loading adds a spinner before the label and sets `aria-busy`.

### Badges
- 6px radius, 1px border, 12px medium text, no wrapping. Tones are named by role: neutral, strong, info, green, amber, red. State badges carry a plain-English `title`.

### Cards
- 8px radius, ink 800 fill, 1px ink 600 border, no shadow. Clickable cards strengthen the border to ink 500 on hover.

### Inputs
- Full width, 6px radius, ink 900 fill, ink 600 border. Focus turns the border zinc 400 and adds a soft 2px zinc ring. An error in rose 300 replaces the hint.

### Navigation
- 14px medium text with an 18px line icon. The active item has an ink 700 fill and a 1px ink 600 ring. A box at the bottom shows the account type and sign-out.

### Score Ring (signature)
- A 64px circle with a 5px ink 600 track, a square-ended arc in the score tone, and the score in mono. It has an `aria-label` with the score out of 100.

### Score Breakdown (signature)
- A divided list: component name, a 6px bar in the score tone, "weight → effective weight" and "+points" in mono, and the reasons beneath. A total row and a note explain that unknown components never count as zero.

### Alerts and Notices
- 8px radius with a 16px icon. Neutral zinc for disclaimers, amber for the sample-listing notice, rose with `role="alert"` for errors.

## Do's and Don'ts

### Do:
- **Do** pair every score with its breakdown or reasons, and show unknown as "unknown" or "–", never 0.
- **Do** label sample jobs with the "Sample listing" badge and the listing notice wherever they appear.
- **Do** show the not-a-prediction disclaimer on match and career pages.
- **Do** keep fit words ("High fit") separate from eligibility words ("Eligible", "Stretch").
- **Do** keep the visible 2px zinc 300 focus outline, and keep the skip link first in the tab order.

### Don't:
- **Don't** add gradients, glows, translucent glass or a brand accent colour.
- **Don't** use emerald, amber or rose for decoration.
- **Don't** add shadows to cards, rows or badges.
- **Don't** use words that imply a hiring outcome ("chance", "likely", "odds", "guarantee") to describe a score.
- **Don't** show contact details from a resume without the "for your review only" framing.
