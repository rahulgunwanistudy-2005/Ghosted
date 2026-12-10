"""WCAG 2.1 contrast checker for the design tokens. Run: python design/contrast.py"""

PAIRS = [
    ("foreground / background", "#1c1917", "#faf8f5"),
    ("muted / background", "#66605a", "#faf8f5"),
    ("muted / surface", "#66605a", "#ffffff"),
    ("ghost / background", "#c2361b", "#faf8f5"),
    ("human / background", "#1f6f4a", "#faf8f5"),
    ("auto / background", "#3b5b8c", "#faf8f5"),
    ("warn / background", "#8a5a00", "#faf8f5"),
    ("dark foreground / background", "#ede8e1", "#141311"),
    ("dark muted / background", "#a39d95", "#141311"),
    ("dark ghost / background", "#f2694c", "#141311"),
    ("dark human / background", "#5bbf8e", "#141311"),
    ("dark auto / background", "#8fb0e0", "#141311"),
    ("dark warn / background", "#e0b44c", "#141311"),
]


def _channel(c: float) -> float:
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def luminance(hex_colour: str) -> float:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def ratio(a: str, b: str) -> float:
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


if __name__ == "__main__":
    for name, fg, bg in PAIRS:
        r = ratio(fg, bg)
        print(f"{name:32s} {r:5.2f}  {'AA' if r >= 4.5 else 'FAIL'}")
