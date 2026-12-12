"""Draw the teacher zone on a camera frame.

  python setup_zone.py --room R101 --source 0
  python setup_zone.py --room R101 --source data/videos/demo.mp4

Left click: add point   N: finish polygon and start another
U: undo point           S: save           Q: quit without saving

Include the floor where the teacher's feet will be.
"""
import argparse

import cv2
import numpy as np

from core import database as db
from core.video import is_live, open_capture


def grab_frame(source):
    cap = open_capture(source)
    try:
        ok, frame = cap.read()
        if is_live(source):
            for _ in range(15):         # let the camera adjust its exposure
                ok, frame = cap.read()
    finally:
        cap.release()
    return frame if ok else None


def main():
    parser = argparse.ArgumentParser(description="Draw the teacher zone")
    parser.add_argument("--room", required=True,
                        help="must match the room name in the timetable")
    parser.add_argument("--source", required=True,
                        help="video file, webcam number or RTSP URL")
    args = parser.parse_args()

    frame = grab_frame(args.source)
    if frame is None:
        raise SystemExit("Could not read a frame from that source.")
    h, w = frame.shape[:2]
    scale = min(1.0, 1280 / w, 720 / h)         # fit large frames on screen
    view = cv2.resize(frame, None, fx=scale, fy=scale)
    vh, vw = view.shape[:2]

    zones, points = [], []

    def click(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            points.append([x / vw, y / vh])

    title = "Teacher zone: click points, N new, U undo, S save, Q quit"
    cv2.namedWindow(title)
    cv2.setMouseCallback(title, click)
    while True:
        canvas = view.copy()
        for shape in zones + [points]:
            if shape:
                px = np.array([[x * vw, y * vh] for x, y in shape], np.int32)
                cv2.polylines(canvas, [px], shape is not points, (0, 255, 0), 2)
                for p in px:
                    cv2.circle(canvas, (int(p[0]), int(p[1])), 4,
                               (0, 0, 255), -1)
        cv2.imshow(title, canvas)
        key = cv2.waitKey(30) & 0xFF
        if key == ord("u") and points:
            points.pop()
        elif key == ord("n") and len(points) >= 3:
            zones.append(points.copy())
            points.clear()
        elif key == ord("s"):
            final = zones + ([points] if len(points) >= 3 else [])
            if final:
                with db.connect() as con:
                    db.save_room(con, args.room, args.source, final)
                print(f"Saved {len(final)} zone(s) for {args.room}")
                break
            print("Add at least 3 points first.")
        elif key == ord("q"):
            break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
