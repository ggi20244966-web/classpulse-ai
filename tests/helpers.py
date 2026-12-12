"""Fake detector and video so tests run without YOLO or a camera."""
import cv2
import numpy as np

WHOLE_FRAME = [[[0, 0], [1, 0], [1, 1], [0, 1]]]


def picture(teacher):
    return np.full((240, 320, 3), 255 if teacher else 0, np.uint8)


class FakeDetector:
    """Reports a person in every white frame."""
    def detect(self, frame):
        return [[100, 50, 160, 200]] if frame.mean() > 128 else []


def make_video(path, seconds, arrives_at, fps=5):
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps,
                          (320, 240))
    for second in range(seconds):
        for _ in range(fps):
            out.write(picture(second >= arrives_at))
    out.release()
