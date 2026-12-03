"""Resume the frozen model-C Qwen manifest with three concurrent requests."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.attribute_reviewer import pilot_config


BASE = ROOT / "artifacts/waste10_full_C_vlm_threshold_calibration_20260923"


def load_module(path: Path):
    spec = importlib.util.spec_from_file_location("qwen_gap_transport", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=BASE / "manifest.json")
    parser.add_argument("--response-base", type=Path, default=BASE / "qwen_run_tr020_ta095")
    parser.add_argument("--low", type=float, default=0.20)
    parser.add_argument("--high", type=float, default=0.95)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    transport = load_module(
        ROOT / "paper_experiments/scripts/build_and_run_qwen_threshold_gaps.py"
    )
    transport.BASE = args.response_base
    response_dir = args.response_base / "responses_qwen"
    response_dir.mkdir(parents=True, exist_ok=True)
    config = pilot_config("qwen")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(transport.run_one, item, manifest, config)
            for item in manifest["items"]
            if args.low <= item["confidence"] < args.high
        ]
        for completed, future in enumerate(as_completed(futures), start=1):
            identifier, state = future.result()
            print(f"{completed}/{len(futures)} {identifier} {state}", flush=True)


if __name__ == "__main__":
    main()
