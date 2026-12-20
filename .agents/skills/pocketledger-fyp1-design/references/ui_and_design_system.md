# UI & Design System (v3 Consumer Visual UX)

## Core Colour Tokens (Contrast >= 4.5:1)

| Role | Foreground | Background | Usage |
| --- | --- | --- | --- |
| Body text | `#172B38` | `#FFFFFF` | Available funds, headings, merchants |
| Supporting text | `#485E6B` | `#F5F8FA` | Dates, short hints, page surface |
| Primary action | `#FFFFFF` | `#006858` | Save, Scan receipt, Mark received |
| Focus outline | `#1554B0` | `#FFFFFF` | Keyboard focus ring (with white gap on filled buttons) |
| Received | `#155B43` | `#E5F6ED` | Checkmark + `"Received"` |
| Pending / Review | `#774900` | `#FFF2CF` | Clock + `"Pending"` / `"Draft"` / warning |
| Error / Over plan | `#9C2832` | `#FDEBED` | Over-plan badge, cash shortfall, field errors |

## Category Donut & Icon-Badge Palette (Max 5 Slices + Other)

Separate adjacent SVG donut arcs with a `2 px` white gap so colour is never the sole boundary cue.

| Category | Chart / Icon Stroke | Badge Tint | Icon Cue |
| --- | --- | --- | --- |
| Food | `#006858` | `#E5F6ED` | Utensils |
| Transport | `#1D5FBF` | `#EAF1FC` | Bus |
| Academic | `#6B3FA0` | `#F2ECFA` | Book |
| Mobile & Data | `#0E7490` | `#E6F6F9` | Phone |
| Personal | `#B45309` | `#FEF3C7` | Bag |
| Other (6th+) | `#526675` | `#EDF1F4` | Grid |
| Empty track (`RM0.00`) | `#CBD7DE` | `#E3ECF0` | Neutral ring |

## Typography, Money & Consumer Word Budgets

- Local system sans-serif stack (`rem`, 16 px base), `font-variant-numeric: tabular-nums` on every RM amount.
- Format money as `RM1,421.50` (`-RM50.00` + `"RM50.00 cash shortfall"` or `"RM500.00 over plan"`).
- Short unambiguous dates: `28 Oct 2026` (or `28 Oct` inside active semester). Week chip: `Week 4 · 26 Oct – 1 Nov`.
- Word budgets: titles **1–3 words**, buttons **1–3 words**, badges **1–2 words**, hints **≤ 8 words**. Never display CLI commands, library names, revision numbers, raw blur floats, or developer banners in student views.

## App Shell, Scroll Feel & M3 Motion

- **Viewport & Scroll:** `100dvh` locked app shell with inner `.scroll-viewport` (`overflow-y: auto; overscroll-behavior-y: contain; -webkit-overflow-scrolling: touch;`), frosted sticky top bar, safe-area inset on bottom nav, and horizontal `scroll-snap-type: x proximity` pill strips for weeks and categories.
- **Responsive Tiers:** Phone (`320–480 px` single-column + bottom 5-item nav + slide-up sheets), Tablet (`481–899 px` 2-col bento Balance + Donut), Desktop (`900–1440 px` persistent left rail + bento Home + sticky 2-pane receipt review).
- **M3 Motion Easing:** `--ease-standard: cubic-bezier(0.2, 0, 0, 1)`, `--ease-enter: cubic-bezier(0.05, 0.7, 0.1, 1)`, `--ease-exit: cubic-bezier(0.3, 0, 0.8, 0.15)`. Donut draw-in `420 ms`, slice pop `180 ms`, progress bar fill `320 ms`, button press `scale(0.98)` `90 ms`, bottom-sheet slide `260 ms`/`180 ms`. Full `@media (prefers-reduced-motion: reduce)` parity; no rolling balance counters.

## Official Week 4 IIUM Worked Example

Semester: **Semester 1 2026/2027** (`2026-10-05` to `2027-01-10`). Reference date: **28 Oct 2026** (Week 4). Opening rollover `RM100.00`, received scholarship `RM1,200.00`, pending PTPTN `RM2,000.00`, planned `RM1,400.00` (Food `RM700.00`), spent `RM350.00` (Food `RM200.00` / `57%`, Academic `RM60.00` / `17%`, Transport `RM50.00` / `14%`, Mobile `RM40.00` / `11%`) → Available `RM950.00`, Pending `RM2,000.00`, Remaining plan `RM1,050.00`.
