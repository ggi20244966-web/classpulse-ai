"""ClassPulse AI command line.

  python main.py import-timetable data/timetable.csv
  python main.py classes
  python main.py watch --room R101              (live, all of today's classes)
  python main.py run --class-id 1 --source data/videos/demo.mp4 \
      --video-start 10:00:00 --date 2026-11-30  (recorded video)
"""
import argparse
import time
from datetime import date, datetime

from core import database as db
from core.config import REPORT_DIR, load_settings
from core.detector import PersonDetector
from core.monitor import RoomMonitor
from core.pipeline import keep_evidence, run_session, save_evidence
from core.reports import write_reports
from core.video import camera_works, file_frames, is_live, live_frames


def parse_clock(day, text):
    fmt = "%H:%M:%S" if text.count(":") == 2 else "%H:%M"
    return datetime.combine(day, datetime.strptime(text, fmt).time())


def settings_from(args):
    return load_settings(grace_min=args.grace,
                         absent_after_min=args.absent_after)


def require_room(con, name):
    room = db.get_room(con, name)
    if room is None:
        raise ValueError(f"No teacher zone for room {name}. Run: "
                         f"python setup_zone.py --room {name} --source 0")
    return room


def import_command(args):
    with open(args.csv_file, newline="", encoding="utf-8-sig") as f:
        with db.connect() as con:
            print(f"Imported {db.import_timetable(con, f)} classes")


def classes_command(args):
    with db.connect() as con:
        for c in db.list_classes(con):
            print(f"{c['id']:>3}  {c['weekday']:<9} {c['start']}-{c['end']}"
                  f"  {c['room']}  {c['subject']}  ({c['teacher']})")


def run_command(args):
    """One class from a recorded video."""
    settings = settings_from(args)
    with db.connect() as con:
        cls = db.get_class(con, args.class_id)
        if cls is None:
            raise ValueError("No such class. See: python main.py classes")
        room = require_room(con, cls["room"])

    source = args.source or room["camera_source"]
    if is_live(source):
        raise ValueError("For a live camera use: python main.py watch "
                         f"--room {cls['room']}  (or pass --source <video>)")
    day = date.fromisoformat(args.date) if args.date else date.today()
    if db.DAYS[day.weekday()] != cls["weekday"]:
        raise ValueError(f"{day} is not a {cls['weekday']}")
    start = parse_clock(day, cls["start"])
    duration = (parse_clock(day, cls["end"]) - start).total_seconds()
    offset = (parse_clock(day, args.video_start) - start).total_seconds()

    detector = PersonDetector(settings.model_path, settings.confidence)
    evidence_dir = REPORT_DIR / "evidence"
    key = f"{day.isoformat()}_class{cls['id']}"
    seen = 0

    def counted(frames):
        nonlocal seen
        for item in frames:
            seen += 1
            yield item

    print(f"Processing {cls['subject']} in {cls['room']} (Ctrl+C to stop)")
    result = run_session(
        counted(file_frames(source, offset, duration, settings)), detector,
        room["zones"], duration, settings,
        on_arrival=lambda s, frame: save_evidence(evidence_dir, key, s, frame))
    if not seen:
        raise ValueError("The video does not overlap the class time. "
                         "Check --video-start. Nothing was saved.")

    evidence = keep_evidence(evidence_dir, key, result.arrival_s)
    with db.connect() as con:
        db.save_session(con, cls["id"], day.isoformat(), result, start,
                        evidence)
        rows = db.session_rows(con, day.isoformat())
    print(f"\nStatus: {result.status}   minutes late: {result.minutes_late}"
          f"   present: {result.coverage_pct}%"
          f"   watched: {result.observed_pct}%")
    csv_path, pdf_path = write_reports(rows, f"report_{day}")
    print(f"Reports: {csv_path}\n         {pdf_path}")


def watch_command(args):
    """All of today's classes in one room from a live camera."""
    settings = settings_from(args)
    day = date.today()
    weekday = db.DAYS[day.weekday()]
    with db.connect() as con:
        room = require_room(con, args.room)
        classes = db.list_classes(con, args.room, weekday)
    if not classes:
        raise ValueError(f"No classes for {args.room} on {weekday}")
    source = args.source or room["camera_source"]
    if not is_live(source):
        raise ValueError("watch needs a camera: add --source 0 or an RTSP URL")

    detector = PersonDetector(settings.model_path, settings.confidence)
    monitor = RoomMonitor(args.room, classes, room["zones"], detector,
                          settings, day, datetime.now(), redo=args.redo)
    if not monitor.pending:
        print("No classes left to watch today.")
        return
    if not camera_works(source):
        print("Warning: the camera gives no picture right now.")

    first = min(c.watch_from for c in monitor.pending)
    until = max(c.end for c in monitor.pending)
    wait = (first - datetime.now()).total_seconds()
    if wait > 0:
        print(f"Waiting until {first:%H:%M} (Ctrl+C to stop)")
        time.sleep(wait)
    print(f"Watching {args.room} until {until:%H:%M} (Ctrl+C to stop)")
    try:
        monitor.run(live_frames(source, until, settings))
    except KeyboardInterrupt:
        print("\nStopped. Run the same command again to continue.")
        return
    monitor.finalize_due(datetime.now())


def build_parser():
    parser = argparse.ArgumentParser(description="ClassPulse AI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("import-timetable", help="load a timetable CSV")
    p.add_argument("csv_file")
    p.set_defaults(func=import_command)

    p = sub.add_parser("classes", help="list classes and their IDs")
    p.set_defaults(func=classes_command)

    run = sub.add_parser("run", help="process a recorded video")
    run.add_argument("--class-id", type=int, required=True)
    run.add_argument("--video-start", required=True,
                     help="clock time of the first video frame, HH:MM[:SS]")
    run.add_argument("--date", help="YYYY-MM-DD (default: today)")
    run.set_defaults(func=run_command)

    watch = sub.add_parser("watch", help="monitor a room live")
    watch.add_argument("--room", required=True)
    watch.add_argument("--redo", action="store_true",
                       help="record today's classes again")
    watch.set_defaults(func=watch_command)

    for p in (run, watch):
        p.add_argument("--source", help="video file, webcam number or URL")
        p.add_argument("--grace", type=float, help="minutes")
        p.add_argument("--absent-after", type=float, help="minutes")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except KeyboardInterrupt:
        raise SystemExit("\nStopped.")
    except (ValueError, RuntimeError, OSError) as e:
        raise SystemExit(f"Error: {e}")


if __name__ == "__main__":
    main()
