"""CLI script to seed the official Week 4 IIUM worked example into instance/pocketledger.sqlite3."""
from __future__ import annotations

from app import create_app
from db.connection import connect_db
from services.demo_seed import seed_week4_demo


def main() -> None:
    flask_app = create_app()
    conn = connect_db(flask_app.config["DATABASE_PATH"])
    try:
        result = seed_week4_demo(conn)
    finally:
        conn.close()
    if result["seeded"]:
        print(
            f"Seeded semester_id={result['semester_id']} "
            f"(as_of_date={result['as_of_date']}: RM950.00 available, RM2,000.00 pending, RM350.00 spent)."
        )
    else:
        print(f"Database already has semester_id={result['semester_id']}; no changes made.")


if __name__ == "__main__":
    main()
