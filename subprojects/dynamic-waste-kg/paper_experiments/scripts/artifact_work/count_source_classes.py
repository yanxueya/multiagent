from collections import Counter, defaultdict
from pathlib import Path

NAMES = [
    "concrete", "brick", "tile", "wood", "gypsum_board", "foam",
    "metal", "soft_plastic", "hard_plastic", "paperboard", "glass",
]


def count(root: Path, source_from_name: bool):
    counts = defaultdict(Counter)
    images = Counter()
    for split in ("train", "val", "test"):
        for path in (root / "labels" / split).glob("*.txt"):
            name = path.name.lower()
            if source_from_name:
                source = "codd" if name.startswith("codd") else "instseg" if name.startswith("instseg") else "glassdebris" if name.startswith("glassdebris") else "other"
            else:
                source = "laboratory"
            images[source] += 1
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    counts[source][NAMES[int(line.split()[0])]] += 1
    return images, counts


for root, by_name in [
    (Path("datasets/waste11_public_nocdw_20260904_v1"), True),
    (Path("datasets/waste11_lab_20260904"), False),
]:
    images, counts = count(root, by_name)
    for source in images:
        print(source, "images", images[source], "instances", sum(counts[source].values()))
        print(dict(counts[source]))
