"""Live monitoring of one room through all of today's classes.

One camera frame is shared by every class whose watch window is open, so the
10-minute early watch of the next class can overlap the current class.
Every sample is saved, so a restart continues where it stopped."""
from datetime import datetime, timedelta

from core import database as db
from core.config import DB_PATH, REPORT_DIR
from core.pipeline import detect_teacher, keep_evidence, save_evidence
from core.punctuality import SessionMonitor
from core.reports import write_reports


class LiveClass:
    def __init__(self, cls, day, settings):
        self.cls = cls
        self.start = datetime.combine(
            day, datetime.strptime(cls["start"], "%H:%M").time())
        self.end = datetime.combine(
            day, datetime.strptime(cls["end"], "%H:%M").time())
        self.watch_from = self.start - timedelta(
            seconds=settings.watch_before_s)
        self.key = f"{day.isoformat()}_class{cls['id']}"
        self.monitor = SessionMonitor(
            (self.end - self.start).total_seconds(), settings)

    def covers(self, now):
        return self.watch_from <= now < self.end


class RoomMonitor:
    def __init__(self, room, classes, zones, detector, settings, day, now,
                 db_path=DB_PATH, report_dir=REPORT_DIR, redo=False,
                 log=print):
        self.room, self.zones, self.detector = room, zones, detector
        self.settings, self.day = settings, day.isoformat()
        self.db_path, self.report_dir, self.log = db_path, report_dir, log
        self.evidence_dir = report_dir / "evidence"
        self.pending = []
        with db.connect(db_path) as con:
            for cls in classes:
                item = LiveClass(cls, day, settings)
                if redo:
                    db.clear_samples(con, cls["id"], self.day)
                elif db.has_session(con, cls["id"], self.day):
                    log(f"{cls['subject']}: already recorded, skipping")
                    continue
                saved = db.load_samples(con, cls["id"], self.day)
                for t, detected in saved:
                    item.monitor.add_sample(t, detected)
                if saved:
                    log(f"{cls['subject']}: resuming from saved data")
                elif item.end <= now:
                    continue            # ended and never watched
                self.pending.append(item)
        self.finalize_due(now)

    def process(self, now, frame):
        """Handles one camera sample. frame is None while the camera is lost."""
        self.finalize_due(now)
        active = [c for c in self.pending if c.covers(now)]
        if frame is None or not active:
            return
        found = detect_teacher(self.detector, frame, self.zones, self.settings)
        with db.connect(self.db_path) as con:
            for item in active:
                t = (now - item.start).total_seconds()
                event = item.monitor.add_sample(t, found)
                db.add_sample(con, item.cls["id"], self.day, t, found)
                if event:
                    self.log(f"{now:%H:%M:%S}  {item.cls['subject']}: {event}")
                if event in ("arrived", "returned"):
                    save_evidence(self.evidence_dir, item.key,
                                  item.monitor.tracker.intervals[-1].start,
                                  frame)
            running = [c for c in active if c.start <= now]
            current = (running or active)[0]
            db.set_live(con, self.room, current.cls["id"], now,
                        current.monitor.tracker.present)

    def finalize_due(self, now):
        for item in [c for c in self.pending if c.end <= now]:
            self._finalize(item)
            self.pending.remove(item)

    def _finalize(self, item):
        result = item.monitor.result()
        evidence = keep_evidence(self.evidence_dir, item.key, result.arrival_s)
        with db.connect(self.db_path) as con:
            db.save_session(con, item.cls["id"], self.day, result, item.start,
                            evidence)
            db.clear_samples(con, item.cls["id"], self.day)
            rows = db.session_rows(con, self.day)
        self.log(f"{item.cls['subject']}: {result.status} "
                 f"(coverage {result.coverage_pct}%, "
                 f"watched {result.observed_pct}%)")
        try:
            write_reports(rows, f"report_{self.day}", self.report_dir)
        except OSError as e:        # e.g. the CSV is open in Excel
            self.log(f"Report not written ({e}). Download it from the dashboard.")

    def run(self, frames):
        for now, frame in frames:
            self.process(now, frame)
            if not self.pending:
                break
