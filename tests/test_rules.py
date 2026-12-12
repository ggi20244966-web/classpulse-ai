import json
import tempfile
import unittest
from pathlib import Path

from core.config import Settings, load_settings
from core.punctuality import SessionMonitor, classify
from core.zone import teacher_in_zone

HOUR = 3600


def simulate(visible, start=-600, end=HOUR, lost=()):
    """visible = [(from, to)] when the teacher is in the zone (seconds)."""
    m = SessionMonitor(HOUR, Settings())
    for t in range(start, end):
        if any(a <= t < b for a, b in lost):
            continue
        m.add_sample(t, any(a <= t < b for a, b in visible))
    return m.result()


class ClassifyTest(unittest.TestCase):
    def test_limits(self):
        cases = {None: "ABSENT", -3: "ON_TIME", 5: "ON_TIME", 5.1: "LATE",
                 15: "LATE", 15.1: "ABSENT"}
        for minutes, expected in cases.items():
            self.assertEqual(classify(minutes), expected, minutes)


class ZoneTest(unittest.TestCase):
    zone = [[[0.0, 0.5], [0.5, 0.5], [0.5, 1.0], [0.0, 1.0]]]

    def test_inside_and_outside(self):
        self.assertTrue(teacher_in_zone([[10, 10, 30, 80]], self.zone, 100, 100))
        self.assertFalse(teacher_in_zone([[70, 10, 90, 80]], self.zone, 100, 100))

    def test_box_touching_bottom_edge(self):
        self.assertTrue(teacher_in_zone([[10, 10, 30, 100]], self.zone, 100, 100))

    def test_center_anchor(self):
        box = [[10, 40, 30, 80]]
        self.assertTrue(teacher_in_zone(box, self.zone, 100, 100, "center"))


class SessionTest(unittest.TestCase):
    def test_on_time_before_bell(self):
        r = simulate([(-120, HOUR)])
        self.assertEqual((r.status, r.minutes_late, r.coverage_pct,
                          r.observed_pct), ("ON_TIME", 0.0, 100.0, 100.0))

    def test_arrival_is_first_sighting(self):
        r = simulate([(298, HOUR)])
        self.assertEqual((r.status, r.arrival_s), ("ON_TIME", 298))
        self.assertEqual(simulate([(306, HOUR)]).status, "LATE")

    def test_late(self):
        r = simulate([(480, HOUR)])
        self.assertEqual((r.status, r.minutes_late), ("LATE", 8.0))

    def test_absent(self):
        self.assertEqual(simulate([]).status, "ABSENT")

    def test_visit_before_class_does_not_count(self):
        r = simulate([(-500, -300), (600, HOUR)])
        self.assertEqual(r.status, "LATE")

    def test_short_occlusion_is_ignored(self):
        r = simulate([(0, 900), (930, HOUR)])
        self.assertEqual([k for _, k in r.events], ["arrived"])

    def test_leave_and_return(self):
        r = simulate([(0, 900), (1800, HOUR)])
        self.assertEqual([k for _, k in r.events],
                         ["arrived", "left", "returned"])
        self.assertAlmostEqual(r.coverage_pct, 75, delta=1)

    def test_passer_by_is_ignored(self):
        self.assertEqual(simulate([(100, 104)]).status, "ABSENT")

    def test_camera_lost_at_start(self):
        r = simulate([(0, HOUR)], lost=[(-600, 600)])
        self.assertEqual(r.status, "NO_DATA")

    def test_camera_lost_mid_class_keeps_on_time(self):
        r = simulate([(0, HOUR)], lost=[(1200, 1800)])
        self.assertEqual(r.status, "ON_TIME")
        self.assertIn("camera_lost", [k for _, k in r.events])
        self.assertAlmostEqual(r.observed_pct, 83.3, delta=0.5)
        self.assertGreater(r.coverage_pct, 98)

    def test_video_ends_too_early(self):
        self.assertEqual(simulate([], end=300).status, "NO_DATA")

    def test_no_video_at_all(self):
        r = SessionMonitor(HOUR).result()
        self.assertEqual((r.status, r.coverage_pct, r.observed_pct),
                         ("NO_DATA", None, 0.0))


class SettingsTest(unittest.TestCase):
    def load(self, data, **overrides):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps(data))
            return load_settings(path, **overrides)

    def test_file_then_override(self):
        s = self.load({"confidence": 0.3, "grace_min": 2}, grace_min=1)
        self.assertEqual((s.confidence, s.grace_min), (0.3, 1))

    def test_bad_values_rejected(self):
        for bad in ({"typo": 1}, {"confidence": "high"}, {"confidence": 2},
                    {"anchor": "head"}, {"min_hits": 20},
                    {"grace_min": 30}, {"sample_fps": 0}):
            with self.assertRaises(ValueError, msg=bad):
                self.load(bad)

    def test_example_file_is_valid(self):
        load_settings(Path(__file__).parent.parent / "settings.example.json")


if __name__ == "__main__":
    unittest.main()
