# HUD-03.4 — Hudoorak Design System Foundations

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.4 |
| Version | 1.1 |
| Status | ACCEPTED — design foundation baseline |
| Date | 2026-12-11 |
| Figma file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Related navigation | HUD-03.2 — Screen Inventory and Navigation Sitemap |
| Related layouts | HUD-03.3 — Layout and Page Template Catalogue |
| Related architecture | ADR-HUD-002-002 — Web Frontend Architecture |

## 1. Purpose and scope

This specification fixes the first reusable visual foundation for Hudoorak: brand palette, semantic colors, Light and Dark theme values, typography, spacing, corner radii, and elevation styles.

The purpose is to give later Figma screens and the React frontend a consistent set of named design tokens. The design is intended for an Arabic-first academic attendance product with English support, six role workspaces, dense administrative data, student self-service, and operational monitoring.

This work item establishes foundational tokens and visual documentation. It does not create the full button/input/table/component library, finished application screens, production CSS, or React components. Those are later implementation/design tasks.

## 2. Visual direction

The approved foundation uses:
- Deep navy for institutional trust, navigation, and primary structure.
- Teal for the main interactive accent and positive emphasis.
- Amber for warning/late states.
- Separate semantic colors for success, danger, information, and attendance status.
- Calm neutral grays for data-heavy pages and reading surfaces.

The visual language should remain restrained. Dense attendance tables and administration screens should prioritize information hierarchy and legibility over decoration.

## 3. Figma file structure and implementation status

Figma Design file: https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7

Pages:
1. **Cover** — system identity, summary, and core palette.
2. **Foundations** — visual reference for semantic colors, primitive scales, Arabic/Latin typography, spacing, radius, and shadows.

The file contains:
- 6 variable collections.
- 167 variables in total.
- 92 semantic color variables, all aliased to primitive color variables.
- 20 text styles.
- 3 effect styles for elevation.
- Two visually reviewed documentation frames.

The Figma Starter plan available to this file supports one mode per collection. To retain both themes without relying on unsupported multi-mode collections, semantic colors are stored in two parallel collections: `Color Light` and `Color Dark`. Both use the same semantic variable names and the same CSS variable naming contract. The application theme implementation must select the matching palette at integration time.

### 3.1 Collections

| Collection | Variables | Mode | Purpose |
|---|---:|---|---|
| Primitives | 52 | Value | Raw brand, neutral, and status color values |
| Color Light | 46 | Value | Light-theme semantic color aliases |
| Color Dark | 46 | Value | Dark-theme semantic color aliases |
| Spacing | 11 | Value | Layout gaps and padding scale |
| Radius | 7 | Value | Corner-radius scale |
| Typography | 19 | Value | Font families, weights, and font-size scale |
| **Total** | **181** | | |

All variables have explicit scopes and WEB code syntax. Primitive colors are hidden from property pickers; components should use semantic colors. Semantic color values are aliases, not duplicated raw hex values. The validation found no broken aliases, missing WEB code syntax, or ALL_SCOPES assignments.

### 3.2 CSS naming convention

Figma WEB code syntax uses the `var(--hud-...)` convention. Examples:

| Figma token | CSS reference |
|---|---|
| `color/bg/canvas` | `var(--hud-color-bg-canvas)` |
| `color/text/primary` | `var(--hud-color-text-primary)` |
| `color/status/present/bg` | `var(--hud-color-status-present-bg)` |
| `spacing/4` | `var(--hud-spacing-4)` |
| `radius/lg` | `var(--hud-radius-lg)` |
| `font/family/arabic` | `var(--hud-font-family-arabic)` |

These are design handoff names stored in Figma. They have not yet been wired into the Hudoorak source repository or an application's CSS bundle.

## 4. Primitive color palette

Hex values are the source values in the `Primitives` collection.

### 4.1 Navy

