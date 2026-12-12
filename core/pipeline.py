"""Joins video -> detector -> zone -> session rules, and handles evidence."""
from pathlib import Path

import cv2

from core.punctuality import SessionMonitor
from core.zone import teacher_in_zone


def blur(frame):
    """Heavy pixelation so people cannot be recognised."""
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (48, max(1, round(48 * h / w))),
                       interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def detect_teacher(detector, frame, zones, settings):
    h, w = frame.shape[:2]
    return teacher_in_zone(detector.detect(frame), zones, w, h,
                           settings.anchor)


def _evidence_file(folder, key, start_s):
    return Path(folder) / f"{key}_{round(start_s * 1000)}.jpg"


def save_evidence(folder, key, start_s, frame):
    """Stores a blurred snapshot for the visit that began at start_s."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(_evidence_file(folder, key, start_s)), blur(frame))


def keep_evidence(folder, key, arrival_s):
    """Keeps only the arrival snapshot. Returns its path, or None."""
    keep = None
    if arrival_s is not None:
        keep = _evidence_file(folder, key, arrival_s)
    for path in Path(folder).glob(f"{key}_*.jpg"):
        if path != keep:
            path.unlink()
    return str(keep) if keep and keep.exists() else None


def run_session(frames, detector, zones, duration_s, settings,
                on_event=print, on_arrival=None):
    """Processes one recorded class and returns its Result.
    on_arrival(start_s, frame) is called each time a visit is confirmed."""
    monitor = SessionMonitor(duration_s, settings)
    for t, frame in frames:
        found = detect_teacher(detector, frame, zones, settings)
        event = monitor.add_sample(t, found)
        if event:
            on_event(f"{monitor.events[-1][0] / 60:+7.1f} min  {event}")
            if on_arrival and event in ("arrived", "returned"):
                on_arrival(monitor.tracker.intervals[-1].start, frame)
    return monitor.result()
