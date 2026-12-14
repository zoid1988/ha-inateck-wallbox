"""Draw original project icons. Optional developer dependency: Pillow.

These generic charger illustrations are project artwork, not a vendor or HA logo.
The checked-in PNGs are sufficient for installation; Pillow is not a runtime dependency.
"""

from pathlib import Path

from PIL import Image, ImageDraw


def main():
    root = Path(__file__).resolve().parents[1]
    target = root / "custom_components/inateck_wallbox/brand"
    target.mkdir(exist_ok=True)
    # Draw once at a higher resolution to keep both output sizes smooth.
    scale = 4
    image = Image.new("RGBA", (256 * scale, 256 * scale))
    draw = ImageDraw.Draw(image)
    blue = "#1967A2"
    edge = "#134C78"
    mint = "#1CA77B"

    def rectangle(box, radius, fill, outline=None, width=1):
        draw.rounded_rectangle(
            tuple(v * scale for v in box),
            radius * scale,
            fill=fill,
            outline=outline,
            width=width * scale,
        )

    # Charger body and screen, with a charging bolt instead of a company mark.
    rectangle((16, 0, 174, 218), 28, blue, edge, 4)
    rectangle((42, 28, 148, 135), 14, "#F1FBFA")
    draw.polygon(
        [
            (x * scale, y * scale)
            for x, y in [(102, 39), (65, 87), (91, 87), (77, 124), (127, 68), (101, 68)]
        ],
        fill=mint,
    )
    rectangle((65, 165, 126, 177), 6, "#77E5BF")

    # Cable loop and connector; sampled Bezier curves retain a compact silhouette.
    segments = [
        ((174, 118), (249, 118), (251, 247), (198, 247)),
        ((198, 247), (155, 247), (135, 243), (135, 211)),
    ]
    points = []
    for a, b, c, d in segments:
        for step in range(65):
            t = step / 64
            points.append(
                tuple(
                    round(
                        scale
                        * (
                            (1 - t) ** 3 * a[i]
                            + 3 * (1 - t) ** 2 * t * b[i]
                            + 3 * (1 - t) * t * t * c[i]
                            + t**3 * d[i]
                        )
                    )
                    for i in (0, 1)
                )
            )
    draw.line(points, fill=blue, width=16 * scale, joint="curve")
    rectangle((120, 191, 151, 221), 7, edge)
    rectangle((123, 182, 130, 197), 2, edge)
    rectangle((141, 182, 148, 197), 2, edge)

    for name, size in [("icon.png", 256), ("icon@2x.png", 512)]:
        output = image.resize((size, size), Image.Resampling.LANCZOS)
        output.save(target / name, format="PNG", optimize=True)
        print(f"{name}: {size} x {size}, RGBA, transparent background")


if __name__ == "__main__":
    main()
