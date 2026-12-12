"""Teacher zone geometry. Points are stored as fractions (0 to 1) of the
frame size, so a zone still fits if the video resolution changes."""


def anchor_point(box, anchor="foot"):
    x1, y1, x2, y2 = box
    y = y2 if anchor == "foot" else (y1 + y2) / 2
    return (x1 + x2) / 2, y


def point_in_polygon(point, polygon):
    """Ray casting test."""
    x, y = point
    inside = False
    for i, (x1, y1) in enumerate(polygon):
        x2, y2 = polygon[i - 1]
        if (y1 > y) != (y2 > y):
            if x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def teacher_in_zone(boxes, zones, frame_w, frame_h, anchor="foot"):
    """True if any person box stands inside any teacher zone."""
    for box in boxes:
        px, py = anchor_point(box, anchor)
        # A box cut off at the frame edge must still count as inside the frame.
        point = (min(px / frame_w, 0.99), min(py / frame_h, 0.99))
        if any(point_in_polygon(point, zone) for zone in zones):
            return True
    return False
