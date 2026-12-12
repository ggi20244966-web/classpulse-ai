"""YOLO person detector. Swap this class to try another model: anything with
a detect(frame) method that returns person boxes will work."""


class PersonDetector:
    def __init__(self, model_path="yolo26n.pt", confidence=0.4):
        try:
            from ultralytics import YOLO    # late import: tests run without it
        except ImportError as e:
            raise RuntimeError(
                "YOLO is not installed. Run: pip install -r requirements.txt"
            ) from e
        self.model = YOLO(model_path)
        self.confidence = confidence

    def detect(self, frame):
        """Returns person boxes as [x1, y1, x2, y2] in pixels."""
        result = self.model(frame, classes=[0], conf=self.confidence,
                            verbose=False)[0]
        return result.boxes.xyxy.tolist()
