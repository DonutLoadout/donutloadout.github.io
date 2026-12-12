from pathlib import Path
from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
SCALE = 16
SIZE = 64 * SCALE


def point(value: float) -> int:
    return round(value * SCALE)


canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
draw = ImageDraw.Draw(canvas)

draw.ellipse(
    (point(4), point(4), point(60), point(60)),
    fill="#140c1b",
    outline="#ff4d8d",
    width=point(3),
)
draw.ellipse(
    (point(16), point(17), point(46), point(47)),
    outline="#ff4d8d",
    width=point(9),
)
draw.ellipse(
    (point(24.5), point(25.5), point(37.5), point(38.5)),
    fill="#140c1b",
)
draw.polygon(
    [(point(42), point(23.5)), (point(54), point(32)), (point(42), point(40.5))],
    fill="#6ee7ff",
)

master = canvas.resize((512, 512), Image.Resampling.LANCZOS)
master.save(ROOT / "favicon.png", optimize=True)
master.save(ROOT / "brand-mark.png", optimize=True)
master.save(
    ROOT / "favicon.ico",
    format="ICO",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)

print("Rendered favicon.png, favicon.ico, and brand-mark.png")
