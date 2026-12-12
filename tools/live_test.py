"""Creates a short test class in a room, starting in a few minutes.

  python -m tools.live_test --room R101

It REPLACES the current timetable. Load your real one afterwards with:
  python main.py import-timetable data/timetable.csv
"""
import argparse
import io
from datetime import datetime, timedelta

from core import database as db


def build_csv(room, now, delay_min=3, length_min=5):
    """Returns (csv_text, start, end) for one class on today's date."""
    start = (now + timedelta(minutes=delay_min)).replace(second=0,
                                                         microsecond=0)
    end = start + timedelta(minutes=length_min)
    if end.date() != now.date():
        raise ValueError("Too close to midnight. Try again after midnight.")
    text = ("room,teacher,subject,weekday,start,end\n"
            f"{room},Me,Live Test,{db.DAYS[start.weekday()]},"
            f"{start:%H:%M},{end:%H:%M}\n")
    return text, start, end


def main():
    parser = argparse.ArgumentParser(description="Create a short test class")
    parser.add_argument("--room", default="R101")
    parser.add_argument("--delay", type=float, default=3,
                        help="minutes until the class starts")
    parser.add_argument("--length", type=float, default=5,
                        help="class length in minutes")
    args = parser.parse_args()
    try:
        text, start, end = build_csv(args.room, datetime.now(), args.delay,
                                     args.length)
        with db.connect() as con:
            db.import_timetable(con, io.StringIO(text))
    except ValueError as e:
        raise SystemExit(f"Error: {e}")
    print(f"Test class in {args.room}: {start:%H:%M} to {end:%H:%M}")
    print("Now start watching:  run watch")


if __name__ == "__main__":
    main()
