"""Live monitor: back-to-back classes, restart, camera loss."""
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from core import database as db
from core.config import Settings
from core.monitor import RoomMonitor
from core.video import live_frames
from tests.helpers import WHOLE_FRAME, FakeDetector, make_video, picture

DAY = date(2026, 11, 30)        # a Monday


def at(hour, minute=0, second=0):
    return datetime(2026, 11, 30, hour, minute, second)


def feed(monitor, start, end, teacher=lambda now: True, lost=False):
    now = start
    while now < end:
        monitor.process(now, None if lost else picture(teacher(now)))
        now += timedelta(seconds=1)


class LiveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.db = self.tmp / "test.db"
        with db.connect(self.db) as con:
            db.import_timetable(con, [
                "room,teacher,subject,weekday,start,end",
                "R1,A,Maths,Monday,10:00,10:20",
                "R1,B,Art,Monday,10:20,10:40"])

    def monitor(self, now, **kwargs):
        with db.connect(self.db) as con:
            classes = db.list_classes(con, "R1", "Monday")
        return RoomMonitor("R1", classes, WHOLE_FRAME, FakeDetector(),
                           Settings(), DAY, now, db_path=self.db,
                           report_dir=self.tmp, log=lambda m: None, **kwargs)

    def results(self):
        with db.connect(self.db) as con:
            return [(r["subject"], r["status"], r["arrived"])
                    for r in db.session_rows(con, DAY.isoformat())]

    def test_back_to_back(self):
        m = self.monitor(at(9, 50))
        # Teacher A leaves at 10:18; teacher B arrives at 10:28.
        feed(m, at(9, 50), at(10, 40, 2),
             lambda n: at(9, 58) <= n < at(10, 18) or n >= at(10, 28))
        self.assertEqual(self.results(), [
            ("Maths", "ON_TIME", "09:58:00"), ("Art", "LATE", "10:28:00")])
        self.assertEqual(m.pending, [])
        self.assertEqual(len(list((self.tmp / "evidence").glob("*.jpg"))), 2)
        self.assertTrue((self.tmp / "report_2026-11-30.pdf").exists())

    def test_restart_keeps_arrival_and_evidence(self):
        feed(self.monitor(at(9, 59)), at(9, 59), at(10, 5))     # then crashes
        m = self.monitor(at(10, 6))
        feed(m, at(10, 6), at(10, 20, 2))
        self.assertEqual(self.results()[0], ("Maths", "ON_TIME", "09:59:00"))
        with db.connect(self.db) as con:
            row = db.session_rows(con, DAY.isoformat())[0]
            self.assertEqual(db.load_samples(con, 1, DAY.isoformat()), [])
        self.assertTrue(Path(row["evidence_image"]).exists())
        self.assertLess(row["observed_pct"], 100)

    def test_crash_recovered_after_class_ended(self):
        feed(self.monitor(at(9, 59)), at(9, 59), at(10, 5))
        self.monitor(at(11, 0))
        self.assertEqual(self.results(), [("Maths", "ON_TIME", "09:59:00")])

    def test_started_after_all_classes_records_nothing(self):
        self.assertEqual(self.monitor(at(12)).pending, [])
        self.assertEqual(self.results(), [])

    def test_dead_camera_gives_no_data(self):
        m = self.monitor(at(9, 50))
        feed(m, at(9, 50), at(10, 40, 2), lost=True)
        self.assertEqual([r[1] for r in self.results()], ["NO_DATA"] * 2)

    def test_recorded_class_is_skipped_unless_redo(self):
        feed(self.monitor(at(9, 59)), at(9, 59), at(10, 20, 2))
        self.assertEqual(len(self.monitor(at(10, 1)).pending), 1)
        self.assertEqual(len(self.monitor(at(10, 1), redo=True).pending), 2)

    def test_live_status(self):
        m = self.monitor(at(9, 59))
        feed(m, at(9, 59), at(10, 15))
        with db.connect(self.db) as con:
            row = db.live_rows(con)[0]
        self.assertEqual((row["subject"], row["present"]), ("Maths", 1))

    def test_live_frames_reports_lost_camera(self):
        video = self.tmp / "short.avi"
        make_video(video, 1, arrives_at=0)
        stream = live_frames(video, datetime.now() + timedelta(seconds=1),
                             Settings())
        frames = [f for _, f in stream]
        self.assertIsNotNone(frames[0])
        self.assertTrue(any(f is None for f in frames))


if __name__ == "__main__":
    unittest.main()