| Token | Hex |
|---|---|
| `navy/50` | `#F0F5F9` |
| `navy/100` | `#DCE6EE` |
| `navy/200` | `#B8CBD9` |
| `navy/300` | `#8CA9BE` |
| `navy/400` | `#6086A3` |
| `navy/500` | `#3C6788` |
| `navy/600` | `#28516F` |
| `navy/700` | `#173B57` |
| `navy/800` | `#102C43` |
| `navy/900` | `#0B1D2E` |

### 4.2 Teal

| Token | Hex |
|---|---|
| `teal/50` | `#EAF8F7` |
| `teal/100` | `#D3EFED` |
| `teal/200` | `#A6DEDA` |
| `teal/300` | `#70C4BF` |
| `teal/400` | `#38A6A0` |
| `teal/500` | `#0E7C7B` |
| `teal/600` | `#0B6868` |
| `teal/700` | `#095454` |
| `teal/800` | `#073F40` |
| `teal/900` | `#052B2C` |

### 4.3 Amber

| Token | Hex |
|---|---|
| `amber/50` | `#FFF7E8` |
| `amber/100` | `#FDECC8` |
| `amber/200` | `#F8D68A` |
| `amber/300` | `#EFC05B` |
| `amber/400` | `#D99A2B` |
| `amber/500` | `#A15C00` |
| `amber/600` | `#814900` |
| `amber/700` | `#653900` |
| `amber/800` | `#492900` |
| `amber/900` | `#2E1A00` |

### 4.4 Gray

| Token | Hex |
|---|---|
| `gray/50` | `#F8FAFC` |
| `gray/100` | `#F1F5F9` |
| `gray/200` | `#E2E8F0` |
| `gray/300` | `#CBD5E1` |
| `gray/400` | `#94A3B8` |
| `gray/500` | `#64748B` |
| `gray/600` | `#475569` |
| `gray/700` | `#334155` |
| `gray/800` | `#1E293B` |
| `gray/900` | `#0F172A` |

### 4.5 Status primitives

| Token | Hex |
|---|---|
| `success/50` | `#EAF6EF` |
| `success/500` | `#16794B` |
| `success/700` | `#105A37` |
| `danger/50` | `#FDECEA` |
| `danger/500` | `#B42318` |
| `danger/700` | `#8F1D17` |
| `info/50` | `#EAF2FF` |
| `info/100` | `#D6E4FF` |
| `info/500` | `#175CD3` |
| `info/700` | `#1245A5` |
| `white/1000` | `#FFFFFF` |
| `black/1000` | `#000000` |

## 5. Semantic color contract

Use semantic variables in components. The primitive mapping below is the approved relationship between each semantic token and its Light/Dark source value.

