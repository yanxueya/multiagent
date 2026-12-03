from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _font(size: int) -> ImageFont.ImageFont:
    for path in (Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\arial.ttf")):
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def main() -> int:
    parser = argparse.ArgumentParser(description="Build contact sheets for E4 before/after captures.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rows-per-sheet", type=int, default=6)
    args = parser.parse_args()

    pairs: list[tuple[str, Path, Path]] = []
    for directory in sorted(args.input.glob("comparison_scene_*")):
        before = directory / "rgb" / "C0_fixed_scene.jpg"
        after = directory / "rgb" / "C1_variant_scene.jpg"
        if before.exists() and after.exists():
            pairs.append((directory.name, before, after))

    args.output.mkdir(parents=True, exist_ok=True)
    cell_w, cell_h, label_h = 480, 360, 52
    title_font = _font(24)
    header_font = _font(22)
    label_font = _font(17)

    for page_index in range(0, len(pairs), args.rows_per_sheet):
        page = pairs[page_index : page_index + args.rows_per_sheet]
        canvas = Image.new("RGB", (cell_w * 2, 58 + len(page) * (cell_h + label_h)), "white")
        draw = ImageDraw.Draw(canvas)
        draw.text((12, 8), "E4原始采集：动作前 / 动作后候选对", fill="black", font=title_font)
        draw.text((cell_w // 2 - 35, 31), "动作前 C0", fill="#174a7e", font=header_font)
        draw.text((cell_w + cell_w // 2 - 35, 31), "动作后 C1", fill="#8b1a1a", font=header_font)
        y = 58
        for name, before, after in page:
            for col, path in enumerate((before, after)):
                image = Image.open(path).convert("RGB")
                image.thumbnail((cell_w, cell_h), Image.Resampling.LANCZOS)
                x = col * cell_w + (cell_w - image.width) // 2
                yy = y + (cell_h - image.height) // 2
                canvas.paste(image, (x, yy))
            draw.rectangle((0, y + cell_h, cell_w * 2, y + cell_h + label_h), fill="#f4f4f4")
            draw.text((12, y + cell_h + 12), name, fill="black", font=label_font)
            draw.line((0, y + cell_h + label_h - 1, cell_w * 2, y + cell_h + label_h - 1), fill="#b0b0b0", width=1)
            y += cell_h + label_h
        output_path = args.output / f"e4_capture_contact_sheet_{page_index // args.rows_per_sheet + 1:02d}.jpg"
        canvas.save(output_path, quality=94)
        print(output_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
