import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / 'paper_experiments/scripts/scan_verifier_thresholds.py'
spec = importlib.util.spec_from_file_location('threshold_scan', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

final_path = Path(__file__).resolve().parents[1] / 'paper_experiments/scripts/finalize_three_threshold_evidence.py'
final_spec = importlib.util.spec_from_file_location('final_thresholds', final_path)
final_module = importlib.util.module_from_spec(final_spec)
final_spec.loader.exec_module(final_module)


class ThresholdScanTests(unittest.TestCase):
    def test_gt_actionability_uses_same_short_side_rule_as_predictions(self):
        large = '0 0.1 0.1 0.3 0.1 0.3 0.3 0.1 0.3'
        small = '0 0.1 0.1 0.15 0.1 0.15 0.15 0.1 0.15'
        self.assertEqual(
            final_module.actionable_gt_flags([large, small], 640, 640, 64),
            [True, False],
        )

    def test_zero_acceptance_not_perfect(self):
        self.assertEqual(module.acceptance_bounds(0, 0, 0), (None, None))

    def test_unknown_bounds(self):
        self.assertEqual(module.acceptance_bounds(8, 10, 1), (.8, .9))
        with self.assertRaises(ValueError):
            module.acceptance_bounds(8, 10, 3)

    def test_matching_does_not_double_count(self):
        self.assertEqual(module.matching([[.9, .8]]), 1)
        self.assertEqual(module.matching([[.9, .8], [.7, .1]]), 2)
        self.assertEqual(module.matching([[], []]), 0)


if __name__ == '__main__':
    unittest.main()
