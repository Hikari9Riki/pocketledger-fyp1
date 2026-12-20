# UI & Design System

## Colour Tokens (Contrast >= 4.5:1)

| Role | Foreground | Background | Usage |
| --- | --- | --- | --- |
| Body text | `#172B38` | `#FFFFFF` | Available funds, headings, merchants |
| Supporting text | `#485E6B` | `#F5F8FA` | Week labels, dates, hints, page surface |
| Primary action | `#FFFFFF` | `#006858` | Save expense, Record payment |
| Focus outline | `#1554B0` | `#FFFFFF` | Keyboard focus ring (with white gap on filled buttons) |
| Received | `#155B43` | `#E5F6ED` | Checkmark + `"Received"` text |
| Pending / Review | `#774900` | `#FFF2CF` | Clock + `"Pending"` / `"Draft"` / field warning |
| Error / Over plan | `#9C2832` | `#FDEBED` | Over-plan badge, cash shortfall, validation errors |

Planned amounts render as outlined bars; actuals render as solid bars with RM text values. Always pair colour cues with explicit text labels.

## Typography & Formatting

- Local system sans-serif stack (`rem` units, 16 px base).
- Available amount: `32px / 40px`, `700`; screen title: `24px / 32px`, `650`; section/category total: `18px / 26px`, `600`; body/inputs: `16px / 24px`; meta/hints: `14px / 20px`.
- Always use `font-variant-numeric: tabular-nums;` for money columns and right-align numeric columns.
- Money format: `RM1,421.50` (negative: `-RM50.00` plus explicit label `"RM50.00 cash shortfall"` or `"RM500.00 over plan"`).
- Read-only date format: `28 Oct 2026`.
- Week header format: `Week 4 of 14 · 26 Oct – 1 Nov`.
- Control radius: `10px`; panel radius: `14px`.

## Responsive Navigation & Receipt Review

- **Compact (`360 px`):** Persistent bottom 5-item bar (**Home**, **Expenses**, **+ Add**, **Budget**, **Funding**). On Review, show a prominent **View original** button next to Total that toggles an in-page receipt drawer without reloading or discarding form edits, zoom, page, or scroll position.
- **Wide (`1280 px`):** Persistent left navigation rail with prominent **Add expense** button. On Review, render a sticky receipt viewer on the left beside the editable form on the right. On Budget, show the 14-week chart above the dated table and category breakdown.
- Accessibility: Persistent `<label>` on every field, inline error message directly under each field, focus management to first error, keyboard-accessible buttons/links, chart values always mirrored as text/table.

## Official Week 4 IIUM Worked Example

Semester: **Semester 1 2026/2027** (`2026-10-05` to `2027-01-10`, 14 weeks including holidays). Reference date: **28 Oct 2026** (Week 4). Opening rollover: `RM100.00`. Received scholarship: `RM1,200.00`. Pending PTPTN: `RM2,000.00`. Planned budget: `RM1,400.00` (Food: `RM700.00`, other categories: `RM700.00`). Confirmed spend: Food `RM200.00` + other `RM150.00` = `RM350.00`.

| Action | Available funds | Pending aid | Total spent | Food remaining | Budget remaining |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial Week 4 state | `RM950.00` | `RM2,000.00` | `RM350.00` | `RM500.00` | `RM1,050.00` |
| Review RM28.50 food draft | `RM950.00` | `RM2,000.00` | `RM350.00` | `RM500.00` | `RM1,050.00` |
| Confirm RM28.50 food receipt | `RM921.50` | `RM2,000.00` | `RM378.50` | `RM471.50` | `RM1,021.50` |
| Re-upload same file | `RM921.50` | `RM2,000.00` | `RM378.50` | `RM471.50` | `RM1,021.50` |
| Receive RM500.00 partial PTPTN | `RM1,421.50` | `RM1,500.00` | `RM378.50` | `RM471.50` | `RM1,021.50` |
