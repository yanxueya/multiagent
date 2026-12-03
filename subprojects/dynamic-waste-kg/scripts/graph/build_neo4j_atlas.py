"""Build an offline, English KG explorer from an audited Neo4j snapshot.

No business facts are added or edited. SVG cards expose stored properties;
only snapshot edges are drawn as graph relationships.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def build(snapshot_path: Path, output: Path) -> dict:
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    nodes = data["nodes"]
    by_id = {n["id"]: n for n in nodes}
    assert len(by_id) == len(nodes)
    assert all(e["source"] in by_id and e["target"] in by_id for e in data["edges"])
    categories = [n for n in nodes if "WasteCategory" in n["labels"]]
    event_types = [n for n in nodes if "EventTypeDefinition" in n["labels"]]
    actions = [n for n in nodes if "ActionTypeDefinition" in n["labels"]]
    assert len(categories) == 10 and len(event_types) == 8 and len(actions) == 14
    data["exported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    data["source_sha256"] = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
    data["source_file"] = str(snapshot_path.relative_to(ROOT))
    # Bind evidence to this exact case, not just to any two Scene records.
    evidence = {}
    for n in nodes:
        if "Scene" not in n["labels"]:
            continue
        scene = n["properties"]["scene_id"]
        if scene.startswith("comparison_scene_001_20260717_003218:"):
            suffix = "before" if scene.endswith(":C0") else "after"
            original = Path(n["properties"]["rgb_ref"])
            fallback = ROOT / f"artifacts/neo4j_live_review_20261103/evidence/e4-003218-{suffix}.jpg"
            image = original if original.is_file() else fallback
            if image.is_file():
                evidence[n["id"]] = "data:image/jpeg;base64," + base64.b64encode(image.read_bytes()).decode()
    data["evidence"] = evidence
    template = (Path(__file__).parent / "templates/neo4j_atlas.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=True).replace("<", "\\u003c")
    html = template.replace("__KG_DATA__", payload)
    assert "__KG_DATA__" not in html
    output.mkdir(parents=True, exist_ok=True)
    previous = output / "source/pre_neo4j_atlas_20261103.html"
    if (output / "index.html").exists() and not previous.exists():
        previous.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(output / "index.html", previous)
    (output / "index.html").write_text(html, encoding="utf-8")
    (output / "snapshot.json").write_text(json.dumps({k:v for k,v in data.items() if k != "evidence"}, indent=2), encoding="utf-8")
    # Extract the exact runtime script for Node syntax and DOM-behaviour checks.
    script = html.split('<script id="atlas-runtime">', 1)[1].split("</script>", 1)[0]
    (output / "atlas_runtime.js").write_text(script, encoding="utf-8")
    query_source = ROOT / "artifacts/neo4j_schema_display_20261103"
    for name in ["wastekg.grass", "browser_queries.cypher"]:
        shutil.copy2(query_source / name, output / name)
    result = {
        "nodes": len(nodes), "relationships": len(data["edges"]),
        "recorded_business_nodes": sum("KGSchemaDefinition" not in n["labels"] for n in nodes),
        "recorded_business_edges": sum(not e["relation"].startswith("SCHEMA_") for e in data["edges"]),
        "categories": len(categories), "event_types": len(event_types), "action_definitions": len(actions),
        "embedded_evidence_images": len(evidence), "source_sha256": data["source_sha256"],
        "database_mutated": False, "browser_style_applied": False,
    }
    (output / "build_check.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=ROOT / "artifacts/neo4j_live_review_20261103/after_snapshot.json")
    parser.add_argument("--output", type=Path, default=ROOT / "visualizations/kg_atlas")
    args = parser.parse_args()
    print(json.dumps(build(args.snapshot, args.output), indent=2))
