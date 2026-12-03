"""Audit Markdown links and high-risk terminology in the current documentation.

This script is read-only.  It scans every Markdown file below the project root,
then applies stricter terminology checks to the small set of current authority
documents.  Historical documents are allowed to contain old classes and
protocols when they are explicitly labelled as historical.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import unquote


LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")

AUTHORITY_FILES = (
    "README.md",
    "docs/README.md",
    "docs/current_research_baseline_20260925_zh.md",
    "docs/vlm_system_logic_zh.md",
    "docs/pure_qwen_verification_zh.md",
    "docs/yolo_llm_integration_zh.md",
    "docs/selective_qwen_kg_integration_zh.md",
    "docs/knowledge_seed_zh.md",
    "docs/knowledge_graph_runtime_zh.md",
    "datasets/docs/README.md",
    "datasets/docs/waste10_mineral_migration_20260921_zh.md",
    "datasets/docs/waste10_public_full_seqsplit_20260922_zh.md",
    "datasets/docs/waste10_mixed_full_ft_20260923_v1_zh.md",
    "paper_experiments/docs/README.md",
    "paper_experiments/docs/model_c_full_mixed_results_20260923_zh.md",
    "paper_experiments/docs/three_threshold_selection_complete_20260924_zh.md",
    "paper_experiments/docs/model_c_selective_qwen_independent_test_20260925_zh.md",
    "paper_experiments/protocols/mineral10_pure_qwen_v3/prompt.md",
)

RISK_PATTERNS = {
    "old_threshold_triplet": re.compile(
        r"(?:Tp\s*=\s*)?0?\.0?5.{0,40}(?:Tr\s*=\s*)?0?\.30.{0,40}(?:Ta\s*=\s*)?0?\.85",
        re.IGNORECASE | re.DOTALL,
    ),
    "old_frozen_threshold": re.compile(r"0?\.02\s*[/,，]\s*0?\.80\s*[/,，]\s*0?\.85"),
    "current_eleven_classes": re.compile(r"当前.{0,20}(?:11\s*类|十一类)"),
    "asserted_v3_decision_field": re.compile(
        r"(?:V3响应|V3输出).{0,30}(?:包含|包括).{0,20}`?decision`?", re.DOTALL
    ),
}

SKIP_DIR_NAMES = {
    ".git",
    ".venv",
    "artifacts",
    "node_modules",
    "outputs",
    "rendered",
    "archive",
}

THRESHOLD_STRICT_FILES = {
    "README.md",
    "docs/README.md",
    "docs/current_research_baseline_20260925_zh.md",
    "docs/vlm_system_logic_zh.md",
    "docs/pure_qwen_verification_zh.md",
    "docs/yolo_llm_integration_zh.md",
    "docs/selective_qwen_kg_integration_zh.md",
    "docs/knowledge_seed_zh.md",
    "docs/knowledge_graph_runtime_zh.md",
}


def strip_code_fences(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def resolve_link(source: Path, raw_target: str) -> Path | None:
    cleaned = raw_target.strip().strip("<>")
    if not cleaned:
        return None
    target = cleaned.split()[0]
    target = unquote(target.split("#", 1)[0].split("?", 1)[0])
    if not target or target.startswith("#") or SCHEME_RE.match(target):
        return None
    if any(token in target for token in ("<", ">", "*")):
        return None
    candidate = Path(target)
    if candidate.is_absolute():
        return candidate
    return (source.parent / candidate).resolve()


def audit(project_root: Path) -> dict:
    markdown_files = sorted(
        path
        for path in project_root.rglob("*.md")
        if not any(part in SKIP_DIR_NAMES or part.startswith("qa_") for part in path.parts)
    )
    broken_links: list[dict] = []
    for path in markdown_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), 1):
            for match in LINK_RE.finditer(line):
                resolved = resolve_link(path, match.group(1))
                if resolved is not None and not resolved.exists():
                    broken_links.append(
                        {
                            "file": str(path.relative_to(project_root)),
                            "line": line_number,
                            "target": match.group(1),
                        }
                    )

    terminology: list[dict] = []
    for relative in AUTHORITY_FILES:
        path = project_root / relative
        if not path.exists():
            terminology.append({"file": relative, "issue": "missing_authority_file"})
            continue
        text = strip_code_fences(path.read_text(encoding="utf-8", errors="replace"))
        for name, pattern in RISK_PATTERNS.items():
            if name in {"old_threshold_triplet", "old_frozen_threshold"} and relative not in THRESHOLD_STRICT_FILES:
                continue
            match = pattern.search(text)
            if match:
                line = text.count("\n", 0, match.start()) + 1
                terminology.append({"file": relative, "line": line, "issue": name})

    authority_set = set(AUTHORITY_FILES)
    authority_broken = [item for item in broken_links if item["file"] in authority_set]
    return {
        "project_root": str(project_root),
        "markdown_files": len(markdown_files),
        "broken_links_total": len(broken_links),
        "broken_links_authority": authority_broken,
        "terminology_risks_authority": terminology,
        "broken_links": broken_links,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    report = audit(args.root.resolve())
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 1 if report["broken_links_authority"] or report["terminology_risks_authority"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
