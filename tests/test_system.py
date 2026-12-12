"""Recorded video -> database -> reports, plus the evaluation tool."""
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from core import database as db
from core.config import Settings
from core.pipeline import keep_evidence, run_session, save_evidence
from core.reports import write_reports
from core.video import file_frames
from tests.helpers import WHOLE_FRAME, FakeDetector, make_video
from tools.evaluate import read_labels, score

HEADER = "room,teacher,subject,weekday,start,end"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.db = self.tmp / "test.db"
        self.cfg = Settings(grace_min=0.5, absent_after_min=1.5)


class VideoTest(Base):
    def test_video_to_report(self):
        video = self.tmp / "demo.avi"
        make_video(video, 120, arrives_at=40)
        folder = self.tmp / "evidence"
        result = run_session(
            file_frames(video, 0, 120, self.cfg), FakeDetector(), WHOLE_FRAME,
            120, self.cfg, on_event=lambda m: None,
            on_arrival=lambda s, f: save_evidence(folder, "k", s, f))
        self.assertEqual((result.status, result.arrival_s), ("LATE", 40))
        evidence = keep_evidence(folder, "k", result.arrival_s)
        self.assertTrue(Path(evidence).exists())

        with db.connect(self.db) as con:
            db.import_timetable(con, [HEADER, "R1,=T,Maths,monday,9:00,10:00"])
            start = datetime(2026, 11, 30, 9, 0)
            for _ in range(2):          # re-running must not duplicate
                db.save_session(con, 1, "2026-11-30", result, start, evidence)
            rows = db.session_rows(con, "2026-11-30")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["arrived"], "09:00:40")
            n = con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            self.assertEqual(n, len(result.events))
            db.save_room(con, "R1", 0, WHOLE_FRAME)
            self.assertEqual(db.get_room(con, "R1")["zones"], WHOLE_FRAME)

        csv_path, pdf_path = write_reports(rows, "r", self.tmp)
        self.assertIn("'=T", csv_path.read_text(encoding="utf-8-sig"))
        self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF"))

    def test_evaluation(self):
        video = self.tmp / "s1.avi"
        make_video(video, 130, arrives_at=70)      # clip starts 30 s early
        labels = read_labels([
            "video,room,video_start,class_start,class_minutes,"
            "true_status,true_arrival",
            f"{video},R1,09:59:30,10:00:00,3,late,10:00:40",
            f"{video},R1,09:59:30,10:00:00,3,ABSENT,"])
        s = score(labels, {"R1": WHOLE_FRAME}, FakeDetector(), self.cfg,
                  log=lambda m: None)
        self.assertEqual((s["sessions"], s["status_correct"],
                          s["arrivals"], s["within_30s"]), (2, 1, 1, 1))
        self.assertEqual(s["mean_error_s"], 0)

    def test_missing_video(self):
        with self.assertRaises(RuntimeError):
            list(file_frames(self.tmp / "none.mp4", 0, 60, self.cfg))


class DatabaseTest(Base):
    def rows(self):
        with db.connect(self.db) as con:
            return db.list_classes(con)

    def test_bad_timetable_saves_nothing(self):
        good = "R1,T,Maths,Monday,09:00,10:00"
        for bad in ("R1,T,Maths,Funday,11:00,12:00",
                    "R1,T,Maths,Monday,12:00,11:00",
                    "R1,T,Art,Monday,09:30,10:30",      # overlap
                    good):                              # duplicate
            with self.assertRaises(ValueError, msg=bad):
                with db.connect(self.db) as con:
                    db.import_timetable(con, [HEADER, good, bad])
            self.assertEqual(self.rows(), [])

    def test_new_timetable_keeps_history(self):
        from core.punctuality import SessionMonitor
        with db.connect(self.db) as con:
            db.import_timetable(con, [HEADER, "R1,Old,Maths,Monday,09:00,10:00"])
            db.save_session(con, 1, "2026-11-30",
                            SessionMonitor(3600).result(),
                            datetime(2026, 11, 30, 9))
            db.import_timetable(con, [HEADER, "R1,New,Maths,Monday,09:00,10:00"])
            db.import_timetable(con, [HEADER, "R1,New,Maths,Monday,09:30,10:30"])
            self.assertEqual(db.session_rows(con, "2026-11-30")[0]["teacher"],
                             "Old")
        self.assertEqual([c["start"] for c in self.rows()], ["09:30"])

    def test_first_version_database_is_upgraded(self):
        old = sqlite3.connect(self.db)
        old.executescript("""
            CREATE TABLE timetable (id INTEGER PRIMARY KEY, room TEXT, teacher TEXT,
              subject TEXT, weekday TEXT, start TEXT, end TEXT,
              UNIQUE (room, weekday, start));
            CREATE TABLE sessions (id INTEGER PRIMARY KEY, timetable_id INTEGER,
              date TEXT, status TEXT, minutes_late REAL, coverage_pct REAL,
              evidence_image TEXT, UNIQUE (timetable_id, date));
            INSERT INTO timetable VALUES (1,'R1','T','Maths','Monday','09:00','10:00');
            INSERT INTO sessions VALUES (1,1,'2026-11-30','LATE',7,80,NULL);""")
        old.commit()
        old.close()
        with db.connect(self.db) as con:
            row = db.session_rows(con, "2026-11-30")[0]
        self.assertEqual((row["teacher"], row["start"], row["status"]),
                         ("T", "09:00", "LATE"))
        self.assertEqual(len(self.rows()), 1)


if __name__ == "__main__":
    unittest.main()
