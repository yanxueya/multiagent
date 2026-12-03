"""Insert verified KG interface screenshots into the current paper draft."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches
from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "paper_experiments" / "figures" / "kg_live_20261008"
SOURCE = Path(r"E:\博论相关\撰写的内容\小论文0705-知识图谱+视觉感知0929_全文校核版.docx")
OUTPUT = ROOT / "paper_experiments" / "docs" / "小论文0705-知识图谱+视觉感知0929_知识图谱实景插图版.docx"


def insert_after(document, preceding, picture, caption, width_inches):
    image_paragraph = document.add_paragraph()
    image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    image_paragraph.paragraph_format.keep_with_next = True
    image_paragraph.add_run().add_picture(str(picture), width=Inches(width_inches))
    preceding._p.addnext(image_paragraph._p)

    caption_paragraph = document.add_paragraph(style="Caption")
    caption_paragraph.add_run(caption)
    caption_paragraph.paragraph_format.keep_together = True
    image_paragraph._p.addnext(caption_paragraph._p)
    return caption_paragraph


def main():
    FIGURES.mkdir(parents=True, exist_ok=True)
    cropped_ui = FIGURES / "kg_ui_e4_instance_paper.png"
    with Image.open(FIGURES / "kg_ui_e4_instance_desktop.png") as image:
        image.crop((165, 118, 1355, 840)).save(cropped_ui)
    cropped_neo4j = FIGURES / "neo4j_category_properties_paper.png"
    with Image.open(FIGURES / "neo4j_category_properties.png") as image:
        image.crop((0, 0, 650, 252)).save(cropped_neo4j)

    document = Document(SOURCE)
    figure_four_caption = next(
        p for p in document.paragraphs if p.text.startswith("图4 当前十类长期知识")
    )
    replay_paragraph = next(
        p for p in document.paragraphs if p.text.startswith("S0确定性回放覆盖五类场景")
    )
    knowledge_query_paragraph = next(
        p for p in document.paragraphs if p.text.startswith("查询与应用遵循先确认类别")
    )
    knowledge_query_paragraph.add_run(" 长期类别属性的Neo4j查询实景见补充图S1。")

    insert_after(
        document,
        figure_four_caption,
        cropped_neo4j,
        "补充图S1 Neo4j长期类别知识查询实景。查询返回10类；图中展示foam与glass节点的风险、易碎性、可抓取性先验和默认处理边界。属性为人工先验，并非当前图像测量或抓取成功率。",
        6.40,
    )
    figure_eight_lead = document.add_paragraph(
        "图8给出E4案例的系统界面，用于核对长期类别、实例状态和事件记录在同一视图中的组织。界面读取已保存的证据快照，不作为额外的模型性能证据。"
    )
    figure_eight_lead.paragraph_format.keep_with_next = True
    replay_paragraph._p.addnext(figure_eight_lead._p)
    insert_after(
        document,
        figure_eight_lead,
        cropped_ui,
        "图8 E4单目标案例的知识图谱原型界面实景。界面从已保存的证据快照读取：上部为人工移除前后的固定视角RGB图像，中部显示长期类别、目标实例和检测/场景变化事件，右侧列出YOLO置信度、识别状态、处理策略与任务状态。该目标高置信直通，vlm_consistency为not_checked，attempt_count为0；此图展示可查询、可追溯的知识状态，不代表VLM已复核或机械臂已执行。",
        6.70,
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document.save(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
