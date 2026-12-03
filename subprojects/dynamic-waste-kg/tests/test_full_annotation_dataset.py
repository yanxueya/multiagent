"""Exercise annotation recovery across different original/frozen partitions."""
import tempfile
import unittest
from pathlib import Path

import yaml

from wastekg.data.full_annotation_dataset import build_full_annotation_dataset
from wastekg.data.taxonomy_migration import LEGACY_WASTE11_CLASSES


class FullAnnotationDatasetTests(unittest.TestCase):
    def test_restores_edge_and_tiny_rows_using_original_labels_and_frozen_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, reference, output = [Path(tmp) / x for x in ("source", "reference", "output")]
            for root in (source, reference):
                for split in ("train", "val", "test"):
                    (root / "images" / split).mkdir(parents=True)
                    (root / "labels" / split).mkdir(parents=True)
                (root / "data.yaml").write_text(yaml.safe_dump({"names": list(LEGACY_WASTE11_CLASSES)}))
            tiny = "1 0 0 0.001 0 0.001 0.001\n"
            large = "7 0.1 0.1 0.9 0.1 0.9 0.9\n"
            name = "instseg_mix01_1"
            (source / "images/train" / (name + ".jpg")).write_bytes(b"same-image")
            (reference / "images/val" / (name + ".jpg")).write_bytes(b"same-image")
            (source / "labels/train" / (name + ".txt")).write_text(tiny + tiny + large)
            (reference / "labels/val" / (name + ".txt")).write_text(large)
            manifest = build_full_annotation_dataset(source, reference, output)
            restored = (output / "labels/val" / (name + ".txt")).read_text()
            self.assertEqual(restored, tiny.replace("1 ", "0 ", 1) * 2 + large.replace("7 ", "6 ", 1))
            self.assertEqual(manifest["audit"]["restored_instances"], 2)
            self.assertEqual(manifest["splits"]["train"]["instances"], 0)
            self.assertEqual(manifest["splits"]["val"]["instances"], 3)
            self.assertEqual((source / "labels/train" / (name + ".txt")).read_text(), tiny + tiny + large)
            with self.assertRaises(FileExistsError):
                build_full_annotation_dataset(source, reference, output)
            (reference / "images/val" / (name + ".jpg")).write_bytes(b"wrong-image")
            invalid = Path(tmp) / "invalid"
            with self.assertRaisesRegex(ValueError, "Image identity mismatch"):
                build_full_annotation_dataset(source, reference, invalid)
            self.assertFalse(invalid.exists())


if __name__ == "__main__":
    unittest.main()
