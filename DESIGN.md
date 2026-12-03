---
name: CareerMatch
description: A dark, precise instrument panel that makes job and career scores readable and honest.
colors:
  ink-950: "#05080f"
  ink-900: "#070b16"
  ink-850: "#0a1020"
  ink-800: "#0e1528"
  ink-700: "#151e36"
  ink-600: "#1e2947"
  ink-500: "#2b3860"
  electric-300: "#93c5fd"
  electric-400: "#60a5fa"
  electric-500: "#3b82f6"
  electric-600: "#2563eb"
  violet-glow: "#8b5cf6"
  text-primary: "#ffffff"
  text-body: "#e2e8f0"
  text-muted: "#94a3b8"
  text-subtle: "#7a889f"
  score-strong: "#34d399"
  score-good: "#60a5fa"
  score-moderate: "#a78bfa"
  score-low: "#94a3b8"
  status-warning: "#fde68a"
  status-danger: "#fda4af"
typography:
  headline:
    fontFamily: "Inter, ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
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
  lg: "8px"
  xl: "12px"
  2xl: "16px"
  full: "9999px"
components:
  button-primary:
    backgroundColor: "{colors.electric-600}"
    textColor: "{colors.text-primary}"
    rounded: "{rounded.lg}"
    height: "40px"
    padding: "0 16px"
  button-secondary:
    backgroundColor: "{colors.ink-700}"
    textColor: "{colors.text-body}"
    rounded: "{rounded.lg}"
    height: "40px"
    padding: "0 16px"
  card:
    backgroundColor: "{colors.ink-800}"
    textColor: "{colors.text-body}"
    rounded: "{rounded.2xl}"
    padding: "24px"
  input:
    backgroundColor: "{colors.ink-950}"
    textColor: "{colors.text-body}"
    rounded: "{rounded.lg}"
    padding: "8px 12px"
  badge:
    backgroundColor: "{colors.ink-700}"
    textColor: "{colors.text-muted}"
    rounded: "{rounded.full}"
    padding: "2px 10px"
---

# Design System: CareerMatch

## Overview

**Creative North Star: "The Night Instrument Panel"**

CareerMatch looks like a dark, precise instrument panel. Deep navy surfaces recede, and the numbers, bars, rings, and plain-English reasons are the readable signal. The interface exists to show *how* a score was reached, so every screen favours legibility of the working (components, weights, points, gaps) over decoration.

The mood is calm, technical, and trustworthy. Density is moderate: compact 14px body text, small controls, hairline borders. One restrained electric-blue to violet gradient carries the brand and marks the primary action; everything else stays tonal. Colour is also information: score colours, eligibility tones, and "unknown" badges each mean something and are not decoration.

**Key Characteristics:**
- Dark-only (`color-scheme: dark`), layered navy surfaces with two faint blue/violet radial glows on the page background.
- Hairline white borders at low opacity define structure instead of shadows.
- Gradient is the brand mark and the primary button, not a general fill.
- Monospace for numbers that carry meaning (weights, points, totals).
- Honest-state vocabulary is visual: sample, unknown, warming up, stretch, not eligible are all distinct badges.

## Colors

A near-black navy ground, one blue-to-violet brand pair, and semantic hues reserved for status and score.

