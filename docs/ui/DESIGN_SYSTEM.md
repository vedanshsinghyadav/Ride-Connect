# RideConnect — UI/UX Design System & Component Specification

> **Design Philosophy**: *Calm, trust-first student ride-sharing.* Every screen communicates that students are discovering and sharing **already-planned journeys** (`EXISTING_CAB` or `PERSONAL_VEHICLE`)—never booking a commercial taxi or dispatching a driver.  
> **Target Stack**: React 18 + TypeScript + Vite (Web), React Native Expo (Phase 8 Android).

---

## 1. Color Palette & Theme Tokens (Light & Dark)

| Token | Light Theme | Dark Theme | Usage |
|---|---|---|---|
| `--bg-canvas` | `#F8FAFC` | `#0B132B` (Deep Navy) | App background |
| `--bg-surface` | `#FFFFFF` | `#111C3D` | Cards, sheets, modals |
| `--bg-elevated` | `#F1F5F9` | `#1A2954` | Inputs, secondary panels |
| `--text-primary` | `#0F172A` | `#F8FAFC` | Headings, body copy (>= 4.5:1 AA) |
| `--text-secondary` | `#475569` | `#94A3B8` | Metadata, timestamps |
| `--brand-primary` | `#1C64F2` (Electric Blue) | `#3B82F6` | Primary CTAs, active tabs |
| `--accent-verified` | `#10B981` (Emerald Green) | `#34D399` | Verified Student badge, `AGREED` status |
| `--badge-cab` | `#0EA5E9` | `#38BDF8` | `EXISTING_CAB` badge |
| `--badge-personal` | `#8B5CF6` | `#A78BFA` | `PERSONAL_VEHICLE` badge |
| `--status-warning` | `#F59E0B` | `#FBBF24` | `PENDING`, `WAITLISTED` |
| `--status-danger` | `#DC2626` | `#EF4444` | SOS trigger, `CANCELLED`, errors |
| `--border-subtle` | `#E2E8F0` | `#243668` | Hairline dividers, card borders |

---

## 2. Typography, Spacing, Radii & Elevation

- **Font Family**: `Inter, system-ui, -apple-system, sans-serif` (UI) + `JetBrains Mono` (participation codes, receipt IDs).
- **Type Scale**: `Display 28/36 (700)`, `H1 22/28 (700)`, `H2 18/24 (600)`, `Body 15/22 (400)`, `Caption 13/18 (500)`, `Micro 11/16 (600)`.
- **Spacing Scale (4px base)**: `4, 8, 12, 16, 20, 24, 32, 48`.
- **Border Radius**: `sm: 8px` (inputs/chips), `md: 12px` (cards), `lg: 16px` (modals/sheets), `full: 9999px` (pills/avatars).
- **Shadows**: Minimal in light mode (`0 1px 3px rgba(15,23,42,0.08)`), border-defined in dark mode (`1px solid var(--border-subtle)`).
- **Multilingual (i18n)**: Supports **English**, **Hindi (Devanagari)**, and **Hinglish** switcher in top bar & Settings.

---

## 3. Responsive Breakpoints & Navigation Architecture

| Breakpoint | Target | Primary Navigation | Layout Behavior |
|---|---|---|---|
| `360px – 639px` | Small & standard mobile | **Bottom Tab Bar** (`Home`, `Search`, `Post`, `Chats`, `Safety/Profile`) | Single-column cards; Map/List toggle |
| `640px – 1023px` | Large phone / Tablet | **Compact Rail + Top Bar** | 2-column ride grid or split drawer |
| `1024px – 1440px+` | Laptop / Desktop | **Left Sidebar (240px) + Top Header** (with SOS quick-pill & Theme/Lang toggle) | Split Map + Ride List (50/50) |

---

## 4. Component Library & 8 Interaction States

Every core interactive component (`Button`, `Input`, `RideCard`, `JoinRequestCard`, `StatusBadge`, `Modal`, `Toast`, `ChatBubble`, `SOSButton`) defines:
1. **Default**: Clean resting state with clear affordance.
2. **Hover**: Subtle elevation/tint shift (`#1754CC` on primary CTA).
3. **Focus**: High-contrast `2px` focus ring (`outline: 2px solid #3B82F6; outline-offset: 2px`) for keyboard/screen-reader accessibility.
4. **Active**: `scale(0.98)` press feedback.
5. **Disabled**: `opacity: 0.45`, `cursor: not-allowed`, non-interactive.
6. **Loading**: Inline spinner / skeleton shimmer preserving layout height (prevents CLS).
7. **Success**: Emerald checkmark + non-blocking toast (`"Join request sent"`).
8. **Error**: Inline field message + accessible `aria-live="polite"` banner + retry action on network failure.

**System States**:
- **Empty State**: Helpful illustration + clear next action (e.g., *"No matching rides yet — widen radius or post your own journey"*).
- **Offline State**: Top banner (*"You are offline — showing cached upcoming rides; SOS SMS fallback info available"*).
- **Permission-Denied State**: Explains *why* GPS/notification permission is needed before prompting OS dialog.

---

## 5. Accessibility Checklist (WCAG 2.1 AA)

- Minimum `4.5:1` contrast for normal text, `3:1` for large text and UI borders.
- Minimum `44x44px` touch targets on all mobile buttons (especially **SOS** and **Approve/Reject**).
- Full keyboard navigation (`Tab`, `Enter`, `Escape` on modals) and semantic `<main>`, `<nav>`, `<button>`, `aria-label` attributes.
- Never rely on color alone for status (`PENDING`, `ACCEPTED`, `EXISTING_CAB`, `PERSONAL_VEHICLE` always pair icon + text label).
