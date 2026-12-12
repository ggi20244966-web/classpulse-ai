"""Turns noisy per-frame detections into stable Present / Away intervals.
All times are seconds relative to the scheduled class start."""
from collections import deque
from dataclasses import dataclass


@dataclass
class Interval:
    start: float            # first sighting of this visit
    end: float              # last sighting of this visit
    open: bool = True


class PresenceTracker:
    def __init__(self, window=10, min_hits=7, away_after_s=60):
        self.min_hits = min_hits
        self.away_after_s = away_after_s
        self.recent = deque(maxlen=window)      # (time, detected)
        self.intervals = []

    @property
    def present(self):
        return bool(self.intervals) and self.intervals[-1].open

    def update(self, t, detected):
        """Feed one sample. Returns "arrived", "returned", "left" or None."""
        self.recent.append((t, detected))

        if self.present:
            current = self.intervals[-1]
            if detected:
                current.end = t
            elif t - current.end >= self.away_after_s:
                self.close()
                return "left"
            return None

        hits = [when for when, seen in self.recent if seen]
        if detected and len(hits) >= self.min_hits:
            event = "returned" if self.intervals else "arrived"
            # Date the visit from the first sighting, so the time needed for
            # confirmation is not counted against the teacher.
            self.intervals.append(Interval(hits[0], t))
            return event
        return None

    def close(self):
        """End the current interval (teacher left, or camera lost)."""
        if self.present:
            self.intervals[-1].open = False
        self.recent.clear()