| Semantic token | Light primitive | Dark primitive |
|---|---|---|
| `color/bg/canvas` | `gray/50` | `gray/900` |
| `color/bg/surface` | `white/1000` | `gray/800` |
| `color/bg/subtle` | `gray/100` | `gray/700` |
| `color/bg/brand` | `navy/700` | `navy/400` |
| `color/bg/accent` | `teal/500` | `teal/700` |
| `color/bg/success` | `success/50` | `success/700` |
| `color/bg/warning` | `amber/50` | `amber/800` |
| `color/bg/danger` | `danger/50` | `danger/700` |
| `color/bg/info` | `info/50` | `info/700` |
| `color/text/primary` | `gray/900` | `gray/50` |
| `color/text/secondary` | `gray/600` | `gray/300` |
| `color/text/muted` | `gray/500` | `gray/400` |
| `color/text/inverse` | `white/1000` | `gray/900` |
| `color/text/brand` | `navy/700` | `teal/300` |
| `color/text/success` | `success/700` | `success/50` |
| `color/text/warning` | `amber/700` | `amber/100` |
| `color/text/danger` | `danger/700` | `danger/50` |
| `color/text/info` | `info/700` | `info/100` |
| `color/border/default` | `gray/300` | `gray/600` |
| `color/border/strong` | `gray/500` | `gray/400` |
| `color/border/brand` | `navy/700` | `teal/400` |
| `color/border/focus` | `teal/500` | `teal/300` |
| `color/action/primary-bg` | `navy/700` | `teal/400` |
| `color/action/primary-text` | `white/1000` | `gray/900` |
| `color/action/primary-hover` | `navy/800` | `teal/300` |
| `color/action/primary-pressed` | `navy/900` | `teal/600` |
| `color/action/primary-pressed-text` | `white/1000` | `white/1000` |
| `color/action/secondary-bg` | `teal/50` | `teal/900` |
| `color/action/secondary-text` | `teal/700` | `teal/100` |
| `color/action/secondary-hover` | `teal/100` | `teal/800` |
| `color/action/secondary-pressed` | `teal/200` | `teal/700` |
| `color/action/danger-bg` | `danger/500` | `danger/700` |
| `color/action/danger-hover` | `danger/700` | `danger/500` |
| `color/action/danger-text` | `white/1000` | `white/1000` |
| `color/status/present/bg` | `success/50` | `success/700` |
| `color/status/present/text` | `success/700` | `success/50` |
| `color/status/present/border` | `success/500` | `success/500` |
| `color/status/late/bg` | `amber/50` | `amber/800` |
| `color/status/late/text` | `amber/700` | `amber/100` |
| `color/status/late/border` | `amber/500` | `amber/500` |
| `color/status/absent/bg` | `danger/50` | `danger/700` |
| `color/status/absent/text` | `danger/700` | `danger/50` |
| `color/status/absent/border` | `danger/500` | `danger/500` |
| `color/status/excused/bg` | `info/50` | `info/700` |
| `color/status/excused/text` | `info/700` | `info/50` |
| `color/status/excused/border` | `info/500` | `info/500` |

The present, late, absent, and excused states must also have visible text labels (and icons where helpful). Color alone must not communicate attendance status.

## 6. Contrast verification

Contrast values below were calculated from the exact primitive hex values using the WCAG relative-luminance contrast formula. They are representative foreground/background pairs, not a complete accessibility audit of every possible component state.

| Pair | Light ratio | Dark ratio |
|---|---:|---:|
| Primary text on canvas | 17.06:1 | 17.06:1 |
| Secondary text on canvas | 7.24:1 | 12.02:1 |
| Muted text on canvas | 4.55:1 | 6.96:1 |
| Primary action text on primary action background | 11.67:1 | 8.79:1 |
| Present status text on status background | 7.45:1 | 7.45:1 |
| Late status text on status background | 9.22:1 | 11.25:1 |
| Absent status text on status background | 7.79:1 | 7.79:1 |
| Excused status text on status background | 7.70:1 | 7.70:1 |
| Primary pressed text on pressed background | 17.08:1 | 6.57:1 |
| Secondary hover text on hover background | 7.20:1 | 9.66:1 |
| Secondary pressed text on pressed background | 5.85:1 | 7.20:1 |
| Danger action text on danger background | 6.57:1 | 8.91:1 |

The lowest checked text pair is Light muted text at 4.55:1. It is above the WCAG 2.2 AA minimum of 4.5:1 for normal text, but has little safety margin. Do not lower its contrast through opacity, tinting, or a different background without recalculating it.

WCAG 2.2 Success Criterion 1.4.3 specifies at least 4.5:1 for normal text and 3:1 for large text, subject to the standard's stated exceptions. The design system's target is to meet the applicable contrast requirement for each actual foreground/background pairing. This token review does not certify overall WCAG 2.2 AA conformance: component states, focus indicators, non-text contrast, zoom/reflow, keyboard access, screen-reader behavior, and complete workflows must be evaluated during implementation.

Reference: https://www.w3.org/TR/WCAG22/#contrast-minimum

## 7. Typography

