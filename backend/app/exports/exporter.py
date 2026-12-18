"""CSV (UTF-8 BOM) and Excel XLSX exporters implementing the exact 11-column Lead schema."""

from __future__ import annotations

import csv
import io
import sqlite3

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.db.models import EXPORT_COLUMNS
from app.privacy.sanitizer import sanitize_text


def _lead_row_to_11_tuple(r: sqlite3.Row) -> list[str | int]:
    return [
        r["lead_code"],
        sanitize_text(r["name_or_username"]),
        sanitize_text(r["university"]),
        sanitize_text(r["program_degree"]),
        r["student_status"],
        r["platform"],
        r["profile_url"],
        sanitize_text(r["public_context_snippet"]),
        int(r["match_score"]),
        sanitize_text(r["drafted_outreach_message"]),
        r["outreach_status"],
    ]


def generate_csv_bytes(rows: list[sqlite3.Row]) -> bytes:
    """Return UTF-8 with BOM CSV bytes containing the exact 11 columns in order."""
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(EXPORT_COLUMNS)
    for r in rows:
        writer.writerow(_lead_row_to_11_tuple(r))
    return buf.getvalue().encode("utf-8-sig")


def generate_xlsx_bytes(rows: list[sqlite3.Row]) -> bytes:
    """Return formatted Excel .xlsx bytes containing the exact 11 columns in order."""
    wb = Workbook()
    ws = wb.active
    ws.title = "University Leads"

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    ws.append(EXPORT_COLUMNS)
    for col_idx in range(1, len(EXPORT_COLUMNS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

    for r in rows:
        ws.append(_lead_row_to_11_tuple(r))

    # Apply readable widths and text wrap
    widths = [12, 24, 34, 26, 20, 18, 42, 52, 16, 54, 18]
    for idx, width in enumerate(widths, start=1):
        col_letter = get_column_letter(idx)
        ws.column_dimensions[col_letter].width = width
        for row_idx in range(2, len(rows) + 2):
            c = ws.cell(row=row_idx, column=idx)
            c.alignment = Alignment(vertical="top", wrap_text=True)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:K{max(1, len(rows) + 1)}"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
