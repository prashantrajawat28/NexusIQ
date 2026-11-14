---
version: "2.0"
name: NexusIQ Enterprise AI
description: >-
  Architectural Slate & Dark Telemetry design system for NexusIQ — a multi-agent
  enterprise RAG, federated SQL, and plug-and-play website widget platform.
  Enforces 90-95% neutral architectural slate surfaces (#F8FAFC canvas, #FFFFFF
  cards, #E2E8F0 hairlines), <3% royal blue accent (#2563EB), high-contrast
  dark code/telemetry panels (#0F172A), max 2-box nesting with 1px divide-y rows,
  and >=12px-13px typography floor.
colors:
  primary: "#2563EB"
  primary-hover: "#1D4ED8"
  primary-active: "#1E40AF"
  on-primary: "#FFFFFF"
  secondary: "#10B981"
  on-secondary: "#FFFFFF"
  tertiary: "#0EA5E9"
  on-tertiary: "#FFFFFF"
  canvas: "#F8FAFC"
  surface: "#FFFFFF"
  surface-subtle: "#F1F5F9"
  surface-terminal: "#0F172A"
  surface-terminal-elevated: "#1E293B"
  ink: "#0F172A"
  ink-muted: "#475569"
  ink-subtle: "#64748B"
  ink-on-terminal: "#F8FAFC"
  hairline: "#E2E8F0"
  hairline-strong: "#CBD5E1"
  hairline-terminal: "#1E293B"
  success: "#059669"
  warning: "#D97706"
  error: "#DC2626"
typography:
  headline-xl:
    fontFamily: Hanken Grotesk
    fontSize: 32px
    fontWeight: "700"
    lineHeight: 40px
    letterSpacing: -0.025em
  headline-lg:
    fontFamily: Hanken Grotesk
    fontSize: 24px
    fontWeight: "600"
    lineHeight: 32px
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Hanken Grotesk
    fontSize: 18px
    fontWeight: "600"
    lineHeight: 26px
    letterSpacing: -0.015em
  headline-sm:
    fontFamily: Hanken Grotesk
    fontSize: 15px
    fontWeight: "600"
    lineHeight: 22px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: "400"
    lineHeight: 26px
    letterSpacing: -0.005em
  body-md:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: "400"
    lineHeight: 22px
    letterSpacing: 0em
  body-sm:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: "400"
    lineHeight: 18px
    letterSpacing: 0em
  label-lg:
    fontFamily: Inter
    fontSize: 13px
    fontWeight: "500"
    lineHeight: 18px
    letterSpacing: 0.01em
  label-md:
    fontFamily: Inter
    fontSize: 12px
    fontWeight: "600"
    lineHeight: 16px
    letterSpacing: 0.03em
  code-md:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: "400"
    lineHeight: 20px
    letterSpacing: -0.01em
  code-sm:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: "500"
    lineHeight: 16px
    letterSpacing: 0em
  metric-tabular:
    fontFamily: JetBrains Mono
    fontSize: 14px
    fontWeight: "600"
    lineHeight: 20px
    letterSpacing: -0.02em
rounded:
  xs: 4px
  sm: 6px
  md: 8px
  lg: 12px
  xl: 16px
  full: 9999px
---

# NexusIQ — Enterprise Design System Specification (`DESIGN.md`)

## 1. Visual Theme & Atmosphere
- **Design Philosophy**: Architectural Slate & Dark Telemetry — combining the crisp structural clarity of Stripe/Linear with high-contrast dark terminal blocks (`#0F172A`) for live agent execution traces, verified SQL queries, SHA-256 audit chains, and 1-line Shadow DOM embed snippets.
- **Atmosphere Keywords**: Clinical precision, 90–95% neutral canvas, zero baby-blue container washes, shallow flat `1px` dividers, deterministic telemetry.
- **One-Line Pitch**: Built for AI architects, security officers, and operations leads who need auditable multi-agent reasoning in a distraction-free workspace.

---

## 2. Color Palette & Roles

All colors must be consumed via CSS custom properties (zero hardcoded arbitrary hex values in components). RGB helper channels are declared for deterministic `rgba()` opacity composition.

```css
:root {
  /* Primary Brand & Focus */
  --color-primary: #2563EB;
  --color-primary-rgb: 37, 99, 235;
  --color-primary-hover: #1D4ED8;
  --color-primary-active: #1E40AF;
  --color-on-primary: #FFFFFF;

  /* Semantic Status & Technical Accents */
  --color-secondary: #10B981;
  --color-secondary-rgb: 16, 185, 129;
  --color-tertiary: #0EA5E9;
  --color-tertiary-rgb: 14, 165, 233;
  --color-warning: #D97706;
  --color-warning-rgb: 217, 119, 6;
  --color-error: #DC2626;
  --color-error-rgb: 220, 38, 38;

  /* Architectural Neutral Slate Ladder (90-95% of UI) */
  --bg-canvas: #F8FAFC;
  --bg-canvas-rgb: 248, 250, 252;
  --surface-card: #FFFFFF;
  --surface-card-rgb: 255, 255, 255;
  --surface-subtle: #F1F5F9;
  --surface-subtle-rgb: 241, 245, 249;
  --border-hairline: #E2E8F0;
  --border-hairline-rgb: 226, 232, 240;
  --border-strong: #CBD5E1;

  /* Ink / Typography */
  --ink-primary: #0F172A;
  --ink-primary-rgb: 15, 23, 42;
  --ink-secondary: #475569;
  --ink-muted: #64748B;

  /* Dark Terminal / Code / Telemetry Surfaces */
  --surface-terminal: #0F172A;
  --surface-terminal-rgb: 15, 23, 42;
  --surface-terminal-elevated: #1E293B;
  --border-terminal: #1E293B;
  --ink-terminal: #F8FAFC;
  --ink-terminal-muted: #94A3B8;
  --ink-terminal-cyan: #38BDF8;
  --ink-terminal-emerald: #34D399;
}
```

| Role | Token | Hex | RGB | Contrast vs White / Canvas |
| :--- | :--- | :--- | :--- | :--- |
| App Canvas | `--bg-canvas` | `#F8FAFC` | `248, 250, 252` | Ground |
| Primary Card Surface | `--surface-card` | `#FFFFFF` | `255, 255, 255` | Elevated ground |
| Table Header / Subtle Row | `--surface-subtle` | `#F1F5F9` | `241, 245, 249` | Subtle contrast |
| Primary Hairline Divider | `--border-hairline` | `#E2E8F0` | `226, 232, 240` | Crisp 1px structure |
| Primary Action Accent | `--color-primary` | `#2563EB` | `37, 99, 235` | `>= 5.1:1` with white |
| Affirmative / Live Signal | `--color-secondary` | `#10B981` | `16, 185, 129` | Semantic positive |
| Technical Code / Stream | `--color-tertiary` | `#0EA5E9` | `14, 165, 233` | Semantic info/cyan |
| Dark Telemetry Surface | `--surface-terminal` | `#0F172A` | `15, 23, 42` | `17.4:1` with `#F8FAFC` |

---

## 3. Typography Rules

Google Fonts import:
```css
@import url('https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@500;600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600&display=swap');
```

Font stacks:
- `--font-display`: `'Hanken Grotesk', 'Inter', system-ui, -apple-system, sans-serif`
- `--font-sans`: `'Inter', system-ui, -apple-system, sans-serif`
- `--font-mono`: `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace`

| Level | Font Family | Size | Weight | Line Height | Tracking | Usage |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `headline-xl` | Hanken Grotesk | `32px` | `700` | `40px` | `-0.025em` | Primary page KPI / hero metric |
| `headline-lg` | Hanken Grotesk | `24px` | `600` | `32px` | `-0.02em` | Screen / module title |
| `headline-md` | Hanken Grotesk | `18px` | `600` | `26px` | `-0.015em` | Split-pane header |
| `headline-sm` | Hanken Grotesk | `15px` | `600` | `22px` | `-0.01em` | Card header & panel title |
| `body-lg` | Inter | `16px` | `400` | `26px` | `-0.005em` | AI conversational answers & citations |
| `body-md` | Inter | `14px` | `400` | `22px` | `0em` | Standard UI copy, table cells, inputs |
| `body-sm` | Inter | `13px` | `400` | `18px` | `0em` | Helper descriptions & timestamps |
| `label-lg` | Inter | `13px` | `500` | `18px` | `0.01em` | Primary buttons & tabs |
| `label-md` | Inter | `12px` | `600` | `16px` | `0.03em` | Table column heads & nav labels |
| `code-md` | JetBrains Mono | `13px` | `400` | `20px` | `-0.01em` | SQL queries, AST diffs, embed snippet |
| `code-sm` | JetBrains Mono | `12px` | `500` | `16px` | `0em` | Status pills, latencies, chunk IDs |
| `metric-tabular` | JetBrains Mono | `14px` | `600` | `20px` | `-0.02em` | `font-variant-numeric: tabular-nums` |

**Typography Floor**: Never render visible UI text below `12px`. All metrics and timestamps enforce `font-variant-numeric: tabular-nums`.

---

## 4. Component Stylings

### Buttons (All 5 States)
```css
.nx-btn-primary {
  height: 36px;
  padding: 0 14px;
  border-radius: 6px;
  background: var(--color-primary);
  color: var(--color-on-primary);
  font-family: var(--font-sans);
  font-size: 13px;
  font-weight: 500;
  border: 1px solid transparent;
  transition: background-color 150ms ease, transform 100ms ease, box-shadow 150ms ease;
}
.nx-btn-primary:hover { background: var(--color-primary-hover); }
.nx-btn-primary:active { background: var(--color-primary-active); transform: scale(0.985); }
.nx-btn-primary:focus-visible { outline: none; box-shadow: 0 0 0 2px #FFFFFF, 0 0 0 4px var(--color-primary); }
.nx-btn-primary:disabled { background: var(--surface-subtle); color: var(--ink-muted); cursor: not-allowed; opacity: 0.65; }

.nx-btn-secondary {
  height: 36px;
  padding: 0 14px;
  border-radius: 6px;
  background: var(--surface-card);
  color: var(--ink-primary);
  border: 1px solid var(--border-hairline);
}
.nx-btn-secondary:hover { background: var(--surface-subtle); border-color: var(--border-strong); }
.nx-btn-secondary:active { background: #E2E8F0; transform: scale(0.985); }
.nx-btn-secondary:focus-visible { outline: none; box-shadow: 0 0 0 2px #FFFFFF, 0 0 0 4px var(--color-primary); }
.nx-btn-secondary:disabled { background: var(--bg-canvas); color: #94A3B8; border-color: var(--border-hairline); cursor: not-allowed; }
```

### Cards & 2-Box Max Nesting Rule
- Surface `#FFFFFF`, `1px solid var(--border-hairline)`, `border-radius: 8px`.
- Inner lists (execution trace steps, table rows, RBAC rows, MCP payload parameters) must use `1px divide-y var(--border-hairline)` rows instead of nested bordered cards inside cards.

### Dark Terminal & Trace Surfaces
```css
.nx-terminal {
  background: var(--surface-terminal);
  color: var(--ink-terminal);
  border: 1px solid var(--border-terminal);
  border-radius: 8px;
  font-family: var(--font-mono);
  font-size: 13px;
}
.nx-terminal-row {
  border-bottom: 1px solid var(--surface-terminal-elevated);
  padding: 10px 14px;
}
```

### Inputs & Selects
- Height `36px` (`40px` in composer/widget), background `#FFFFFF`, border `1px solid var(--border-strong)`, radius `6px`.
- Focus: `border-color: var(--color-primary); box-shadow: 0 0 0 3px rgba(var(--color-primary-rgb), 0.15)`.
- Disabled: `background: var(--surface-subtle); color: var(--ink-muted); cursor: not-allowed`.

### Navigation Rail & Active State
- Fixed `240px` left rail on `#F8FAFC` with `1px solid #E2E8F0` right hairline.
- Active item uses `#FFFFFF` or `#F1F5F9` surface, `#0F172A` semibold text, and a `2px` `#2563EB` left indicator bar (no blue-tinted pill wash).

---

## 5. Layout Principles
- **Viewport-Locked Desktop Shells**: Primary application screens target `1440x960` / `1440x1024` split-pane bento layouts (`12` columns, `24px` gutter, `24px–32px` margins) with independent pane scrolling rather than unbounded `3,000px–4,000px` vertical page stacking.
- **Spacing Scale**: `4, 8, 12, 16, 24, 32, 48px` strict 4/8pt rhythm.
- **Widget Touch Targets**: Floating embeddable widget (`<nexusiq-widget>`) enforces `44px x 44px` minimum interactive button/chip targets.

---

## 6. Depth & Elevation
- **Level 0 (Canvas)**: `#F8FAFC` — zero shadow.
- **Level 1 (Cards & Panes)**: `#FFFFFF`, `1px solid #E2E8F0`, shadow `0 1px 2px rgba(15, 23, 42, 0.04)`.
- **Level 2 (Popovers / Floating Widget Launcher)**: `1px solid #CBD5E1`, shadow `0 8px 24px -4px rgba(15, 23, 42, 0.08)`.
- **Level 3 (HITL Modals & Command Palette)**: `rgba(15, 23, 42, 0.45)` scrim, `backdrop-filter: blur(4px)`, `0 20px 25px -5px rgba(15, 23, 42, 0.12)`.

---

## 7. Animation & Interaction
- **Motion Tier**: `L1` Refined Functional Micro-Interactions (`150ms cubic-bezier(0.2, 0, 0, 1)`).
- **Completion State Rule**: Completed agent steps render static `check_circle` emerald icons; spinner animations (`animate-spin`) are allowed **only** on live in-flight streaming operations.
- **Reduced Motion Fallback**:
  ```css
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after {
      animation-duration: 0.01ms !important;
      animation-iteration-count: 1 !important;
      transition-duration: 0.01ms !important;
    }
  }
  ```

---

## 8. Do's and Don'ts (Enterprise Anti-Slop Guardrails)
1. **DO** keep 90–95% of every console screen pure neutral slate (`#FFFFFF`, `#F8FAFC`, `#F1F5F9`, `#E2E8F0`).
2. **DO** render SQL queries, execution traces, AST checks, cryptographic hashes, and SDK embed snippets inside `#0F172A` dark terminal surfaces.
3. **DO** keep Tailwind `borderRadius.full` set to `"9999px"` so avatars, status dots, and pills are true circles/pills.
4. **DO** flatten repeated items into `1px divide-y` horizontal rows inside a single bordered card (max 2-box nesting depth).
5. **DO NOT** wash cards, sidebars, or table headers in baby-blue Material-3 tints (`#e5eeff`, `#dce9ff`, `#f8f9ff`).
6. **DO NOT** render violet/lavender (`#7c3aed`, `#a855f7`) as a brand accent or default swatch; use Royal Blue (`#2563EB`), Emerald (`#10B981`), Cyan (`#0EA5E9`), and Amber (`#D97706`).
7. **DO NOT** place decorative emojis (`👋`, `🚀`) inside enterprise greetings, headings, or table badges.
8. **DO NOT** run infinite `animate-spin` or `animate-ping` animations on completed steps or static status banners.
9. **DO NOT** drop body/badge typography below `12px` (`13px` preferred for readable metadata).
10. **DO NOT** let admin screens stretch vertically past `1400px–1600px` when side-by-side 12-column split panes fit the full workflow above the fold.

---

## 9. Responsive Behavior & Agent Prompt Guide
- **Desktop (`>= 1280px`)**: `240px` persistent left rail + `12-column` split workspace (`calc(100vh - 56px)`).
- **Tablet (`768px–1279px`)**: Collapsible `64px` icon rail + stacked `8-column` panes.
- **Mobile / Widget (`< 768px`)**: Bottom/drawer navigation + single-column cards + `>= 44px` tap targets.
- **Agent Quick Reference**: *"Apply the NexusIQ Enterprise AI v2 design system from DESIGN.md: pure neutral slate surfaces (#F8FAFC canvas, #FFFFFF cards, #E2E8F0 1px borders), #0F172A dark telemetry/SQL blocks, <3% #2563EB accent, 9999px rounded pills, max 2-box nesting via divide-y rows, and viewport-locked 12-column split panes."*
