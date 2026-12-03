from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def font(size: int) -> ImageFont.ImageFont:
    path = Path(r"C:\Windows\Fonts\msyh.ttc")
    return ImageFont.truetype(str(path), size) if path.exists() else ImageFont.load_default()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rows", type=int, default=4)
    args = parser.parse_args()
    items = [(path.parent.name, path) for path in sorted(args.input.glob("*/comparison.jpg"))]
    args.output.mkdir(parents=True, exist_ok=True)
    row_w, row_h, label_h = 1280, 480, 42
    for offset in range(0, len(items), args.rows):
        page = items[offset : offset + args.rows]
        canvas = Image.new("RGB", (row_w, len(page) * (row_h + label_h)), "white")
        draw = ImageDraw.Draw(canvas)
        for index, (name, path) in enumerate(page):
            image = Image.open(path).convert("RGB")
            image.thumbnail((row_w, row_h), Image.Resampling.LANCZOS)
            y = index * (row_h + label_h)
            canvas.paste(image, ((row_w - image.width) // 2, y))
            draw.rectangle((0, y + row_h, row_w, y + row_h + label_h), fill="#f2f2f2")
            draw.text((10, y + row_h + 7), name, fill="black", font=font(18))
        out = args.output / f"e4_model_c_predictions_{offset // args.rows + 1:02d}.jpg"
        canvas.save(out, quality=94)
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
