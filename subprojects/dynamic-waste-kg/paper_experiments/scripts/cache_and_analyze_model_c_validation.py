"""Cache frozen model-C validation candidates and derive structural thresholds.

The script evaluates public and laboratory validation domains separately.  It
does not remove small, border-touching, or otherwise difficult instances.  The
joint working point must satisfy the same criterion in both domains, so the
large public validation set cannot numerically swamp the laboratory domain.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parents[1]
sys.path.insert(0, str(ROOT))

from wastekg.yolo.image_pipeline import records_from_yolo_result
from wastekg.yolo.ultralytics_runtime import prepare_ultralytics_runtime


DEFAULT_WEIGHTS = (
    WORKSPACE
    / "runs/segment/outputs/yolo_runs/waste10_full_mixed/"
    "model_c_full_mineral10_seed0/weights/best.pt"
)
DOMAINS = {
    "public": ROOT / "datasets/waste10_public_full_seqsplit_20260922_v1",
    "lab": ROOT / "datasets/waste10_lab_mineral_20260921_v1",
}
THRESHOLDS = (
    0.01,
    0.02,
    0.03,
    0.04,
    0.05,
    0.075,
    0.10,
    0.125,
    0.15,
    0.175,
    0.20,
    0.25,
    0.30,
    0.35,
    0.40,
    0.45,
    0.50,
    0.60,
    0.70,
    0.80,
    0.85,
    0.90,
    0.95,
)
RASTER_SIZE = 320


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def rasterize(points, width: int, height: int) -> np.ndarray:
    mask = np.zeros((RASTER_SIZE, RASTER_SIZE), np.uint8)
    if len(points) >= 3:
        scaled = np.asarray(
            [[
                (
                    round(float(x) / width * (RASTER_SIZE - 1)),
                    round(float(y) / height * (RASTER_SIZE - 1)),
                )
                for x, y in points
            ]],
            dtype=np.int32,
        )
        cv2.fillPoly(mask, scaled, 1)
    return mask.astype(bool)


def maximum_cardinality_matches(
    matrix: np.ndarray, cutoff: float = 0.5
) -> list[tuple[int, int]]:
    owners: dict[int, int] = {}

    def visit(gt_index: int, seen: set[int]) -> bool:
        for pred_index in np.argsort(-matrix[gt_index], kind="stable"):
            pred_index = int(pred_index)
            if matrix[gt_index, pred_index] < cutoff or pred_index in seen:
                continue
            seen.add(pred_index)
            if pred_index not in owners or visit(owners[pred_index], seen):
                owners[pred_index] = gt_index
                return True
        return False

    for gt_index in range(len(matrix)):
        visit(gt_index, set())
    return [(gt_index, pred_index) for pred_index, gt_index in sorted(owners.items())]


def blank_totals() -> dict[str, dict[str, int]]:
    return {
        f"{threshold:g}": {
            "gt": 0,
            "candidates": 0,
            "matched": 0,
            "class_correct": 0,
            "unmatched_candidates": 0,
        }
        for threshold in THRESHOLDS
    }


def finalize_rows(totals: dict[str, dict[str, int]], images: int) -> list[dict]:
    rows = []
    for threshold in THRESHOLDS:
        row = totals[f"{threshold:g}"]
        gt = row["gt"]
        candidates = row["candidates"]
        matched = row["matched"]
        rows.append(
            {
                "threshold": threshold,
                **row,
                "mask_recall_at_iou50": matched / gt if gt else None,
                "candidate_match_fraction": matched / candidates if candidates else None,
                "classification_accuracy_on_matched": (
                    row["class_correct"] / matched if matched else None
                ),
                "correctly_classified_gt_recall": (
                    row["class_correct"] / gt if gt else None
                ),
                "automatic_accept_precision_proxy": (
                    row["class_correct"] / candidates if candidates else None
                ),
                "candidates_per_image": candidates / images if images else None,
            }
        )
    return rows


def evaluate_domain(model, weights: Path, domain: str, dataset: Path, out: Path, device: str):
    split = "val"
    image_dir = dataset / "images" / split
    label_dir = dataset / "labels" / split
    gt_cache_path = dataset / "labels" / f"{split}.cache"
    if not image_dir.is_dir() or not label_dir.is_dir() or not gt_cache_path.is_file():
        raise FileNotFoundError(f"Incomplete {domain} validation dataset: {dataset}")

    gt_cache = np.load(gt_cache_path, allow_pickle=True).item()
    gt_by_name = {Path(item["im_file"]).name: item for item in gt_cache["labels"]}
    images = sorted(path for path in image_dir.iterdir() if path.is_file())
    totals = blank_totals()
    records: list[dict] = []
    max_det_hit_images = 0

    for image_index, image_path in enumerate(images, start=1):
        result = model.predict(
            str(image_path),
            imgsz=640,
            rect=False,
            batch=1,
            conf=0.01,
            iou=0.7,
            max_det=300,
            device=device,
            half=False,
            agnostic_nms=False,
            augment=False,
            save=False,
            verbose=False,
        )[0]
        height, width = result.orig_shape
        predictions = records_from_yolo_result(result)
        max_det_hit_images += int(len(predictions) >= 300)

        cached_gt = gt_by_name[image_path.name]
        gt_classes = [int(value) for value in cached_gt["cls"].reshape(-1).tolist()]
        gt_masks = [
            rasterize((np.asarray(segment) * [width, height]).tolist(), width, height)
            for segment in cached_gt["segments"]
        ]
        pred_masks = [
            rasterize(prediction["mask_polygon"], width, height)
            for prediction in predictions
        ]
        ious = np.zeros((len(gt_masks), len(pred_masks)), dtype=np.float32)
        for gt_index, gt_mask in enumerate(gt_masks):
            for pred_index, pred_mask in enumerate(pred_masks):
                union = np.logical_or(gt_mask, pred_mask).sum()
                if union:
                    ious[gt_index, pred_index] = (
                        np.logical_and(gt_mask, pred_mask).sum() / union
                    )

        prediction_rows = []
        for pred_index, prediction in enumerate(predictions):
            top3 = prediction.get("metadata", {}).get("top3", [])
            prediction_rows.append(
                {
                    "candidate": pred_index + 1,
                    "class": prediction["yolo_class_name"],
                    "confidence": prediction["yolo_confidence"],
                    "bbox_xyxy": prediction["bbox_xyxy"],
                    "mask_polygon": prediction["mask_polygon"],
                    "top3": top3,
                    "top1_top2_margin": (
                        float(top3[0]["score"] - top3[1]["score"])
                        if len(top3) >= 2
                        else None
                    ),
                }
            )

        label_path = label_dir / f"{image_path.stem}.txt"
        records.append(
            {
                "image": image_path.name,
                "image_sha256": sha256(image_path),
                "label_sha256": sha256(label_path),
                "shape": [height, width],
                "gt_classes": gt_classes,
                "raw_label_rows": len(
                    [line for line in label_path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
                ),
                "deduplicated_gt_rows": max(
                    0,
                    len(
                        [line for line in label_path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
                    )
                    - len(gt_classes),
                ),
                "predictions": prediction_rows,
                "mask_iou": ious.tolist(),
            }
        )

        for threshold in THRESHOLDS:
            selected = [
                pred_index
                for pred_index, prediction in enumerate(prediction_rows)
                if prediction["confidence"] >= threshold
            ]
            selected_matrix = ious[:, selected] if selected else np.zeros((len(gt_masks), 0))
            pairs = maximum_cardinality_matches(selected_matrix)
            row = totals[f"{threshold:g}"]
            row["gt"] += len(gt_classes)
            row["candidates"] += len(selected)
            row["matched"] += len(pairs)
            row["class_correct"] += sum(
                prediction_rows[selected[local_pred_index]]["class"]
                == model.names[gt_classes[gt_index]]
                for gt_index, local_pred_index in pairs
            )
            row["unmatched_candidates"] += len(selected) - len(pairs)

        if image_index % 50 == 0 or image_index == len(images):
            print(f"{domain}: {image_index}/{len(images)} images", flush=True)

    rows = finalize_rows(totals, len(images))
    payload = {
        "status": f"frozen mineral10 model-C {domain} validation cache",
        "domain": domain,
        "weights": str(weights.resolve()),
        "weights_sha256": sha256(weights),
        "dataset": str(dataset.resolve()),
        "data_yaml_sha256": sha256(dataset / "data.yaml"),
        "classes": {int(index): name for index, name in model.names.items()},
        "images": len(images),
        "imgsz": 640,
        "conf_floor": 0.01,
        "nms_iou": 0.7,
        "max_det": 300,
        "size_or_border_filter": None,
        "duplicate_gt_rows_removed": sum(row["deduplicated_gt_rows"] for row in records),
        "max_det_hit_images": max_det_hit_images,
        "matching": "class-agnostic maximum-cardinality mask IoU>=0.5 on 320x320 rasters",
        "gt_source": "Ultralytics labels/val.cache after native duplicate removal",
        "threshold_totals": totals,
        "threshold_rows": rows,
        "records": records,
    }
    (out / f"{domain}_cache.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    (out / f"{domain}_summary.json").write_text(
        json.dumps(
            {key: value for key, value in payload.items() if key != "records"},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    with (out / f"{domain}_threshold_curve.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    return payload


def select_joint_thresholds(domain_payloads: dict[str, dict]) -> dict:
    rows_by_domain = {
        domain: {row["threshold"]: row for row in payload["threshold_rows"]}
        for domain, payload in domain_payloads.items()
    }
    floor_recall = {
        domain: rows[THRESHOLDS[0]]["mask_recall_at_iou50"]
        for domain, rows in rows_by_domain.items()
    }

    tp_candidates = [
        threshold
        for threshold in THRESHOLDS
        if all(
            rows_by_domain[domain][threshold]["mask_recall_at_iou50"]
            >= floor_recall[domain] - 0.01
            for domain in rows_by_domain
        )
    ]
    if not tp_candidates:
        raise RuntimeError("No Tp candidate satisfies the two-domain recall constraint")
    tp = max(tp_candidates)

    tr_candidates = [
        threshold
        for threshold in THRESHOLDS
        if threshold > tp
        and all(
            rows_by_domain[domain][threshold]["candidate_match_fraction"] >= 0.80
            for domain in rows_by_domain
        )
    ]
    if not tr_candidates:
        raise RuntimeError("No Tr candidate satisfies the two-domain localization constraint")
    tr = min(tr_candidates)

    ta_candidates = [
        threshold
        for threshold in THRESHOLDS
        if threshold > tr
        and all(
            rows_by_domain[domain][threshold]["automatic_accept_precision_proxy"] >= 0.98
            for domain in rows_by_domain
        )
    ]
    if not ta_candidates:
        raise RuntimeError("No Ta candidate satisfies the two-domain acceptance constraint")
    ta = min(ta_candidates)

    domain_details = {}
    for domain, rows in rows_by_domain.items():
        floor_candidates = rows[THRESHOLDS[0]]["candidates"]
        domain_details[domain] = {
            "floor_mask_recall": floor_recall[domain],
            "metrics_at_Tp": rows[tp],
            "metrics_at_Tr": rows[tr],
            "metrics_at_Ta": rows[ta],
            "route_counts": {
                "observed_at_conf_floor": floor_candidates,
                "discarded_below_tp": floor_candidates - rows[tp]["candidates"],
                "review_required_tp_to_tr": rows[tp]["candidates"] - rows[tr]["candidates"],
                "vlm_review_tr_to_ta": rows[tr]["candidates"] - rows[ta]["candidates"],
                "auto_accept_at_or_above_ta": rows[ta]["candidates"],
            },
        }

    return {
        "status": "two-domain validation-derived structural working point",
        "Tp": tp,
        "Tp_rule": (
            "largest scanned threshold whose mask-IoU50 recall loss is <=1 percentage "
            "point from conf=0.01 in every validation domain"
        ),
        "Tr": tr,
        "Tr_rule": (
            "smallest scanned threshold above Tp with matched/candidates >=0.80 in "
            "every validation domain"
        ),
        "Ta": ta,
        "Ta_rule": (
            "smallest scanned threshold above Tr with correct-class matched/candidates "
            ">=0.98 in every validation domain"
        ),
        "domain_details": domain_details,
        "warning": (
            "These are structural YOLO working points. Tr and Ta become final selective-"
            "VLM thresholds only after representative validation candidates show "
            "incremental VLM benefit under the frozen confirmation-only rule."
        ),
    }


def plot_curves(
    domain_payloads: dict[str, dict],
    selection: dict,
    out: Path,
    *,
    stem: str = "threshold_curve_two_domains",
    title: str = "Frozen mineral10 model C: two-domain validation threshold scan",
) -> None:
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(12, 8), sharex="col", constrained_layout=True)
    for column, (domain, payload) in enumerate(domain_payloads.items()):
        rows = payload["threshold_rows"]
        x = [row["threshold"] for row in rows]
        axes[0, column].plot(
            x,
            [row["mask_recall_at_iou50"] for row in rows],
            "o-",
            label="Mask recall @ IoU 0.50",
        )
        axes[0, column].plot(
            x,
            [row["candidate_match_fraction"] for row in rows],
            "s-",
            label="Matched / candidates",
        )
        axes[0, column].plot(
            x,
            [row["automatic_accept_precision_proxy"] for row in rows],
            "^-",
            label="Correct matches / candidates",
        )
        axes[0, column].set_title(f"{domain.capitalize()} validation")
        axes[0, column].set_ylim(0, 1.03)
        axes[0, column].set_ylabel("Ratio")
        axes[0, column].grid(alpha=0.25)
        axes[1, column].plot(
            x,
            [row["candidates_per_image"] for row in rows],
            "o-",
            color="#7a3e9d",
        )
        axes[1, column].set_xlabel("YOLO confidence threshold")
        axes[1, column].set_ylabel("Candidates per image")
        axes[1, column].grid(alpha=0.25)
        for axis in (axes[0, column], axes[1, column]):
            for value, label, color in (
                (selection["Tp"], "Tp", "#2c7fb8"),
                (selection["Tr"], "Tr", "#f28e2b"),
                (selection["Ta"], "Ta", "#d62728"),
            ):
                axis.axvline(value, color=color, linestyle="--", alpha=0.85)
                if axis is axes[0, column]:
                    axis.text(
                        value,
                        0.04,
                        f"{label}={value:g}",
                        rotation=90,
                        va="bottom",
                        ha="right",
                        color=color,
                    )
    axes[0, 0].legend(fontsize=8)
    fig.suptitle(title)
    fig.savefig(out / f"{stem}.png", dpi=240)
    fig.savefig(out / f"{stem}.svg")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "artifacts/waste10_full_C_validation_thresholds_20260923",
    )
    parser.add_argument("--device", default="0")
    args = parser.parse_args()
    weights = args.weights.resolve()
    out = args.out.resolve()
    if not weights.is_file():
        raise FileNotFoundError(weights)
    if out.exists():
        raise FileExistsError(f"Refusing to overwrite: {out}")
    out.mkdir(parents=True)

    prepare_ultralytics_runtime(ROOT)
    from ultralytics import YOLO
    from wastekg.yolo.candidate_scores import CandidateScorePredictor

    model = YOLO(str(weights))
    model.predictor = None
    domain_payloads = {}
    for domain, dataset in DOMAINS.items():
        # Pass the custom predictor on every first call after reset so same-anchor
        # Top-3 scores remain available for the later VLM sampling stage.
        original_predict = model.predict

        def predict_with_scores(*predict_args, **predict_kwargs):
            predict_kwargs.setdefault("predictor", CandidateScorePredictor)
            return original_predict(*predict_args, **predict_kwargs)

        model.predict = predict_with_scores
        domain_payloads[domain] = evaluate_domain(
            model, weights, domain, dataset, out, args.device
        )
        model.predict = original_predict
        model.predictor = None

    selection = select_joint_thresholds(domain_payloads)
    manifest = {
        "weights": str(weights),
        "weights_sha256": sha256(weights),
        "domains": {
            domain: {
                key: value
                for key, value in payload.items()
                if key not in {"records", "threshold_rows"}
            }
            for domain, payload in domain_payloads.items()
        },
        "threshold_selection": selection,
    }
    (out / "selection.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    plot_curves(domain_payloads, selection, out)
    print(json.dumps(selection, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
