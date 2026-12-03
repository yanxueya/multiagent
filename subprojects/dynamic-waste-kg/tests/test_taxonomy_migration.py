"""Tests for the staged waste11 to mineral10 dataset migration."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml

from wastekg.data.taxonomy_migration import (
    LEGACY_WASTE11_CLASSES,
    MINERAL10_CLASSES,
    materialize_mineral10_dataset,
    remap_yolo_label_text,
)


class TaxonomyMigrationTests(unittest.TestCase):
    def test_remap_merges_mineral_classes_and_preserves_polygon_tokens(self) -> None:
        source = (
            "0 0.1 0.1 0.2 0.1 0.2 0.2\n"
            "1 0.3 0.3 0.4 0.3 0.4 0.4\n"
            "2 0.5 0.5 0.6 0.5 0.6 0.6\n"
            "10 0.7 0.7 0.8 0.7 0.8 0.8\n"
        )
        remapped, old_counts, new_counts = remap_yolo_label_text(source)
        self.assertEqual([line.split()[0] for line in remapped.splitlines()], ["0", "0", "1", "9"])
        self.assertEqual(old_counts[0], 1)
        self.assertEqual(old_counts[1], 1)
        self.assertEqual(new_counts[0], 2)
        self.assertEqual(new_counts[9], 1)
        for before, after in zip(source.splitlines(), remapped.splitlines()):
            self.assertEqual(before.split()[1:], after.split()[1:])

    def test_materialize_keeps_source_and_creates_new_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "legacy"
            output = root / "mineral10"
            for split in ("train", "val", "test"):
                (source / "images" / split).mkdir(parents=True)
                (source / "labels" / split).mkdir(parents=True)
                (source / "images" / split / f"instseg_{split}.jpg").write_bytes(b"image")
                (source / "labels" / split / f"instseg_{split}.txt").write_text(
                    "1 0.1 0.1 0.2 0.1 0.2 0.2\n", encoding="utf-8"
                )
            (source / "data.yaml").write_text(
                yaml.safe_dump({"names": dict(enumerate(LEGACY_WASTE11_CLASSES))}, sort_keys=False),
                encoding="utf-8",
            )

            manifest = materialize_mineral10_dataset(source, output)

            output_config = yaml.safe_load((output / "data.yaml").read_text(encoding="utf-8"))
            self.assertEqual(tuple(output_config["names"].values()), MINERAL10_CLASSES)
            self.assertTrue((source / "labels" / "train" / "instseg_train.txt").read_text().startswith("1 "))
            self.assertTrue((output / "labels" / "train" / "instseg_train.txt").read_text().startswith("0 "))
            self.assertEqual(manifest["mineral10_class_counts"]["mineral_aggregate"], 3)
            self.assertEqual(manifest["runtime_cutover"], "mineral10_runtime_active")
            with self.assertRaises(FileExistsError):
                materialize_mineral10_dataset(source, output)


if __name__ == "__main__":
    unittest.main()
