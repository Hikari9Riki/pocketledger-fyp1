# Acceptance Tests (F1–F24)

FYP1 verifies **F1–F22** and **F24** on the local Flask prototype. **F23** is reserved for the final standalone Flutter phone app in airplane mode.

Baseline fixture: `RM950.00` available, `RM2,000.00` pending, `RM350.00` spent (`RM200.00` Food), `RM1,400.00` planned (`RM700.00` Food), semester `5 Oct 2026`–`10 Jan 2027`.

| ID | Scenario | Expected Result |
| --- | --- | --- |
| F1 | Upload clear JPG and PNG | Each creates a draft; spending remains `RM350.00` |
| F2 | Upload 2-page PDF with one final total | Ordered pages, one draft, one final total |
| F3 | Corrupt file or >16 MiB upload | Recoverable error (`400`/`413`/`422`), zero expense |
| F4 | Blurred receipt with missing total | Retake/warnings shown, total blank (`Enter the total printed on the receipt.`), manual edit allowed |
| F5 | Correct date and Food to `RM28.50`, confirm | Available `RM921.50`, Food left `RM471.50`, hash uses corrected fields |
| F6 | Confirm file, upload identical bytes again | Existing expense returned; 1 document, 1 expense |
| F7 | Retake photo or manual entry matching details | Flagged as possible duplicate across input methods |
| F8 | Two `RM7.50` meals same stall/day, distinct refs | Both refs shown; explicit distinct-purchase resolution saves both |
| F9 | Double-click / retry same `request_id` | One expense, one debit, recoverable saved result |
| F10 | Add `RM500.00` pending aid | Pending rises to `RM2,500.00`; available stays `RM950.00` |
| F11 | Receive `RM2,000.00` twice with same `request_id` | Available `RM2,950.00`, pending `RM0.00` |
| F12 | Receive `RM500.00` of `RM2,000.00` twice | Available `RM1,450.00`, pending `RM1,500.00`, 1 payment |
| F13 | Try `4 Oct`, `5 Oct`, `10 Jan`, `11 Jan` | Only `5 Oct` (Week 1) and `10 Jan` (Week 14) accepted |
| F14 | Manual `RM7.50` lunch | Available `RM942.50`; no receipt required |
| F15 | Spend `RM1,000.00` on Food | `RM50.00` cash shortfall and `RM500.00` over Food plan |
| F16 | Close term with `RM100.00` left, retry | One successor term with `RM100.00` opening rollover |
| F17 | Restart app after saving draft & expense | Draft, expense, funding, and budgets persist |
| F18 | Offline laptop run | Zero external CDN URLs; local assets, OCR, SQLite work offline |
| F19 | Break expense on `16 Nov`, inspect `23 Nov` | `16 Nov` in Week 7, `23 Nov` starts Week 8, end stays `10 Jan` |
| F20 | Edit `RM28.50` → `RM26.50`, retry | Available `RM923.50`, 1 expense, original evidence kept |
| F21 | Move `RM10` Food (W4) → Transport (W7); stale & closed edits | W4 Food `-RM10`, W7 Transport `+RM10`, total unchanged; invalid edits rejected |
| F22 | Copy upload, genuine later meal (`12:15` vs `18:40`), colliding edit | Copy reopens first; verified distinct time+reason allows second (`RM15.00`); unresolved match blocked |
| F23 | Flutter only · Phone airplane mode | Reserved for standalone Flutter milestone |
| F24 | Responsive Flask at `360 px` and `1280 px` | Draft survives drawer/split view; upload & manual work without webcam; totals match |

## Failure, Concurrency & v3 Consumer UX Checks

- Rollback between receipt update and expense insert leaves draft unconfirmed with zero debit.
- Category from another semester is rejected with entered fields preserved.
- Two different `request_id` calls receiving `RM1,500` each against `RM2,000` pending: second is rejected and shows `RM500.00` remaining.
- Backup and restore into an empty directory preserves database totals and original receipt previews.
- **v3 Consumer Clarity:** Zero CLI commands, library names (`OpenCV`, `RapidOCR`, `PyMuPDF`, `SQLite`, `SHA-256`), raw blur floats, revision IDs, or developer banners visible in student screens.
- **v3 Spending Donut:** Reconciles to confirmed category totals, caps at 5 slices + `Other`, updates centre label on tap/keyboard focus, and renders a neutral ring at `RM0.00`.
- **v3 Scroll & Motion:** `100dvh` app shell (`overscroll-behavior-y: contain`), horizontal `scroll-snap-type: x proximity` pill strips without page overflow at `360 px`, and `prefers-reduced-motion` support.
