"""Downloadable blank Excel (.xlsx) & CSV template utilities for EDULERT.

IMPORTANT (Production Mode):
- Contains NO automatic database seeding, NO demo user accounts, and NO fabricated student data.
- Templates exist solely as clean input sheets for entering real school assessment records.
"""

from __future__ import annotations

import csv
import io


TEMPLATE_HEADERS = [
    "student_id",
    "student_name",
    "grade",
    "section",
    "school_id",
    "region",
    "subject",
    "topic",
    "assessment_name",
    "assessment_date",
    "marks_obtained",
    "max_marks",
    "gender",
]


def generate_sample_csv_template() -> str:
    """Return a clean header-only CSV template (plus 1 clearly marked format-guide row)."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(TEMPLATE_HEADERS)
    writer.writerow(
        ["TEMPLATE-DELETE-ME", "Replace with real student name", "Class 10", "10-A", "SCHOOL-CODE", "District Name", "Mathematics", "Differentiation", "Week 1 Test", "2026-10-30", "38", "50", ""]
    )
    return output.getvalue()


def generate_excel_template_bytes() -> bytes:
    """Return a clean, formatted multi-sheet .xlsx workbook ready for real school records."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = openpyxl.Workbook()

    # Sheet 1: Data entry sheet (placed first so Auto-Upload reads it immediately!)
    ws = wb.active
    ws.title = "Assessments"
    header_fill = PatternFill(start_color="204CE5", end_color="204CE5", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=11)

    for col_idx, col_name in enumerate(TEMPLATE_HEADERS, start=1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = max(16, len(col_name) + 4)

    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    # Helpful dropdown validations for Class & Section columns
    sec_dv = DataValidation(type="list", formula1='"10-A,10-B,10-C,10-D"', allow_blank=True)
    sec_dv.promptTitle = "Section"
    sec_dv.prompt = "Select 10-A, 10-B, 10-C, 10-D or type your own section."
    sec_dv.errorStyle = "information"
    ws.add_data_validation(sec_dv)
    sec_dv.add("D2:D5000")

    subj_dv = DataValidation(type="list", formula1='"Mathematics,Science,English,Social Studies,Computer Science"', allow_blank=True)
    subj_dv.errorStyle = "information"
    ws.add_data_validation(subj_dv)
    subj_dv.add("G2:G5000")

    # Sheet 2: Instructions
    info = wb.create_sheet("Instructions")
    info.column_dimensions["A"].width = 24
    info.column_dimensions["B"].width = 76
    guide = [
        ("How to Use", "Enter your real student assessment rows on the 'Assessments' sheet (starting at row 2), save, and upload via EDULERT → Dataset Management."),
        ("Required Column", "marks_obtained (numeric score). If max_marks is omitted, EDULERT assumes 100 with a warning."),
        ("Recommended Columns", "student_id, grade (e.g., Class 10), section (10-A..10-D), subject, topic, assessment_name, assessment_date (YYYY-MM-DD)."),
        ("Optional Columns", "student_name, school_id, region, gender. Leave blank if unavailable — EDULERT never invents missing values."),
        ("Weekly Reports", "Provide assessment_date in YYYY-MM-DD format across multiple weeks to unlock Student-Wise Weekly Reports automatically."),
        ("Data Privacy", "Keep this workbook confidential. Uploaded files are stored privately outside public web paths."),
    ]
    info["A1"] = "Field / Topic"
    info["B1"] = "Guidance"
    info["A1"].font = Font(bold=True)
    info["B1"].font = Font(bold=True)
    for r_idx, (k, v) in enumerate(guide, start=2):
        info.cell(row=r_idx, column=1, value=k).font = Font(bold=True)
        c = info.cell(row=r_idx, column=2, value=v)
        c.alignment = Alignment(wrap_text=True)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
