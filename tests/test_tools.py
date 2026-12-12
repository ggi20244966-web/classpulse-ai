import unittest
from datetime import datetime

from tools.live_test import build_csv


class LiveTestTool(unittest.TestCase):
    def test_class_starts_soon(self):
        text, start, end = build_csv("R7", datetime(2026, 12, 10, 14, 31, 40))
        self.assertEqual(start.strftime("%H:%M"), "14:34")
        self.assertEqual(end.strftime("%H:%M"), "14:39")
        self.assertIn("R7,Me,Live Test,Thursday,14:34,14:39", text)

    def test_refuses_to_cross_midnight(self):
        with self.assertRaises(ValueError):
            build_csv("R7", datetime(2026, 12, 10, 23, 58))


if __name__ == "__main__":
    unittest.main()
