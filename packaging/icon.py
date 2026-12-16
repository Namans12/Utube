"""Draw the tray and download arrow used for the window and executable."""

from pathlib import Path
from PIL import Image, ImageDraw

root = Path(__file__).resolve().parents[1]
image = Image.new("RGBA", (512, 512))
pen = ImageDraw.Draw(image)
pen.rounded_rectangle((8, 8, 503, 503), radius=120, fill="#235de0")
pen.rounded_rectangle((97, 205, 415, 411), radius=89, fill="white")
pen.rounded_rectangle((155, 124, 357, 354), radius=34, fill="#235de0")
pen.rectangle((95, 179, 417, 230), fill="#235de0")
pen.rounded_rectangle((97, 193, 154, 288), radius=28, fill="white")
pen.rounded_rectangle((358, 193, 415, 288), radius=28, fill="white")
pen.rounded_rectangle((228, 84, 284, 246), radius=26, fill="white")
pen.polygon([(177, 215), (335, 215), (256, 302)], fill="white")
image.save(root / "UTube.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])

for selected in (True, False):
    icon = Image.new("RGBA", (240, 240))
    pen = ImageDraw.Draw(icon)
    pen.rounded_rectangle(
        (0, 0, 239, 239),
        radius=44,
        fill="#2159cf" if selected else "white",
        outline="#2159cf" if selected else "#8498b4",
        width=17,
    )
    if selected:
        pen.line([(51, 116), (101, 166), (191, 71)], fill="white", width=27, joint="curve")
    icon.save(root / ("checked.png" if selected else "unchecked.png"))
image.resize((360, 360), Image.Resampling.LANCZOS).save(root / "brand.png")
