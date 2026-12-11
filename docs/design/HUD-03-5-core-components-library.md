# HUD-03.5 — Hudoorak Core Components Library

| Field | Value |
|---|---|
| Project | Hudoorak — SmartAttendance |
| Phase | HUD-03 — User Flows and Experience Design |
| Work item | HUD-03.5 |
| Version | 1.0 |
| Status | ACCEPTED — Figma component-library baseline |
| Date | 2026-12-11 |
| Figma Design file | https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7 |
| Component page | Components |
| Showcase frame | `10:15` — Core Components — Showcase |
| Related foundations | HUD-03.4 — Design System Foundations v1.1 |
| Related layouts | HUD-03.3 — Layout and Page Template Catalogue |
| Related routes | HUD-03.2 — Screen Inventory and Navigation Sitemap |

## 1. Purpose and scope

This specification records the first reusable Figma component library for Hudoorak. It defines the visual and structural component contracts for buttons, text inputs, attendance status badges, cards, navigation items, and alerts.

The library is built on the approved HUD-03.4 foundations. Each family uses reusable Figma component sets, variant properties, editable text properties, and semantic token bindings where the property is variable-driven.

This is a Figma design deliverable. It does not claim that React components, CSS, Storybook, API behavior, or production interaction logic have been implemented.

## 2. Library location and structure

Figma Design file: https://www.figma.com/design/EHrrWJU5FVvyfRFmquG9F7

| Page | Purpose |
|---|---|
| Cover | Design system identity and current foundation totals |
| Foundations | Primitive/semantic colors, typography, spacing, radius, and elevation |
| Components | Main component sets and a composed usage showcase |

The `Components` page contains the main component sets positioned separately from the `Core Components — Showcase` frame. The showcase contains instances, not detached copies of the main components.

The current Figma Starter plan supports one mode per variable collection. Therefore, `Color Light` and `Color Dark` remain parallel one-mode collections. The component sets are currently bound to Light semantic tokens for the visible Figma baseline. Dark semantic tokens are present and documented, but a theme-specific component presentation and application theme switch remain implementation/integration work.

## 3. Component inventory

The library contains 10 component sets across six families and 110 variants in total.

| Family | Component sets | Variants |
|---|---:|---:|
| Buttons | 5 | 75 |
| Text Input | 1 | 12 |
| Attendance Status Badge | 1 | 12 |
| Card | 1 | 3 |
| Navigation Item | 1 | 4 |
| Alert | 1 | 4 |
| **Total** | **10** | **110** |

### 3.1 Button

Five independent sets are used to keep the variant matrix manageable and to make visual hierarchy clear.

| Component set | Purpose | Figma component-set ID |
|---|---|---|
| `Button/Primary` | Highest-emphasis page action | `11:32` |
| `Button/Secondary` | Supporting action | `11:63` |
| `Button/Outline` | Secondary action with visible outline | `11:94` |
| `Button/Ghost` | Low-emphasis action | `11:125` |
| `Button/Danger` | Destructive or irreversible action | `11:156` |

Each set has:
- Size: `Small`, `Medium`, `Large`.
- State: `Default`, `Hover`, `Pressed`, `Focused`, `Disabled`.
- Editable text property: `Label`.

Each set contains 15 variants; all five sets contain 75 variants.

Usage rules:
- Use only one Primary action for the highest-priority action in a local page context.
- Use Danger only for destructive actions and pair it with an explicit confirmation for consequential operations.
- Focused must show a visible focus boundary.
- Disabled is a visual state only; the frontend and backend must still enforce whether an action is permitted.
- Icon slots and icon-swap properties are not part of this first component baseline; they can be added when the shared icon library is specified.

### 3.2 Text Input

Component set: `Input` — ID `13:62`.

| Axis | Values |
|---|---|
| Size | Small, Medium, Large |
| State | Default, Focused, Error, Disabled |

There are 12 variants.

Editable text properties:
- `Label`
- `Placeholder`
- `Helper`

The component structure contains a label, an input container with a placeholder, and helper/validation text. The field container uses semantic surface and border tokens; Focused and Error use differentiated border tokens; Disabled uses a subdued surface/text treatment.

Usage rules:
- Keep a persistent visible label; do not rely on placeholder text as the only label.
- Error state must include a readable explanatory message.
- The frontend must connect helper/error content to programmatic form labels and validation semantics.
- Disabled state must not be used as a substitute for permission enforcement.

