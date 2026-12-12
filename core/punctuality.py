"""Session rules: arrival, status, coverage and camera outages."""
from dataclasses import dataclass, field

from core.config import Settings
from core.presence import PresenceTracker

ON_TIME, LATE, ABSENT, NO_DATA = "ON_TIME", "LATE", "ABSENT", "NO_DATA"
STATUSES = (ON_TIME, LATE, ABSENT, NO_DATA)


def classify(arrival_min, grace=5, absent_after=15):
    """arrival_min = minutes after scheduled start; None = never seen."""
    if arrival_min is None or arrival_min > absent_after:
        return ABSENT
    return ON_TIME if arrival_min <= grace else LATE


def overlap(a_start, a_end, b_start, b_end):
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


@dataclass
class Result:
    status: str
    arrival_s: float | None
    minutes_late: float | None
    coverage_pct: float | None      # teacher present, as % of watched time
    observed_pct: float             # class time that had video
    events: list = field(default_factory=list)   # (seconds, type)


class SessionMonitor:
    """Feed it (time, detected) samples for one class, then call result().
    Do not feed failed frames: a gap in time is treated as camera lost."""

    def __init__(self, duration_s, settings=None):
        self.duration = duration_s
        self.cfg = settings or Settings()
        self.tracker = PresenceTracker(
            self.cfg.window, self.cfg.min_hits, self.cfg.away_after_s)
        self.events = []
        self.blind = []                      # (from, to) with no video
        self.first_t = self.last_t = None

    def add_sample(self, t, detected):
        if self.last_t is not None:
            if t <= self.last_t:             # clock moved back: ignore
                return None
            if t - self.last_t > self.cfg.max_gap_s:
                self.blind.append((self.last_t, t))
                self.events.append((self.last_t, "camera_lost"))
                self.tracker.close()
        if self.first_t is None:
            self.first_t = t
        self.last_t = t
        event = self.tracker.update(t, detected)
        if event:
            visit = self.tracker.intervals[-1]
            # "left" is dated to the last sighting, others to the first.
            when = visit.end if event == "left" else visit.start
            self.events.append((when, event))
        return event

    def _blind_seconds(self, start, end):
        """Time between start and end for which there is no video."""
        if end <= start:
            return 0.0
        if self.first_t is None:
            return end - start
        gaps = self.blind + [(float("-inf"), self.first_t),
                             (self.last_t, float("inf"))]
        return sum(overlap(a, b, start, end) for a, b in gaps)

    def arrival(self):
        """Start of the first visit that lasts into the class. A visit that
        ended before the class began does not count."""
        for visit in self.tracker.intervals:
            if visit.end >= 0 and visit.start < self.duration:
                return visit.start
        return None

    def result(self):
        cfg = self.cfg
        arrived = self.arrival()
        arrival_min = None if arrived is None else arrived / 60
        status = classify(arrival_min, cfg.grace_min, cfg.absent_after_min)

        # Lost video can only hurt the teacher, so check it for LATE/ABSENT.
        if status != ON_TIME:
            deadline = min(cfg.absent_after_min * 60, self.duration)
            check_until = deadline if arrived is None else arrived
            if self._blind_seconds(0, check_until) > cfg.max_blind_s:
                status = NO_DATA

        observed = max(0.0, self.duration
                       - self._blind_seconds(0, self.duration))
        coverage = None
        if observed > 0:
            present = sum(overlap(v.start, v.end, 0, self.duration)
                          for v in self.tracker.intervals)
            coverage = round(min(100.0, 100 * present / observed), 1)

        late = None
        if status != NO_DATA and arrival_min is not None:
            late = round(max(0.0, arrival_min), 1)
        return Result(status, arrived, late, coverage,
                      round(100 * observed / self.duration, 1),
                      list(self.events))
