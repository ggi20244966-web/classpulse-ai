"""CSV and PDF reports."""
import csv
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

from core.config import REPORT_DIR
from core.punctuality import STATUSES

COLUMNS = [  # key, title, PDF width in points
    ("date", "Date", 56), ("room", "Room", 48), ("teacher", "Teacher", 100),
    ("subject", "Subject", 128), ("start", "Start", 36), ("end", "End", 36),
    ("status", "Status", 58), ("arrived", "Arrived", 48),
    ("minutes_late", "Minutes late", 48),
    ("coverage_pct", "Present %", 50), ("observed_pct", "Watched %", 52),
]
COLOURS = {"ON_TIME": "#e5f4e4", "LATE": "#f9eeda", "ABSENT": "#fbebeb",
           "NO_DATA": "#f0efec"}


def _safe(value):
    """Stops spreadsheet programs running text as a formula."""
    if value is None:
        return ""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@",
                                                    "\t", "\r")):
        return "'" + value
    return value


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow([title for _, title, _ in COLUMNS])
        writer.writerows([[_safe(r[key]) for key, _, _ in COLUMNS]
                          for r in rows])


def write_pdf(rows, path):
    styles = getSampleStyleSheet()
    body = styles["BodyText"].clone("cell", fontSize=8, leading=10)
    head = body.clone("head", fontName="Helvetica-Bold")

    def cell(value, style=body):
        return Paragraph("" if value is None else escape(str(value)), style)

    data = [[cell(title, head) for _, title, _ in COLUMNS]]
    data += [[cell(r[key]) for key, _, _ in COLUMNS] for r in rows]
    grid = Table(data, colWidths=[w for _, _, w in COLUMNS], repeatRows=1)
    style = [("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
             ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]
    status_col = [key for key, _, _ in COLUMNS].index("status")
    for i, row in enumerate(rows, start=1):
        style.append(("BACKGROUND", (status_col, i), (status_col, i),
                      colors.HexColor(COLOURS[row["status"]])))
    grid.setStyle(TableStyle(style))

    summary = ", ".join(
        f"{s}: {sum(r['status'] == s for r in rows)}" for s in STATUSES)
    SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=36,
                      rightMargin=36).build([
        Paragraph("ClassPulse AI: Classroom Monitoring Report",
                  styles["Title"]),
        Paragraph(summary, styles["Normal"]),
        Spacer(1, 12),
        grid,
        Spacer(1, 12),
        Paragraph("Teacher names come from the timetable. The system detects "
                  "presence in the teaching zone, not identity. Present % is "
                  "measured over the time that had video (Watched %).",
                  styles["Italic"]),
    ])


def write_reports(rows, name, folder=REPORT_DIR):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    csv_path, pdf_path = folder / f"{name}.csv", folder / f"{name}.pdf"
    write_csv(rows, csv_path)
    write_pdf(rows, pdf_path)
    return csv_path, pdf_path