### 3.3 Attendance Status Badge

Component set: `Badge` — ID `13:87`.

| Axis | Values |
|---|---|
| Size | Small, Medium |
| Status | Present, Late, Absent, Excused, Pending, Neutral |

There are 12 variants and one editable `Label` property.

Default Arabic sample labels:
- Present — حاضر
- Late — متأخر
- Absent — غائب
- Excused — بعذر
- Pending — قيد المراجعة
- Neutral — غير محدد

Each status uses its matching semantic background, text, and border tokens. The badge must always include a text label; color alone is not a valid status communication method.

### 3.4 Card

Component set: `Card` — ID `14:11`.

| Variant property | Values |
|---|---|
| Style | Default, Outlined, Elevated |

There are 3 variants and two editable text properties:
- `Title`
- `Description`

Card styles:
- Default: surface container without a visible border.
- Outlined: surface container with a semantic border.
- Elevated: surface container with the reusable `Shadow/Medium` effect style.

Title and description fills are bound to semantic text variables. Padding, gap, background, and radius are bound to foundation variables.

### 3.5 Navigation Item

Component set: `NavigationItem` — ID `15:11`.

| Variant property | Values |
|---|---|
| State | Default, Hover, Active, Disabled |

There are 4 variants and one editable `Label` property.

Active includes a visible accent indicator and selected-surface treatment. Hover provides an interaction preview. Disabled is a visual state only; the backend permission model remains authoritative.

This first baseline is text-led and does not yet include an icon-swap property. The icon component library and icon accessibility labels are a separate extension.

### 3.6 Alert

Component set: `Alert` — ID `15:24`.

| Variant property | Values |
|---|---|
| Status | Info, Success, Warning, Danger |

There are 4 variants and two editable text properties:
- `Title`
- `Message`

Each alert uses a matching semantic background, border, and title color. The message remains readable and the title identifies the state. Alerts must not replace the protected audit log, server response, or operational incident record.

## 4. Foundation token usage

The component library uses the HUD-03.4 semantic tokens rather than duplicating raw colors in component variants.

| Component property | Token family |
|---|---|
| Button fills and text | `color/action/*`, `color/text/*`, `color/bg/*` |
| Input surface, text, borders and validation | `color/bg/*`, `color/text/*`, `color/border/*`, `color/status/absent/*` |
| Badge status presentation | `color/status/present/*`, `late/*`, `absent/*`, `excused/*`, plus info/neutral semantic colors |
| Card surface and text | `color/bg/surface`, `color/text/primary`, `color/text/secondary` |
| Navigation item | `color/bg/canvas`, `color/bg/subtle`, `color/text/*`, `color/bg/accent` |
| Alert presentation | `color/bg/info`, `success`, `warning`, `danger`, matching text and border tokens |
| Spacing and layout | `spacing/*` |
| Corner radius | `radius/*` |
| Card elevation | `Shadow/Medium` |

The HUD-03.4 foundation revision is version 1.1 and contains 181 variables:
- Primitives: 52.
- Color Light: 46.
- Color Dark: 46.
- Spacing: 11.
- Radius: 7.
- Typography: 19.

The two semantic color collections contain 92 aliases in total, with no broken aliases in the recorded audit.

A separate semantic token `color/action/primary-pressed-text` was added for clear text contrast during the pressed state. Its Light and Dark values both alias to white; the Dark pressed background uses `teal/600`, giving a checked text contrast of 6.57:1. The Figma Primary button's pressed variants were updated to use the dedicated token.

## 5. Showcase

The `Core Components — Showcase` frame (ID `10:15`) contains 28 live instances:

| Showcase section | Instances |
|---|---:|
| Buttons | 7 |
| Inputs | 4 |
| Status badges | 6 |
| Cards | 3 |
| Navigation items | 4 |
| Alerts | 4 |
| **Total** | **28** |

The showcase includes examples of:
- Primary, Secondary, Outline, Ghost, and Danger actions, plus Focused and Disabled button states.
- Default, Focused, Error, and Disabled text inputs with distinct Arabic labels and helper messages.
- All six attendance states.
- The three Card styles.
- Default, Hover, Active, and Disabled navigation items.
- Info, Success, Warning, and Danger alerts with distinct content.

The instances remain linked to their main component sets so that changes to the source component can be reflected in the examples.

## 6. Visual and structural validation

The component sets were inspected structurally and visually.