### Primary
- **Electric Blue** (#3b82f6, hover/ring #60a5fa, light #93c5fd): links, focus ring, active nav tint, the start of the brand gradient, input focus border.
- **Violet Glow** (#8b5cf6): the end of the brand gradient, text selection, guest banner, "Strong match" tone. Never used alone as a large fill.

### Neutral
- **Ink 950 / 900** (#05080f / #070b16): sidebar and input wells (950); page background (900).
- **Ink 800 / 700** (#0e1528 / #151e36): card surface at 70% opacity (800); dialog surface, secondary fills (700).
- **Ink 600 / 500** (#1e2947 / #2b3860): reserved for stronger dividers and emphasis fills.
- **White / Slate 200** (#ffffff / #e2e8f0): headings and key values (white); body copy (200).
- **Slate 400 / 500** (#94a3b8 / #7a889f): descriptions and labels (400); hints and disabled-adjacent text (500).

### Semantic
- **Score tones:** strong ≥ 75 emerald (#34d399), good ≥ 55 blue (#60a5fa), moderate ≥ 35 violet (#a78bfa), low slate (#94a3b8). A score of unknown is shown as "–" with no ring fill.
- **Status badges:** green = eligible / on, amber = stretch / warming up / sample listing, rose = not eligible / error, blue = info, violet = highlight. Each is a 10% tint fill with a 30% border and the 300-level text colour.

### Named Rules
**The Colour-Means-Something Rule.** Green, amber, rose, and the score ramp communicate eligibility, caution, failure, and fit. Never use them as decoration or brand accents.

**The Rare Gradient Rule.** The blue-to-violet gradient appears on the logo mark, the primary button, progress fills, the active-nav tint, and one gradient headline phrase on the landing page. It does not fill cards, panels, or backgrounds.

## Typography

**Display / Body Font:** Inter (with the system UI stack fallback)
**Mono Font:** JetBrains Mono (with ui-monospace fallback)

**Character:** Inter is neutral and highly legible at small sizes, which suits a data-dense product. JetBrains Mono appears only on figures that must align or read as measurements.

### Hierarchy
- **Headline** (600, 1.5rem mobile / 1.875rem from `sm`, tight tracking −0.025em): page titles, white.
- **Title** (600, 1.125rem): card and section headings, dialog titles, empty-state titles.
- **Body** (400, 0.875rem, 1.5): everything else; slate-200 for content, slate-400 for descriptions. Descriptions cap at about `max-w-2xl`.
- **Label** (500, 0.75rem, +0.025em, uppercase): form labels in slate-400; table column heads use 11px uppercase slate-500.
- **Numeric** (JetBrains Mono, 0.75–0.875rem): weights ("22% → 24.4%"), contributions ("+12.3"), totals ("73.5 / 100").

### Named Rules
**The Figures-in-Mono Rule.** Any number a reader might compare across rows (weight, points, total) is monospace. Prose numbers stay in Inter.

## Layout

An app shell with a fixed 16rem sidebar from `lg` (translucent ink-950, blur, hairline right border) and a sticky top bar with a toggle menu below it. Content sits in a centred `max-w-6xl` column with 16/24/32px horizontal padding (mobile/`sm`/`lg`) and 24–32px vertical padding. Pages open with a header block (title, one-line description, actions at the right from `sm`) at 24px below.

Spacing follows Tailwind's 4px scale; common steps are 8, 12, 16, 20, and 24px. Cards use 20px padding, 24px from `sm`. Lists inside cards are separated by hairline dividers rather than gaps. Public pages (landing, auth) use the same column behind a sticky translucent header.

Responsive behaviour: the sidebar collapses into a hamburger overlay at under 1024px; score tables drop the weight column under `sm`; page-header actions wrap under the title.

## Elevation & Depth

Depth is tonal and glassy, not shadowed. Surfaces layer from the page (ink-900 with soft blue and violet radial glows, fixed) to translucent cards (ink-800 at 70% with `backdrop-blur-sm`) to the darker input wells (ink-950 at 60%). A 1px white inner highlight at 4% gives cards a faint top edge. Sidebar and top bars use heavier blur (`backdrop-blur-xl`).

### Shadow Vocabulary
- **Brand glow** (`shadow-lg` tinted `electric-600/20`): only under the primary button.
- **Logo glow** (`shadow-lg` tinted violet at 25%): only under the logo mark.
- **Dialog** (`shadow-2xl`) over a 60% black backdrop with blur.

### Named Rules
**The Hairline Rule.** Structure comes from 1px borders at 6–10% white. Do not add drop shadows to cards, rows, or badges.

## Shapes

Gently rounded, with radius scaling by container size. Controls (buttons, inputs, nav items, selects) use 8px; alerts and small panels use 12px; cards and dialogs use 16px; badges and progress bars are full pills; the score ring is a circle with round caps. The logo mark is an 8px-radius gradient square with a white check. Borders are always 1px; there is no thick-border or clipped-corner motif.

## Components

### Buttons
- **Shape:** 8px radius; heights 32 / 40 / 48px (`sm` / `md` / `lg`); medium weight.
- **Primary:** blue-to-violet gradient (#2563eb → #7c3aed; white text 5:1+), white text, brand glow; hover brightens 10%.
- **Secondary:** hairline border, white 4% fill, slate-100 text; hover 8% fill.
- **Ghost:** no fill, slate-300 text; hover 6% fill and white text.
- **Danger:** rose 10% fill, rose 30% border, rose-200 text.
- **Disabled / loading:** 50% opacity, a spinner replaces nothing but precedes the label, `aria-busy` set.

### Chips / Badges
- Pill with 1px 30% tinted border, 10% tinted fill, 12px medium text, nowrap. Tones: neutral, blue, violet, green, amber, red. They carry state (eligibility, match level, category, "Sample listing", "unknown", semantic status) and expose a plain-English `title`.

### Cards / Containers
- **Corner Style:** 16px. **Background:** ink-800 at 70%, blur, hairline border at 7% white. **Shadow:** none. **Padding:** 20px, 24px from `sm`.

### Inputs / Fields
- **Style:** full width, 8px radius, ink-950 at 60% fill, white 10% border, 14px text, slate-500 placeholder.
- **Focus:** border shifts to blue at 70% with a 2px blue 25% ring.
- **Labels:** 12px uppercase slate-400 above the field; hint in slate-500 below; error in rose-300 replaces the hint.

### Navigation
- Sidebar items are 14px medium with an 18px line icon. Default slate-400; hover white-4% fill; active gets a blue-to-violet 15%/10% tint, white text, and a 1px blue 25% ring. Mobile uses the same items in a full-height overlay. A user box at the bottom shows account type and sign-out.

### Score Ring (signature)
- A 64px circle: 6px track at 8% white, a round-capped arc in the score tone, and the integer centred in semibold white. Unknown renders as "–" with no arc. It has an `aria-label` with the score out of 100.

### Score Breakdown (signature)
- A divided list: component name (with an "unknown" badge when missing), a 6px pill bar in the score tone, mono "weight → effective weight", and mono "+points". Reasons sit beneath in 12px slate-400. A total row and a one-line note explain that unknown components never count as zero.

### Alerts and Notices
- 12px radius, tinted status fill and border, 16px icon. Blue for disclaimers; amber for the sample-listing notice. Error alerts use `role="alert"`.

## Do's and Don'ts

### Do:
- **Do** keep every score paired with its breakdown or reasons, and show unknown as "unknown" or "–", never 0.
- **Do** label sample jobs with the amber "Sample listing" badge and the listing notice on every surface that shows them.
- **Do** show the not-a-prediction disclaimer on match and career pages in the blue alert style.
- **Do** use the score ramp (emerald ≥ 75, blue ≥ 55, violet ≥ 35, slate below) consistently for rings and bars.
- **Do** use monospace for comparable numbers and 1px hairline borders for structure.
- **Do** keep a visible 2px electric-400 focus ring with a 2px offset, and keep the skip link first in the tab order.

### Don't:
- **Don't** use green, amber, or rose for decoration, or put the brand gradient on cards, panels, or page backgrounds.
- **Don't** add drop shadows to cards, rows, or badges.
- **Don't** use words that imply a hiring outcome ("probability", "chance", "likely", "odds", "guarantee") in visual copy, labels, or badges.
- **Don't** show contact details from a resume without the "for review only" framing.
- **Don't** introduce a light theme or a second accent hue without an explicit decision; the system is dark-only with one blue-violet pair.
