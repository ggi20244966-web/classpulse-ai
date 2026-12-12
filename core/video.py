"""Frame sources: recorded files and live cameras."""
import time
from datetime import datetime

import cv2

RETRY_S = 2


def is_live(source):
    s = str(source)
    return s.isdigit() or s.lower().startswith(("rtsp://", "http://", "https://"))


def open_capture(source):
    s = str(source)
    return cv2.VideoCapture(int(s) if s.isdigit() else s)


def file_frames(path, offset_s, duration_s, settings):
    """Yields (seconds_from_class_start, frame).
    offset_s = video start time minus class start time, in seconds."""
    cap = open_capture(path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not fps or fps <= 0:
        cap.release()
        raise RuntimeError(f"Video has no frame rate information: {path}")
    step = max(1, round(fps / settings.sample_fps))
    index = 0
    try:
        while cap.grab():
            t = offset_s + index / fps
            if t >= duration_s:
                break
            if index % step == 0 and t >= -settings.watch_before_s:
                ok, frame = cap.retrieve()
                if ok:
                    yield t, frame
            index += 1
    finally:
        cap.release()


def live_frames(source, until: datetime, settings):
    """Yields (now, frame) until the given time, reconnecting if the camera
    drops. While there is no video it yields (now, None)."""
    cap = open_capture(source)
    interval = 1 / settings.sample_fps
    next_sample = 0.0
    lost = False
    try:
        while datetime.now() < until:
            ok, frame = cap.read()      # read every frame to avoid stream lag
            if not ok:
                if not lost:
                    print("Camera not responding, retrying...")
                    lost = True
                yield datetime.now(), None
                cap.release()
                time.sleep(RETRY_S)
                cap = open_capture(source)
                continue
            if lost:
                print("Camera is back.")
                lost = False
            if time.monotonic() >= next_sample:
                next_sample = time.monotonic() + interval
                yield datetime.now(), frame
    finally:
        cap.release()


def camera_works(source):
    cap = open_capture(source)
    try:
        return cap.read()[0]
    finally:
        cap.release()