| Check | Result |
|---|---|
| Component sets | 10 expected sets present |
| Button variants | 75 across five sets |
| Input variants | 12 |
| Badge variants | 12 |
| Card variants | 3 |
| Navigation variants | 4 |
| Alert variants | 4 |
| Total variants | 110 |
| Editable component properties | Present on each set as specified |
| Text property references | Validated for all required text nodes |
| Input border bindings | Present across all 12 variants |
| Badge semantic fill/border bindings | Present |
| Navigation Active indicator | Present |
| Card title/description semantic text bindings | Present across all 3 variants |
| Card elevation | `Shadow/Medium` applied to Elevated |
| Showcase instances | 28 |
| Flattened/image content in Showcase | None |
| Foundation variables | 181; WEB syntax present; no ALL_SCOPES; no broken aliases |

Visually reviewed component sets:
- Button/Primary.
- Button/Outline, including the repaired Pressed border binding.
- Input, including Error, Focused, and Disabled states.
- Badge, including all six status colors.
- Card, including default, outlined, and elevated treatments.
- NavigationItem, including its Active indicator.
- Alert, including all four semantic treatments.
- Full Core Components Showcase.
- Cover page after the Foundations v1.1 variable-count update.

The showcase is a design review surface, not an operational UI. It demonstrates the component states and does not simulate live API data, authorization, form submission, keyboard interaction, or server-side validation.

## 7. Accessibility and behavior requirements for implementation

1. Button labels must describe the action; destructive actions need clear labels and confirmation where required.
2. Focus indicators must remain visible and must not be removed by reset styles.
3. Input labels and validation/help text must be associated programmatically in the frontend.
4. Error state must be conveyed using text and an appropriate semantic role, not color alone.
5. Attendance badges must show the status text, not only a colored chip.
6. Active navigation state must be perceivable without color alone.
7. Alerts must use appropriate live-region semantics in the frontend for important asynchronous messages.
8. All components must preserve Arabic RTL and English LTR behavior.
9. Disabled presentation never replaces backend authorization or validation.
10. Final implementation must be tested against the WCAG 2.2 AA target; the current Figma review is not a conformance certification.

## 8. Boundaries and deferred work

This component baseline does not include:
- Shared Figma team-library publication.
- React/Tailwind implementation or CSS token export.
- Code Connect mappings; these require actual source components in the frontend repository.
- Icon library, icon-swap properties, avatar, checkbox, radio, toggle, select, textarea, date picker, modal, table, pagination, tabs, chart, or data-grid components.
- Storybook, interaction tests, end-to-end tests, or browser accessibility tests.
- Dark-theme component screenshots; the Dark semantic token collection exists, but theme-specific component presentation needs a separate pass compatible with the current Figma plan.
- Production behavior for API calls, authorization, validation, attendance rules, or audit events.

These items belong to later design and implementation work. The current Figma component sets are local editable assets in the Hudoorak Design System file; they are not yet a published shared library or code implementation.

## 9. Acceptance criteria

| ID | Acceptance criterion | Evidence |
|---|---|---|
| HUD-COMP-01 | Five button styles exist with 3 sizes and 5 states each | 5 sets / 75 variants |
| HUD-COMP-02 | Input supports 3 sizes and 4 states | 12 variants |
| HUD-COMP-03 | Badge supports 6 statuses and 2 sizes | 12 variants |
| HUD-COMP-04 | Card supports Default, Outlined, and Elevated | 3 variants |
| HUD-COMP-05 | NavigationItem supports Default, Hover, Active, Disabled | 4 variants |
| HUD-COMP-06 | Alert supports Info, Success, Warning, Danger | 4 variants |
| HUD-COMP-07 | Required text properties are editable and wired to child text | Structural audit |
| HUD-COMP-08 | Visual properties use semantic variables and foundation styles | Variable-binding audit |
| HUD-COMP-09 | All families are represented by reusable instances in Showcase | 28 instances |
| HUD-COMP-10 | Showcase and component sets are visually reviewed | Figma screenshots |
| HUD-COMP-11 | Local library scope is documented accurately | This specification |

## 10. Completion status

HUD-03.5 — Core Components Library is complete and accepted as a Figma design-library baseline.

The component sets, variant counts, editable text properties, semantic bindings, showcase instances, and visual reviews are recorded above. No React source files or CSS were modified, no dependencies were installed, no GitHub source code was changed, and the Figma library was not published to a shared team library.
