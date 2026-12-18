"""Phase 6 tests: exact 11-column CSV/XLSX exports, UTF-8 umlauts, GDPR retention purge, and LIA reviews."""

from __future__ import annotations

import csv
import io

from openpyxl import load_workbook

from app.db.database import db_session
from app.db.models import EXPORT_COLUMNS
from tests.test_phase5_dashboard_api import _seed_sample_leads


def test_csv_and_xlsx_exports_exact_11_columns_and_utf8(client, isolated_env):
    _, db_file = isolated_env
    _seed_sample_leads(db_file)

    # 1. CSV Export
    csv_resp = client.get("/api/exports/csv")
    assert csv_resp.status_code == 200
    text = csv_resp.content.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == EXPORT_COLUMNS
    assert len(rows[0]) == 11
    assert len(rows) == 3
    # Verify umlauts preserved properly
    joined = "\n".join(",".join(r) for r in rows)
    assert "FAU Erlangen-Nürnberg" in joined
    assert "TU München" in joined

    # 2. XLSX Export
    xlsx_resp = client.get("/api/exports/xlsx")
    assert xlsx_resp.status_code == 200
    wb = load_workbook(io.BytesIO(xlsx_resp.content))
    ws = wb.active
    headers = [ws.cell(row=1, column=i).value for i in range(1, 12)]
    assert headers == EXPORT_COLUMNS
    assert ws.max_row == 3
    all_cells = [ws.cell(row=r, column=c).value for r in (2, 3) for c in range(1, 12)]
    assert "FAU Erlangen-Nürnberg" in all_cells


def test_gdpr_reviews_and_retention_purge(client, isolated_env):
    _, db_file = isolated_env
    _seed_sample_leads(db_file)

    # Backdate one lead past retention window (e.g. 2020-01-01)
    with db_session(db_file) as conn:
        conn.execute("UPDATE leads SET discovered_at = '2020-01-01T00:00:00+00:00' WHERE lead_code = 'LD-0001'")

    status_before = client.get("/api/privacy/status").json()
    assert status_before["expired_leads_count"] == 1
    assert status_before["legal_review_recommended"] is True

    purge = client.post("/api/privacy/purge").json()
    assert purge["deleted_leads"] == 1

    remaining = client.get("/api/leads").json()
    assert len(remaining) == 1
    assert remaining[0]["lead_code"] == "LD-0002"

    # Create GDPR Lawful-Basis / Legitimate Interest review record
    rev = client.post(
        "/api/privacy/reviews",
        json={
            "purpose": "Prospective student peer-research at German universities",
            "lawful_basis": "GDPR Art. 6(1)(f) Legitimate Interest (subject to counsel review)",
            "balancing_test_notes": "Minimal public academic snippets only; no emails/phones stored; zero automated messaging.",
            "legal_review_completed": False,
            "reviewer_name": "Project Owner",
        },
    )
    assert rev.status_code == 201
    assert len(client.get("/api/privacy/reviews").json()) == 1

    # Delete entire research project cascades leads
    del_job = client.delete("/api/research/jobs/job-demo")
    assert del_job.status_code == 204
    assert len(client.get("/api/leads").json()) == 0