### 7.1 Font families

| Language/content | Figma font family |
|---|---|
| Arabic UI and Arabic paragraphs | Noto Sans Arabic |
| English UI and Latin/technical terms | Inter |

These font families and the exact style names were verified as available in the Figma environment before creating styles.

Arabic and English styles are separate so their line heights and weights can be tuned independently. Do not assume the same line-height value is appropriate for both scripts.

### 7.2 Arabic text styles

| Style | Font weight | Size | Line height |
|---|---|---:|---:|
| `Arabic/Display/Hero` | Bold | 40 px | 52 px |
| `Arabic/Heading/H1` | Bold | 32 px | 44 px |
| `Arabic/Heading/H2` | Bold | 28 px | 40 px |
| `Arabic/Heading/H3` | SemiBold | 24 px | 34 px |
| `Arabic/Heading/H4` | SemiBold | 20 px | 30 px |
| `Arabic/Body/Large` | Regular | 18 px | 30 px |
| `Arabic/Body/Medium` | Regular | 16 px | 28 px |
| `Arabic/Body/Small` | Regular | 14 px | 24 px |
| `Arabic/Label/Large` | Medium | 14 px | 22 px |
| `Arabic/Label/Medium` | Medium | 12 px | 18 px |

### 7.3 Latin text styles

| Style | Font weight | Size | Line height |
|---|---|---:|---:|
| `Latin/Display/Hero` | Bold | 40 px | 48 px |
| `Latin/Heading/H1` | Bold | 32 px | 40 px |
| `Latin/Heading/H2` | Bold | 28 px | 36 px |
| `Latin/Heading/H3` | Semi Bold | 24 px | 32 px |
| `Latin/Heading/H4` | Semi Bold | 20 px | 28 px |
| `Latin/Body/Large` | Regular | 18 px | 28 px |
| `Latin/Body/Medium` | Regular | 16 px | 24 px |
| `Latin/Body/Small` | Regular | 14 px | 20 px |
| `Latin/Label/Large` | Medium | 14 px | 20 px |
| `Latin/Label/Medium` | Medium | 12 px | 16 px |

### 7.4 Typography usage

- Use heading styles for section hierarchy, not merely to enlarge text.
- Use Body styles for readable content and explanations.
- Use Label styles for compact controls, column labels, and metadata. Do not use 12 px labels for long paragraphs.
- Use the Arabic styles for Arabic copy and the Latin styles for English copy, identifiers, and technical terms.
- Preserve readable line heights, especially for Arabic with diacritics and mixed-script content.
- Avoid using font weight alone to communicate status.

## 8. Spacing scale

The base unit is 4 px.

| Token | Value |
|---|---:|
| `spacing/0` | 0 px |
| `spacing/1` | 4 px |
| `spacing/2` | 8 px |
| `spacing/3` | 12 px |
| `spacing/4` | 16 px |
| `spacing/5` | 20 px |
| `spacing/6` | 24 px |
| `spacing/8` | 32 px |
| `spacing/10` | 40 px |
| `spacing/12` | 48 px |
| `spacing/16` | 64 px |

Use smaller values for tightly related controls and larger values to separate page sections. Do not introduce arbitrary one-off spacing values without a documented reason.

## 9. Corner radius scale

| Token | Value |
|---|---:|
| `radius/none` | 0 px |
| `radius/sm` | 4 px |
| `radius/md` | 8 px |
| `radius/lg` | 12 px |
| `radius/xl` | 16 px |
| `radius/2xl` | 24 px |
| `radius/full` | 9999 px |

Use full radius for pills/round indicators only. Do not apply it indiscriminately to all controls.

## 10. Elevation and shadow styles

Three effect styles exist in Figma:

