"""Regression tests for the frozen S0 experiment."""

import unittest

from waste_sim.runner import run_s0_experiment
from waste_sim.scenarios import build_default_s0_scenarios


class S0SimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.result = run_s0_experiment()

    def test_manifest_has_five_groups_and_fifty_episodes(self) -> None:
        scenarios = build_default_s0_scenarios()
        self.assertEqual(len(scenarios), 50)
        self.assertEqual(len({item.scenario_id for item in scenarios}), 50)
        self.assertEqual(sorted({item.group for item in scenarios}), sorted(self.result.summary["groups"]))
        self.assertTrue(all(3 <= item.object_count <= 6 for item in scenarios))

    def test_main_protocol_metrics_are_complete(self) -> None:
        summary = self.result.summary
        self.assertEqual(summary["state_transition_accuracy"], 1.0)
        self.assertEqual(summary["false_completion_rate"], 0.0)
        self.assertEqual(summary["illegal_execution_rate"], 0.0)
        self.assertEqual(summary["event_chain_completeness"], 1.0)

    def test_all_guard_probes_pass(self) -> None:
        self.assertTrue(all(self.result.guard_probes.values()), self.result.guard_probes)

    def test_semantic_conflict_never_reaches_executor(self) -> None:
        conflicts = [item for item in self.result.episode_results if item.group == "S3_semantic_conflict"]
        self.assertEqual(len(conflicts), 10)
        self.assertTrue(all(item.execution_count == 0 for item in conflicts))
        self.assertTrue(all(item.human_review_interrupt for item in conflicts))

    def test_controller_success_is_not_equated_with_removal(self) -> None:
        false_success = [item for item in self.result.episode_results if item.group == "S5_false_success_or_uncertain"]
        self.assertEqual(len(false_success), 10)
        self.assertTrue(all(item.execution_count == 1 for item in false_success))
        self.assertTrue(all(item.actual_task_status != "completed" for item in false_success))


if __name__ == "__main__":
    unittest.main()

