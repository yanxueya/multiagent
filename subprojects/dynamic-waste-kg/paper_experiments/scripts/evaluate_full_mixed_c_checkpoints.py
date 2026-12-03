"""Evaluate full-label model-C checkpoints on separate public and lab val sets."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parents[1]
RUN = (
    WORKSPACE
    / "runs/segment/outputs/yolo_runs/waste10_full_mixed/model_c_full_mineral10_seed0"
)
OUT = ROOT / "artifacts/waste10_full_C_checkpoint_val_scan_20260923"
A_WEIGHTS = (
    ROOT
    / "outputs/yolo_runs/waste10_full_public/yolo11n_seg_A_full_seed0/weights/best.pt"
)
DOMAINS = {
    "public_val": ROOT / "datasets/waste10_public_full_seqsplit_20260922_v1/data.yaml",
    "lab_val": ROOT / "datasets/waste10_lab_mineral_20260921_v1/data.yaml",
}

sys.path.insert(0, str(ROOT))
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def overall(metric) -> dict[str, float]:
    return {
        "precision": float(metric.mp),
        "recall": float(metric.mr),
        "map50": float(metric.map50),
        "map50_95": float(metric.map),
    }


def main() -> None:
    if OUT.exists():
        raise FileExistsError(OUT)
    if not RUN.is_dir() or not A_WEIGHTS.is_file():
        raise FileNotFoundError("Training run or baseline A is missing")
    OUT.mkdir(parents=True)
    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO

    candidates = [("A_baseline", A_WEIGHTS), ("C_best", RUN / "weights/best.pt")]
    candidates.extend(
        (f"C_{path.stem}", path)
        for path in sorted(
            (RUN / "weights").glob("epoch*.pt"),
            key=lambda path: int(path.stem.removeprefix("epoch")),
        )
    )
    candidates.append(("C_last", RUN / "weights/last.pt"))
    rows: list[dict] = []
    for candidate_index, (name, weights) in enumerate(candidates, start=1):
        if not weights.is_file():
            raise FileNotFoundError(weights)
        model = YOLO(str(weights))
        record = {"name": name, "weights": str(weights.resolve()), "weights_sha256": sha256(weights)}
        for domain, data in DOMAINS.items():
            metrics = model.val(
                data=str(data),
                split="val",
                imgsz=640,
                batch=4,
                device=0,
                workers=2,
                plots=False,
                verbose=False,
                project=str(OUT / "ultralytics"),
                name=f"{name}_{domain}",
                exist_ok=True,
            )
            record[domain] = {"box": overall(metrics.box), "mask": overall(metrics.seg)}
        rows.append(record)
        print(
            f"{candidate_index}/{len(candidates)} {name}: "
            f"public={record['public_val']['mask']['map50_95']:.4f}, "
            f"lab={record['lab_val']['mask']['map50_95']:.4f}",
            flush=True,
        )

    pareto = []
    for row in rows:
        public = row["public_val"]["mask"]["map50_95"]
        lab = row["lab_val"]["mask"]["map50_95"]
        dominated = any(
            other["public_val"]["mask"]["map50_95"] >= public
            and other["lab_val"]["mask"]["map50_95"] >= lab
            and (
                other["public_val"]["mask"]["map50_95"] > public
                or other["lab_val"]["mask"]["map50_95"] > lab
            )
            for other in rows
        )
        if not dominated:
            pareto.append(row["name"])

    result = {
        "status": "two-domain validation checkpoint scan",
        "selection_status": "not selected automatically; inspect Pareto frontier and per-class metrics",
        "run": str(RUN),
        "domains": {name: str(path) for name, path in DOMAINS.items()},
        "pareto_frontier": pareto,
        "rows": rows,
    }
    (OUT / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    flat_rows = []
    for row in rows:
        flat_rows.append(
            {
                "name": row["name"],
                "weights_sha256": row["weights_sha256"],
                "public_mask_p": row["public_val"]["mask"]["precision"],
                "public_mask_r": row["public_val"]["mask"]["recall"],
                "public_mask_map50": row["public_val"]["mask"]["map50"],
                "public_mask_map50_95": row["public_val"]["mask"]["map50_95"],
                "lab_mask_p": row["lab_val"]["mask"]["precision"],
                "lab_mask_r": row["lab_val"]["mask"]["recall"],
                "lab_mask_map50": row["lab_val"]["mask"]["map50"],
                "lab_mask_map50_95": row["lab_val"]["mask"]["map50_95"],
            }
        )
    with (OUT / "results.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=flat_rows[0].keys())
        writer.writeheader()
        writer.writerows(flat_rows)
    print(json.dumps({"pareto_frontier": pareto}, ensure_ascii=False))


if __name__ == "__main__":
    main()