| Style | Shadow definition |
|---|---|
| `Shadow/Subtle` | 0 px 1 px 2 px rgba(0, 0, 0, 0.06) |
| `Shadow/Medium` | 0 px 4 px 8 px -1 px rgba(0, 0, 0, 0.10) |
| `Shadow/Strong` | 0 px 10 px 20 px -3 px rgba(0, 0, 0, 0.14) |

Use subtle elevation for small floating surfaces, medium for popovers/dialogs that must separate from content, and strong sparingly. Avoid using heavy shadows across dense data tables.

## 11. Usage rules

1. Use semantic color variables in components; do not bind UI elements directly to primitive palette values.
2. Use the status color tokens together with text labels. Do not communicate present/late/absent/excused through color alone.
3. Use the paired Arabic/Latin text styles; do not substitute a font ad hoc on an individual page.
4. Use spacing and radius tokens instead of arbitrary values.
5. Use shadow styles only where the hierarchy benefits from elevation.
6. Keep Light and Dark collection token names parallel.
7. Do not modify a primitive in a way that causes an undocumented semantic contrast failure.
8. Any new semantic color or primitive must be added to this specification and Figma collection in the same reviewed change.
9. Keep Arabic content RTL and English/technical content LTR where appropriate. Mixed-direction fields such as phone numbers, emails, timestamps, and identifiers require deliberate direction handling.
10. This design system is not a substitute for permission checks, validation, or server-side security controls.

## 12. Validation evidence

The Figma audit was repeated after adding the six additional Light/Dark action semantics and the independent primary-pressed text token. The updated audit returned:

| Check | Result |
|---|---|
| Collections | 6 expected collections present |
| Total variables | 181 |
| Variable counts | 52 / 46 / 46 / 11 / 7 / 19 — all expected counts matched |
| Semantic aliases | 92 |
| Broken aliases | 0 |
| Missing WEB code syntax | 0 |
| ALL_SCOPES assignments | 0 |
| Semantic variables without scopes | 0 |
| Primitive variables with unintended scopes | 0 |
| Text styles | 20 |
| Font families in styles | Noto Sans Arabic and Inter |
| Effect styles | 3 |
| Documentation pages | Cover and Foundations |

The Cover and Foundations frames were rendered and visually inspected. The Foundations layout was repaired after an initial auto-layout sizing issue; the final visual check showed the complete sections without clipped content. The Cover was also corrected so that the columns have transparent fills and the palette swatches render at their intended size.

## 13. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-DS-01 | Brand primitive palette is defined | Figma Primitives collection |
| HUD-DS-02 | Light semantic colors cover the required roles | Color Light collection |
| HUD-DS-03 | Dark semantic colors cover the same roles | Color Dark collection |
| HUD-DS-04 | All semantic colors alias to primitives | 78 aliases; zero broken |
| HUD-DS-05 | All variables have scoped usage and WEB code syntax | Figma variable audit |
| HUD-DS-06 | Arabic and Latin font families are selected and verified | 20 text styles |
| HUD-DS-07 | Typography scales exist for headings, body, and labels | Figma text styles |
| HUD-DS-08 | Spacing scale is consistent | 11 spacing variables |
| HUD-DS-09 | Radius scale is consistent | 7 radius variables |
| HUD-DS-10 | Elevation styles are defined | 3 effect styles |
| HUD-DS-11 | Representative contrast pairs are calculated | Contrast table |
| HUD-DS-12 | Cover and Foundations pages are documented and visually reviewed | Final Figma screenshots |

## 14. Completion status and boundaries

HUD-03.4 — Design System Foundations is complete and accepted as a visual foundation baseline.

This acceptance means the Figma design file contains the documented tokens and styles, and the structural/visual checks listed above passed. It does not mean the foundations have been published as a shared Figma team library, exported into the Hudoorak repository, or integrated into React/Tailwind. Those are separate publishing and frontend-integration actions.

The next design task can build reusable components against these foundations. The next engineering task must translate the approved token names into source CSS/theme definitions and automated contrast checks without changing the current visual contract.
