"""Prepare a deterministic V1/V3 prompt-version bridge on validation candidates.

Selection never uses ground-truth correctness or any VLM output.  It stratifies
the frozen review interval into four confidence bands and prioritizes distinct
source images so repeated instances from one frame do not dominate the bridge.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wastekg.llm.pure_qwen_prompt import (  # noqa: E402
    RESPONSE_SCHEMA_VERSION,
    SYSTEM_PROMPT_V3,
    USER_PROMPT_V3,
)


DEFAULT_SOURCE = (
    ROOT
    / "artifacts"
    / "waste10_full_C_vlm_probability_recalibration_20260923"
    / "manifest.json"
)
DEFAULT_OUT = (
    ROOT
    / "artifacts"
    / "pure_qwen_v3_prompt_bridge_val_20260927"
    / "manifest.json"
)
BANDS = ((0.40, 0.50), (0.50, 0.60), (0.60, 0.70), (0.70, 0.80))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def band_name(lower: float, upper: float) -> str:
    return f"{lower:.2f}-{upper:.2f}"


def select(items: list[dict], per_band: int) -> list[dict]:
    selected: list[dict] = []
    used_images: set[str] = set()
    for lower, upper in BANDS:
        pool = sorted(
            (x for x in items if lower <= float(x["confidence"]) < upper),
            key=lambda x: (x["selection_rank"], x["id"]),
        )
        chosen: list[dict] = []
        # First pass: make the bridge robust to repeated candidates per image.
        for item in pool:
            if item["image"] not in used_images:
                chosen.append(item)
                used_images.add(item["image"])
                if len(chosen) == per_band:
                    break
        # A deterministic fallback is kept for larger requested sample sizes.
        if len(chosen) < per_band:
            chosen_ids = {x["id"] for x in chosen}
            for item in pool:
                if item["id"] not in chosen_ids:
                    chosen.append(item)
                    if len(chosen) == per_band:
                        break
        if len(chosen) != per_band:
            raise ValueError(
                f"Band {band_name(lower, upper)} has only {len(chosen)} usable items"
            )
        selected.extend(chosen)
    return selected


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--per-band", type=int, default=25)
    args = parser.parse_args()
    if args.per_band <= 0:
        raise ValueError("--per-band must be positive")
    if args.out.exists():
        raise FileExistsError(args.out)

    source = json.loads(args.source.read_text(encoding="utf-8"))
    selected = select(source["items"], args.per_band)
    manifest = {
        "status": "frozen_prompt_version_bridge",
        "purpose": "paired V1/V3 prompt regression; not threshold calibration",
        "split": source.get("split", "val"),
        "source_manifest": str(args.source.resolve()),
        "source_manifest_sha256": digest(args.source),
        "response_schema_version": RESPONSE_SCHEMA_VERSION,
        "selection": {
            "confidence_interval": [0.40, 0.80],
            "bands": [band_name(*band) for band in BANDS],
            "per_band": args.per_band,
            "rule": (
                "within each band sort by frozen selection_rank; prioritize globally "
                "distinct images; do not use GT correctness or VLM output"
            ),
            "sampling_unit": "candidate_instance",
            "unique_images": len({x["image"] for x in selected}),
        },
        "system": SYSTEM_PROMPT_V3,
        "user": USER_PROMPT_V3,
        "items": selected,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "out": str(args.out),
                "sha256": digest(args.out),
                "items": len(selected),
                "unique_images": manifest["selection"]["unique_images"],
                "per_band": args.per_band,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
