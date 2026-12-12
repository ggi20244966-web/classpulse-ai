"""See what the system sees.   python preview.py --room R101   (Q closes)"""
import argparse

import cv2
import numpy as np

from core import database as db
from core.config import load_settings
from core.detector import PersonDetector
from core.video import open_capture
from core.zone import anchor_point, teacher_in_zone

GREEN, RED, YELLOW = (0, 255, 0), (0, 0, 255), (0, 255, 255)


def draw(frame, boxes, zones, anchor):
    """Draws the zone and people. True if someone counts as the teacher."""
    h, w = frame.shape[:2]
    for zone in zones:
        points = np.array([[x * w, y * h] for x, y in zone], np.int32)
        cv2.polylines(frame, [points], True, YELLOW, 2)
    found = False
    for box in boxes:
        inside = teacher_in_zone([box], zones, w, h, anchor)
        found = found or inside
        color = GREEN if inside else RED
        x1, y1, x2, y2 = map(int, box)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        px, py = anchor_point(box, anchor)
        cv2.circle(frame, (int(px), min(int(py), h - 6)), 6, color, -1)
    if found:
        text, color = "TEACHER DETECTED", GREEN
    elif boxes:
        text, color = "PERSON OUTSIDE ZONE", RED
    else:
        text, color = "NO PERSON FOUND", RED
    for shade, width in (((0, 0, 0), 5), (color, 2)):
        cv2.putText(frame, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    shade, width)
    return found


def main():
    parser = argparse.ArgumentParser(description="Live detection preview")
    parser.add_argument("--room", default="R101")
    parser.add_argument("--source", help="video file, webcam number or URL")
    args = parser.parse_args()

    settings = load_settings()
    with db.connect() as con:
        room = db.get_room(con, args.room)
    if room is None:
        raise SystemExit(f"No teacher zone for {args.room}. "
                         "Run setup_zone.py first.")
    detector = PersonDetector(settings.model_path, settings.confidence)
    cap = open_capture(args.source or room["camera_source"])
    title = "ClassPulse preview - press Q to close"
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("No picture from the camera.")
                break
            draw(frame, detector.detect(frame), room["zones"], settings.anchor)
            cv2.imshow(title, frame)
            if cv2.waitKey(1) & 0xFF in (ord("q"), ord("Q")):
                break
            if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
