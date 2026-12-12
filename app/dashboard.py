"""Dashboard.  Set a password, then:  streamlit run app/dashboard.py"""
import hmac
import io
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from core import database as db
from core.config import load_settings
from core.punctuality import STATUSES
from core.reports import write_reports

st.set_page_config(page_title="ClassPulse AI", layout="wide")
st.title("ClassPulse AI")


def require_password():
    password = os.environ.get("CLASSPULSE_PASSWORD")
    if not password:
        st.error("Set the CLASSPULSE_PASSWORD environment variable and restart.")
        st.stop()
    entered = st.text_input("Password", type="password")
    if not hmac.compare_digest(entered.encode(), password.encode()):
        st.stop()


@st.fragment(run_every=3)
def live_view():
    with db.connect() as con:
        rows = db.live_rows(con)
    if not rows:
        st.info("Nothing yet. Start: python main.py watch --room <room>")
        return
    max_age = load_settings().max_gap_s
    table = []
    for r in rows:
        age = (datetime.now() - datetime.fromisoformat(r["updated"]))
        if age.total_seconds() > max_age:
            state = "NO SIGNAL / NOT WATCHING"
        else:
            state = "PRESENT" if r["present"] else "AWAY"
        table.append({"Room": r["room"], "Status": state,
                      "Subject": r["subject"], "Teacher": r["teacher"],
                      "Class": f"{r['start']}-{r['end']}",
                      "Last update": r["updated"]})
    st.dataframe(table, hide_index=True)


def reports_view():
    day = st.date_input("Date").isoformat()
    with db.connect() as con:
        rows = db.session_rows(con, day)
    if not rows:
        st.info("No sessions recorded for this date.")
        return
    for column, status in zip(st.columns(len(STATUSES)), STATUSES):
        column.metric(status, sum(r["status"] == status for r in rows))
    st.dataframe([{k: v for k, v in r.items() if k != "evidence_image"}
                  for r in rows], hide_index=True)

    with tempfile.TemporaryDirectory() as tmp:
        csv_path, pdf_path = write_reports(rows, f"report_{day}", tmp)
        csv_data, pdf_data = csv_path.read_bytes(), pdf_path.read_bytes()
    st.download_button("Download CSV", csv_data, f"report_{day}.csv",
                       "text/csv")
    st.download_button("Download PDF", pdf_data, f"report_{day}.pdf",
                       "application/pdf")

    with st.expander("Arrival evidence (blurred)"):
        for r in rows:
            path = r["evidence_image"]
            if path and Path(path).exists():
                st.image(path, width=480, caption=(
                    f"{r['room']} {r['start']} {r['subject']}: {r['status']}"))


def setup_view():
    upload = st.file_uploader("Timetable CSV (replaces the current one)",
                              type="csv")
    if upload and st.button("Import timetable"):
        try:
            text = io.StringIO(upload.getvalue().decode("utf-8-sig"))
            with db.connect() as con:
                st.success(f"Imported {db.import_timetable(con, text)} classes")
        except ValueError as e:
            st.error(str(e))
    with db.connect() as con:
        classes = db.list_classes(con)
        ready = set(db.room_names(con))
    if classes:
        st.dataframe([{**{k: c[k] for k in ("id", *db.FIELDS)},
                       "zone drawn": "yes" if c["room"] in ready else "no"}
                      for c in classes], hide_index=True)
    st.caption("Draw a zone: python setup_zone.py --room <room> --source 0")


require_password()
live_tab, reports_tab, setup_tab = st.tabs(["Live", "Reports", "Setup"])
with live_tab:
    live_view()
with reports_tab:
    reports_view()
with setup_tab:
    setup_view()
