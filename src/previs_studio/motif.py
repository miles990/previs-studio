"""Draw a bounded list of data primitives. No markup, files or scripts."""

from PIL import ImageDraw


def paint(img, story, cx, cy, size, t):
    d = ImageDraw.Draw(img)
    shapes = story.get("motif") or [
        ["oval", 10, 15, 80, 78, story["color"]],
        ["oval", 18, 28, 64, 42, "#212340"],
        ["oval", 34, 41, 7, 14, "#FAFAFE"],
        ["oval", 60, 41, 7, 14, "#FAFAFE"],
        ["box", 24, 76, 51, 7, "#FFCA68"],
    ]
    for kind, x, y, w, h, color in shapes:
        a = cx + (x - 50) * size / 100
        b = cy + (y - 50) * size / 100
        r, s = w * size / 100, h * size / 100
        if kind == "triangle":
            d.polygon([(a + r / 2, b), (a, b + s), (a + r, b + s)], fill=color)
        elif kind == "box":
            d.rounded_rectangle(
                [a, b, a + r, b + s], radius=min(r, s) * 0.11, fill=color
            )
        else:
            d.ellipse([a, b, a + r, b + s], fill=color)
