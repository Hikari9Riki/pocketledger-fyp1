"""Shared Week 4 IIUM worked example fixture for demos and acceptance tests."""
from __future__ import annotations

import sqlite3
from typing import Any

from services.expenses import create_manual_expense
from services.funding import create_funding
from services.semesters import create_semester, get_categories, list_semesters

DEMO_AS_OF_DATE = "2026-10-28"
DEMO_SEMESTER_NAME = "Semester 1 2026/2027"
DEMO_START_DATE = "2026-10-05"  # Ends 2027-01-10 (14 weeks including holidays)


def seed_week4_demo(conn: sqlite3.Connection) -> dict[str, Any]:
    """Create the official Week 4 IIUM fixture if no semester exists yet."""
    existing = list_semesters(conn)
    if existing:
        return {"seeded": False, "semester_id": existing[0]["semester_id"]}

    sem = create_semester(
        conn,
        semester_name=DEMO_SEMESTER_NAME,
        start_date_str=DEMO_START_DATE,
        rollover_rm="100.00",
        categories=[
            {"category_name": "Food", "planned_sen": 70000},
            {"category_name": "Transportation", "planned_sen": 20000},
            {"category_name": "Academic Materials", "planned_sen": 20000},
            {"category_name": "Mobile & Data", "planned_sen": 10000},
            {"category_name": "Personal & Other", "planned_sen": 20000},
        ],
    )
    sid = int(sem["semester_id"])
    cats = {c["category_name"]: int(c["category_id"]) for c in get_categories(conn, sid)}

    # Funding: RM1,200.00 scholarship received, RM2,000.00 PTPTN pending
    create_funding(
        conn,
        semester_id=sid,
        source_type="Scholarship",
        source_name="University Scholarship",
        amount_sen=120000,
        status="received",
        expected_date="2026-10-05",
        received_date="2026-10-05",
        memo="Semester 1 received stipend",
        request_id="demo-seed-scholarship-001",
    )
    create_funding(
        conn,
        semester_id=sid,
        source_type="PTPTN",
        source_name="PTPTN Disbursement",
        amount_sen=200000,
        status="pending",
        expected_date="2026-11-10",
        memo="Awaiting bank disbursement",
        request_id="demo-seed-ptptn-001",
    )

    # Confirmed expenses: RM200.00 Food + RM150.00 elsewhere = RM350.00 total
    demo_expenses = [
        ("Food", "Mahallah Cafe", "2026-10-07", 8500, "demo-seed-exp-001", "Week 1 meals"),
        ("Transportation", "RapidKL Transit", "2026-10-09", 5000, "demo-seed-exp-002", "Monthly pass"),
        ("Food", "Restoran Maju", "2026-10-14", 6500, "demo-seed-exp-003", "Week 2 meals"),
        ("Academic Materials", "IIUM Bookshop", "2026-10-16", 6000, "demo-seed-exp-004", "Lab workbook"),
        ("Food", "Campus Bistro", "2026-10-21", 5000, "demo-seed-exp-005", "Week 3 meals"),
        ("Mobile & Data", "Prepaid Data Plan", "2026-10-22", 4000, "demo-seed-exp-006", "30-day data"),
    ]
    for cat_name, merchant, tx_date, total_sen, req_id, memo in demo_expenses:
        create_manual_expense(
            conn,
            semester_id=sid,
            category_id=cats[cat_name],
            merchant_name=merchant,
            transaction_date=tx_date,
            total_sen=total_sen,
            request_id=req_id,
            memo=memo,
        )

    return {"seeded": True, "semester_id": sid, "as_of_date": DEMO_AS_OF_DATE}
