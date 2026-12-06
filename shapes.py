"""shapes.py: closed-loop shape vertices/segments per level, plus point-to-segment distance math."""

import math


def get_shape_segments(shape, cx, cy, count):
    """Return (vertices, segments): template vertices and (x1, y1, x2, y2) pieces of the closed shape."""
    if shape == "diamond":
        vertices = [(cx, cy - 135), (cx + 165, cy), (cx, cy + 135), (cx - 165, cy)]
    elif shape == "triangle":
        vertices = _polygon(cx, cy, 148, 3, -math.pi / 2)
    elif shape == "hourglass":
        vertices = [(cx - 130, cy - 125), (cx + 130, cy - 125), (cx, cy), (cx + 130, cy + 125), (cx - 130, cy + 125), (cx, cy)]
    elif shape == "star5":
        vertices = [(cx + (156 if i % 2 == 0 else 66) * math.cos(-math.pi / 2 + i * math.pi / 5),
                     cy + (156 if i % 2 == 0 else 66) * math.sin(-math.pi / 2 + i * math.pi / 5)) for i in range(10)]
    else:  # circle
        vertices = _polygon(cx, cy, 130, count)
    pts = _sample_closed_polygon(vertices, count)
    return vertices, [(*pts[i], *pts[(i + 1) % count]) for i in range(count)]


def point_to_segment_distance(px, py, x1, y1, x2, y2):
    """Shortest distance from point (px, py) to segment (x1, y1)-(x2, y2)."""
    dx, dy = x2 - x1, y2 - y1
    len_sq = dx * dx + dy * dy
    if len_sq == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / len_sq))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _polygon(cx, cy, radius, sides, start=0.0):
    return [(cx + radius * math.cos(start + 2 * math.pi * i / sides), cy + radius * math.sin(start + 2 * math.pi * i / sides))
            for i in range(sides)]


def _sample_closed_polygon(vertices, count):
    """Distribute `count` points evenly along the edges of a closed polygon."""
    n = len(vertices)
    lengths = [math.dist(vertices[i], vertices[(i + 1) % n]) for i in range(n)]
    step, points, edge, along = sum(lengths) / count, [], 0, 0.0
    for _ in range(count):
        (x1, y1), (x2, y2) = vertices[edge], vertices[(edge + 1) % n]
        t = along / lengths[edge] if lengths[edge] else 0
        points.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t))
        along += step
        while along >= lengths[edge] > 0:
            along -= lengths[edge]
            edge = (edge + 1) % n
    return points
