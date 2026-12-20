"""Dashboard, budget overview, and one-click demo seeding routes."""
from __future__ import annotations

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for

from db.connection import get_db
from routes.helpers import parse_optional_int, resolve_active_semester, wants_json
from services.budget import get_semester_dashboard
from services.demo_seed import seed_week4_demo
from services.errors import PocketLedgerError

bp = Blueprint("dashboard", __name__)


@bp.route("/", methods=["GET"])
@bp.route("/dashboard", methods=["GET"])
def home():
    conn = get_db()
    semesters, active = resolve_active_semester(conn, request.args.get("semester_id"))
    if active is None:
        if wants_json():
            return jsonify({"semester": None, "semesters": []})
        return render_template("dashboard.html", dashboard=None, semesters=[], active_semester=None, active_nav="home")

    selected_week = parse_optional_int(request.args.get("week"))
    as_of = request.args.get("as_of_date") or None
    try:
        dash = get_semester_dashboard(
            conn,
            int(active["semester_id"]),
            as_of_date=as_of,
            selected_week=selected_week,
        )
    except PocketLedgerError:
        dash = get_semester_dashboard(conn, int(active["semester_id"]), selected_week=selected_week)

    if wants_json():
        return jsonify(dash)

    return render_template(
        "dashboard.html",
        dashboard=dash,
        semesters=semesters,
        active_semester=active,
        active_nav="home",
    )


@bp.route("/budget", methods=["GET"])
def budget_view():
    conn = get_db()
    semesters, active = resolve_active_semester(conn, request.args.get("semester_id"))
    if active is None:
        return redirect(url_for("semesters.manage_semesters"))

    selected_week = parse_optional_int(request.args.get("week"))
    as_of = request.args.get("as_of_date") or None
    dash = get_semester_dashboard(
        conn,
        int(active["semester_id"]),
        as_of_date=as_of,
        selected_week=selected_week,
    )
    if wants_json():
        return jsonify(dash)

    return render_template(
        "budget.html",
        dashboard=dash,
        semesters=semesters,
        active_semester=active,
        active_nav="budget",
    )


@bp.route("/demo/seed", methods=["POST"])
def demo_seed():
    conn = get_db()
    result = seed_week4_demo(conn)
    if wants_json():
        return jsonify(result), 201 if result.get("seeded") else 200
    if result.get("seeded"):
        flash(
            "Loaded the Week 4 IIUM sample semester (RM950.00 available, RM2,000.00 pending PTPTN, RM350.00 spent).",
            "success",
        )
    else:
        flash("A semester already exists, so sample data was not added.", "info")
    return redirect(url_for("dashboard.home", semester_id=result["semester_id"]))
