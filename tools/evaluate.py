"""Measures accuracy on hand-labelled recordings.

  python -m tools.evaluate data/evaluation.csv

CSV columns: video, room, video_start, class_start, class_minutes,
true_status, true_arrival (HH:MM:SS, empty if the teacher never came).
Nothing is written to the database."""
import argparse
import csv
from datetime import datetime

from core import database as db
from core.config import load_settings
from core.detector import PersonDetector
from core.pipeline import run_session
from core.punctuality import STATUSES
from core.video import file_frames


def seconds_after(start_text, text):
    def parse(value):
        fmt = "%H:%M:%S" if value.count(":") == 2 else "%H:%M"
        return datetime.strptime(value, fmt)
    return (parse(text) - parse(start_text)).total_seconds()


def read_labels(lines):
    labels = []
    for n, row in enumerate(csv.DictReader(lines), start=2):
        try:
            start = row["class_start"].strip()
            arrival = (row["true_arrival"] or "").strip()
            status = row["true_status"].strip().upper()
            if status not in STATUSES:
                raise ValueError(f"unknown status {status!r}")
            labels.append({
                "video": row["video"].strip(),
                "room": row["room"].strip(),
                "offset": seconds_after(start, row["video_start"].strip()),
                "duration": float(row["class_minutes"]) * 60,
                "status": status,
                "arrival": seconds_after(start, arrival) if arrival else None,
            })
            if labels[-1]["duration"] <= 0:
                raise ValueError("class_minutes must be above 0")
        except (KeyError, AttributeError, TypeError, ValueError) as e:
            raise ValueError(f"Labels line {n}: {e}") from e
    if not labels:
        raise ValueError("The labels file is empty")
    return labels


def score(labels, zones_by_room, detector, settings, log=print):
    correct = within_30 = timed = 0
    errors = []
    for item in labels:
        result = run_session(
            file_frames(item["video"], item["offset"], item["duration"],
                        settings),
            detector, zones_by_room[item["room"]], item["duration"], settings,
            on_event=lambda message: None)
        ok = result.status == item["status"]
        correct += ok
        note = ""
        if item["arrival"] is not None:
            timed += 1                  # a missed arrival counts as a failure
            if result.arrival_s is None:
                note = "arrival missed"
            else:
                error = abs(result.arrival_s - item["arrival"])
                errors.append(error)
                within_30 += error <= 30
                note = f"arrival error {error:.0f} s"
        log(f"{'OK  ' if ok else 'FAIL'} {item['video']}: expected "
            f"{item['status']}, got {result.status}  {note}")
    return {"sessions": len(labels), "status_correct": correct,
            "arrivals": timed, "within_30s": within_30,
            "mean_error_s": sum(errors) / len(errors) if errors else None}


def main():
    parser = argparse.ArgumentParser(description="Measure accuracy")
    parser.add_argument("labels_csv")
    parser.add_argument("--grace", type=float, help="minutes")
    parser.add_argument("--absent-after", type=float, help="minutes")
    args = parser.parse_args()
    try:
        settings = load_settings(grace_min=args.grace,
                                 absent_after_min=args.absent_after)
        with open(args.labels_csv, newline="", encoding="utf-8-sig") as f:
            labels = read_labels(f)
        with db.connect() as con:
            rooms = {name: db.get_room(con, name)
                     for name in {item["room"] for item in labels}}
        missing = sorted(n for n, r in rooms.items() if r is None)
        if missing:
            raise ValueError(f"Draw a zone first for: {', '.join(missing)}")
        detector = PersonDetector(settings.model_path, settings.confidence)
        s = score(labels, {n: r["zones"] for n, r in rooms.items()},
                  detector, settings)
    except (ValueError, RuntimeError, OSError) as e:
        raise SystemExit(f"Error: {e}")

    print(f"\nStatus correct: {s['status_correct']} of {s['sessions']}")
    if s["arrivals"]:
        print(f"Arrival within 30 s: {s['within_30s']} of {s['arrivals']}")
    if s["mean_error_s"] is not None:
        print(f"Mean arrival error: {s['mean_error_s']:.1f} s")


if __name__ == "__main__":
    main()
