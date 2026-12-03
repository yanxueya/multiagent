"""Replace KG figures in an existing manuscript without rewriting its body.

Usage: python insert_kg_figures_into_manuscript.py source.docx output.docx
The output is staged for visual QA before replacing any source file.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Inches
from docx.text.paragraph import Paragraph


FIGURES = Path(__file__).resolve().parents[1] / "figures/kg_paper_20260929"


def by_prefix(document, prefix):
    matches = [p for p in document.paragraphs if p.text.startswith(prefix)]
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one paragraph starting with {prefix!r}, got {len(matches)}")
    return matches[0]


def previous_paragraph(document, paragraph):
    items = document.paragraphs
    index = next(i for i, candidate in enumerate(items) if candidate._p is paragraph._p)
    return items[index - 1]


def new_after(previous):
    element = OxmlElement("w:p")
    previous._p.addnext(element)
    return Paragraph(element, previous._parent)


def replace_image(paragraph, image, width):
    if not paragraph._p.xpath(".//w:drawing"):
        raise ValueError("Expected picture paragraph")
    paragraph.clear()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run().add_picture(str(image), width=Inches(width))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    doc = Document(args.source)

    # Existing figure references 4/5/6 shift once because the category-prior
    # matrix is inserted as new Figure 4. Preserve run formatting.
    mapping = {"4": "5", "5": "6", "6": "7"}
    for p in doc.paragraphs:
        for run in p.runs:
            revised = re.sub(r"图([456])", lambda m: "图" + mapping[m.group(1)], run.text)
            if revised != run.text:
                run.text = revised
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for run in p.runs:
                        revised = re.sub(r"图([456])", lambda m: "图" + mapping[m.group(1)], run.text)
                        if revised != run.text:
                            run.text = revised

    p3 = by_prefix(doc, "图3 ")
    replace_image(previous_paragraph(doc, p3), FIGURES / "fig3_kg_schema.png", 6.35)
    p3.text = "图3 三层知识图谱的模式边界。长期层保存10类人工制定的类别先验，短期层保存当前场景和实例，事件层追加检测、实际发生的VLM复核及场景变化证据。模式图不代表单个案例已发生全部事件。"

    matrix_p = new_after(p3)
    matrix_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    matrix_p.paragraph_format.keep_with_next = True
    matrix_p.add_run().add_picture(str(FIGURES / "fig4_kg_category_priors.png"), width=Inches(6.35))
    matrix_caption = new_after(matrix_p)
    matrix_caption.style = doc.styles["Caption"]
    matrix_caption.text = "图4 当前十类长期知识的类别级属性。风险、易碎性、可抓取性和默认处理边界从KG种子读取，均为人工制定先验；‘允许自动候选’不等于当前实例获准执行或真实抓取成功。"
    matrix_caption.paragraph_format.keep_together = True

    p40 = by_prefix(doc, "长期知识层以WasteCategory")
    p40.add_run(" 当前十类先验的完整取值见图4。")

    p7 = by_prefix(doc, "图7 真实RGB")
    replace_image(previous_paragraph(doc, p7), FIGURES / "fig7_e4_kg_evidence.png", 6.35)
    p7.text = "图7 E4实测单目标的RGB重观测、实例关系与事件记录。左图洋红轮廓来自保存的模型C掩膜；右图同位置目标在人工移除后消失。YOLO置信度为0.929507，直接接受类别，未调用VLM；SceneTransitionEvent记录removed，机器人执行次数为0。"
    p7.paragraph_format.keep_together = True

    expected = ["图3 ", "图4 ", "图5 ", "图6 ", "图7 "]
    for prefix in expected:
        by_prefix(doc, prefix)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(args.output)
    print(args.output)


if __name__ == "__main__":
    main()
