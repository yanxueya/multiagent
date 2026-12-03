"""Run the frozen 50-episode S0 experiment and persist its evidence files."""

from __future__ import annotations

import argparse
from pathlib import Path

from waste_sim.reporting import write_s0_outputs
from waste_sim.runner import run_s0_experiment


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results/s0_v1_20260926"),
        help="Output directory relative to the current working directory.",
    )
    args = parser.parse_args()
    result = run_s0_experiment()
    paths = write_s0_outputs(result, args.output)
    print(f"episodes={result.summary['episode_count']}")
    print(f"state_transition_accuracy={result.summary['state_transition_accuracy']:.6f}")
    print(f"false_completion_rate={result.summary['false_completion_rate']:.6f}")
    print(f"illegal_execution_rate={result.summary['illegal_execution_rate']:.6f}")
    print(f"event_chain_completeness={result.summary['event_chain_completeness']:.6f}")
    for name, path in paths.items():
        print(f"{name}={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

