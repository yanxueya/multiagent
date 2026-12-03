from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[2] / "paper_experiments" / "rendered" / "three_threshold_history_20260924"
pages = sorted(root.glob("page-*.png"))
font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
font = ImageFont.truetype(str(font_path), 22)
cols, rows = 3, 3
tw, th = 430, 556
margin, label_h = 20, 34
for start in range(0, len(pages), cols * rows):
    batch = pages[start:start + cols * rows]
    sheet = Image.new("RGB", (cols * (tw + margin) + margin, rows * (th + label_h + margin) + margin), "#D9D9D9")
    draw = ImageDraw.Draw(sheet)
    for j, p in enumerate(batch):
        im = Image.open(p).convert("RGB")
        im.thumbnail((tw, th))
        x = margin + (j % cols) * (tw + margin)
        y = margin + (j // cols) * (th + label_h + margin)
        sheet.paste(im, (x + (tw-im.width)//2, y))
        draw.text((x, y + th + 4), p.stem, fill="#222222", font=font)
    sheet.save(root / f"contact-{start//(cols*rows)+1:02d}.jpg", quality=92)
print(len(pages), "pages", len(list(root.glob('contact-*.jpg'))), "contact sheets")
