"""All tunable settings. Override any of them in settings.json (project root)."""
import json
from dataclasses import dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "classpulse.db"
REPORT_DIR = ROOT / "reports"
SETTINGS_PATH = ROOT / "settings.json"


@dataclass
class Settings:
    model_path: str = "yolo26n.pt"
    confidence: float = 0.4
    anchor: str = "foot"            # "foot", or "center" if desks hide the feet
    sample_fps: float = 1.0         # frames analysed per second

    window: int = 10                # recent samples used to confirm presence
    min_hits: int = 7               # detections needed inside that window
    away_after_s: float = 60        # unseen this long means Away
    max_gap_s: float = 10           # no frames this long means camera lost

    watch_before_s: float = 600     # start watching 10 minutes early
    grace_min: float = 5            # up to here: ON_TIME
    absent_after_min: float = 15    # up to here: LATE, afterwards: ABSENT
    max_blind_s: float = 30         # more lost time than this can give NO_DATA

    def validate(self):
        for f in fields(self):
            value = getattr(self, f.name)
            if f.type is str:
                ok = isinstance(value, str)
            elif f.type is int:
                ok = type(value) is int
            else:
                ok = type(value) in (int, float)
            if not ok:
                raise ValueError(f"Setting {f.name} has the wrong type")
        rules = [
            (0 < self.confidence < 1, "confidence must be between 0 and 1"),
            (self.anchor in ("foot", "center"), "anchor must be foot or center"),
            (self.sample_fps > 0, "sample_fps must be above 0"),
            (1 <= self.min_hits <= self.window,
             "min_hits must be between 1 and window"),
            (self.max_gap_s * self.sample_fps >= 2,
             "max_gap_s must cover at least two samples"),
            (self.away_after_s > 0, "away_after_s must be above 0"),
            (self.watch_before_s >= 0, "watch_before_s cannot be negative"),
            (0 <= self.grace_min <= self.absent_after_min,
             "grace_min must be between 0 and absent_after_min"),
            (self.max_blind_s >= 0, "max_blind_s cannot be negative"),
        ]
        for ok, message in rules:
            if not ok:
                raise ValueError(message)
        return self


def load_settings(path=SETTINGS_PATH, **overrides):
    """Defaults, then settings.json, then command line overrides."""
    data = {}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("settings.json must contain one JSON object")
    data.update({k: v for k, v in overrides.items() if v is not None})
    unknown = set(data) - {f.name for f in fields(Settings)}
    if unknown:
        raise ValueError(f"Unknown settings: {', '.join(sorted(unknown))}")
    return Settings(**data).validate()
