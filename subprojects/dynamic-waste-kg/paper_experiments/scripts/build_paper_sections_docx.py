from pathlib import Path
import json
import re
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.section import WD_SECTION, WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT = Path(r"C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg")
OUT = ROOT / "paper_experiments" / "docs" / "建筑废弃物_YOLO_VLM_KG_方法结果结论_修订稿_v7.docx"
FIGDIR = ROOT / "paper_experiments" / "figures" / "yolo_vlm_complete_20260917"
KGFIG = FIGDIR / "fig5_kg_architecture.png"
MODELFIG = FIGDIR / "fig6_visual_ablation_comparison.png"


def set_cell_shading(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = tcPr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tcPr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_border(cell, color="D9D9D9", size="6"):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = tcPr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = borders.find(qn(f"w:{edge}"))
        if el is None:
            el = OxmlElement(f"w:{edge}")
            borders.append(el)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), size)
        el.set(qn("w:color"), color)


def set_repeat_table_header(row):
    trPr = row._tr.get_or_add_trPr()
    tblHeader = OxmlElement("w:tblHeader")
    tblHeader.set(qn("w:val"), "true")
    trPr.append(tblHeader)


def make_kg_figure():
    W,H=2464,1386; im=Image.new("RGB",(W,H),"white"); d=ImageDraw.Draw(im)
    font_path=r"C:\Windows\Fonts\msyh.ttc"; bold_path=r"C:\Windows\Fonts\msyhbd.ttc"
    f=ImageFont.truetype(font_path,30); fb=ImageFont.truetype(bold_path,36); ft=ImageFont.truetype(bold_path,44); fl=ImageFont.truetype(font_path,25)
    d.text((W//2,45),"选择性感知与动态知识图谱的职责边界",font=ft,fill="#172B3A",anchor="ma")
    def box(x,y,w,h,title,lines,color):
        d.rounded_rectangle((x,y,x+w,y+h),radius=24,fill=color,outline="#35536B",width=4)
        d.text((x+w//2,y+34),title,font=fb,fill="#172B3A",anchor="ma")
        yy=y+88
        for s in lines: d.text((x+28,yy),s,font=f,fill="#263B47"); yy+=48
    def arr(x1,y1,x2,y2,label=""):
        d.line((x1,y1,x2,y2),fill="#4F6473",width=5)
        import math
        a=math.atan2(y2-y1,x2-x1); L=20
        pts=[(x2,y2),(x2-L*math.cos(a-.55),y2-L*math.sin(a-.55)),(x2-L*math.cos(a+.55),y2-L*math.sin(a+.55))]
        d.polygon(pts,fill="#4F6473")
        if label: d.text(((x1+x2)//2,(y1+y2)//2-28),label,font=fl,fill="#344955",anchor="mm")
    box(60,250,440,330,"视觉感知",["YOLO11-seg候选","类别与置信度","边界框与实例掩膜"],"#EAF2F8")
    box(620,250,470,330,"选择性语义复核",["三阈值路由","双图Qwen复核","只确认 不自动改类"],"#E8F5E9")
    box(1210,210,500,410,"短期状态层",["Scene / ObjectInstance","UnknownSample / Cluster","候选与确认关系","当前证据和复核状态"],"#FFF3E0")
    box(1840,210,510,410,"长期知识层",["10类 WasteCategory","风险与可抓取先验","默认处置策略","视觉参考与冲突边界"],"#F3E5F5")
    box(635,820,1110,420,"追加式事件层",["DetectionEvent  VLMReviewEvent  DepthUpdateEvent","HumanReviewEvent  PlanningEvent  ExecutionEvent","KnowledgeEvolutionEvent","记录输入 输出 时间 来源和状态变更 支持审计与回放"],"#F4F6F7")
    box(1880,860,430,320,"下游接口",["结构化 VisionPacket","多智能体决策","后续 ROS2 执行"],"#FDEDEC")
    arr(500,415,620,415,"候选"); arr(1090,415,1210,415,"复核结果"); arr(1710,415,1840,415,"查询")
    arr(1460,620,1250,820,"记录"); arr(2090,620,1590,820,"变更留痕"); arr(1745,1030,1880,1030,"结构化状态")
    im.save(KGFIG)


def make_model_comparison_figure():
    """Audited visual ablation using only cases with reliable YOLO recognition."""
    font_path=r"C:\Windows\Fonts\arial.ttf"; bold_path=r"C:\Windows\Fonts\arialbd.ttf"
    fb=ImageFont.truetype(bold_path,74)
    fs=ImageFont.truetype(font_path,48); tiny=ImageFont.truetype(bold_path,34); foot=ImageFont.truetype(font_path,34)
    cases=[
        ("S07", "paperboard", "hard plastic", "paperboard"),
        ("S08", "soft plastic", "soft plastic", "soft plastic"),
    ]
    rows=["YOLO11-seg","Direct Qwen VLM","YOLO + Qwen verifier"]
    cell_w,cell_h=2100,1260; left,top,gap_x,gap_y=920,190,110,75
    W=left+2*cell_w+gap_x+100; H=top+3*cell_h+2*gap_y+150
    out=Image.new("RGB",(W,H),"white"); d=ImageDraw.Draw(out)
    audit=json.loads((FIGDIR/"instance_audit"/"instance_audit.json").read_text(encoding="utf-8"))
    audit_summary={x["case_id"]:x for x in audit["summaries"]}
    manifest=json.loads((ROOT/"artifacts"/"clear_semantic_probe10_v2_20260911"/"selection_manifest.json").read_text(encoding="utf-8"))
    for j,(cid,gt,_,_) in enumerate(cases):
        x=left+j*(cell_w+gap_x); d.text((x+cell_w//2,58),f"{cid}   audited target: {gt}",font=fb,fill="#111111",anchor="ma")
    colors=["#E67E22","#3498DB","#9B59B6","#2E8B57","#E74C3C","#16A085"]
    def vlm_objects(cid):
        data=json.loads((ROOT/"artifacts"/"direct_vlm10_diagnostic_1000"/f"{cid}.json").read_text(encoding="utf-8"))
        if "result" in data:
            return data["result"].get("objects",[])
        content=data.get("raw",{}).get("choices",[{}])[0].get("message",{}).get("content","")
        content=re.sub(r"^```(?:json)?\s*|\s*```$","",content.strip(),flags=re.I|re.S)
        try:
            return json.loads(content).get("objects",[])
        except Exception:
            return []
    def direct_boxes(cid,base):
        objs=vlm_objects(cid); dd=ImageDraw.Draw(base); w,h=base.size
        for k,obj in enumerate(objs):
            b=obj.get("bbox",obj.get("bbox_2d",[]))
            if len(b)!=4: continue
            denom=1000.0 if max(map(abs,b))>2 else 1.0
            x1,y1,x2,y2=[float(v)/denom for v in b]
            x1=max(0,min(w-1,int(x1*w))); x2=max(0,min(w-1,int(x2*w))); y1=max(0,min(h-1,int(y1*h))); y2=max(0,min(h-1,int(y2*h)))
            if x2<=x1 or y2<=y1: continue
            c=colors[k%len(colors)]; dd.rectangle((x1,y1,x2,y2),outline=c,width=max(4,w//350))
            label=str(obj.get("class_name",obj.get("label","unknown"))).replace("_"," "); box=dd.textbbox((0,0),label,font=tiny); tw=box[2]-box[0]+16; th=box[3]-box[1]+12
            ly=max(0,y1-th); dd.rectangle((x1,ly,min(w,x1+tw),ly+th),fill=c); dd.text((x1+8,ly+3),label,font=tiny,fill="white")
        return base,len(objs)
    def fit_panel(im):
        ah=cell_h-110; scale=min(cell_w/im.width,ah/im.height); im=im.resize((max(1,int(im.width*scale)),max(1,int(im.height*scale))),Image.Resampling.LANCZOS)
        panel=Image.new("RGB",(cell_w,ah),"#171717"); panel.paste(im,((cell_w-im.width)//2,(ah-im.height)//2)); return panel
    for i,row in enumerate(rows):
        y=top+i*(cell_h+gap_y); d.text((24,y+cell_h//2),row,font=fb,fill="#111111",anchor="lm")
        for j,(cid,gt,yolo,qwen) in enumerate(cases):
            x=left+j*(cell_w+gap_x); summary=audit_summary[cid]
            if row=="Direct Qwen VLM":
                src=next(Path(v["image_path"]) for v in manifest["items"] if v["id"]==cid); im=Image.open(src).convert("RGB")
                im,n=direct_boxes(cid,im); panel=fit_panel(im)
                label=(f"{n} boxes; no instance masks" if cid=="S07" else f"{n} raw boxes; invalid schema; no masks")
                fill="#6C5B7B"
            else:
                src=FIGDIR/"instance_audit"/f"{cid}_yolo_labeled.png"; im=Image.open(src).convert("RGB")
                panel=fit_panel(im)
                n=summary["prediction_count"]
                if row=="YOLO11-seg":
                    label=(f"{summary['matched_count']}/{summary['gt_count']} GT localized; "
                           f"{summary['class_correct_matched']}/{summary['matched_count']} matched classes correct")
                    fill="#345B73"
                else:
                    decision="accept" if qwen==yolo else "review required"
                    label=f"{n} masks retained; audited target Qwen: {qwen} | {decision}"
                    fill="#C47A24" if decision=="review required" else "#2E8B57"
            out.paste(panel,(x,y)); d.rectangle((x,y+cell_h-110,x+cell_w,y+cell_h),fill=fill); d.text((x+24,y+cell_h-55),label,font=fs,fill="white",anchor="lm")
            d.rectangle((x,y,x+cell_w,y+cell_h),outline="#D5D5D5",width=6)
    d.text((left,H-42),"Every YOLO mask has a direct class label. Display conf = 0.25; * marks the audited target. Qwen flags semantic conflicts without changing YOLO geometry.",font=foot,fill="#333333",anchor="la")
    out.save(MODELFIG,dpi=(600,600),compress_level=2)


def setup(doc):
    sec=doc.sections[0]; sec.orientation=WD_ORIENT.PORTRAIT; sec.page_width=Cm(21.0); sec.page_height=Cm(29.7)
    sec.top_margin=Cm(2.2); sec.bottom_margin=Cm(2.0); sec.left_margin=Cm(2.5); sec.right_margin=Cm(2.3)
    styles=doc.styles
    for sname, size, bold in [("Normal",10.5,False),("Title",18,True),("Heading 1",15,True),("Heading 2",13,True),("Heading 3",11.5,True)]:
        st=styles[sname]; st.font.name="Times New Roman"; st.font.size=Pt(size); st.font.bold=bold; st.font.color.rgb=RGBColor(0,0,0)
        st._element.rPr.rFonts.set(qn("w:eastAsia"),"宋体" if sname=="Normal" else "黑体")
    styles["Normal"].paragraph_format.line_spacing=1.35; styles["Normal"].paragraph_format.space_after=Pt(4)
    styles["Normal"].paragraph_format.first_line_indent=Cm(.74)
    for s in ("Heading 1","Heading 2","Heading 3"):
        styles[s].paragraph_format.space_before=Pt(10); styles[s].paragraph_format.space_after=Pt(5); styles[s].paragraph_format.keep_with_next=True
    footer=sec.footer.paragraphs[0]; footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
    fld=OxmlElement("w:fldSimple"); fld.set(qn("w:instr"),"PAGE"); footer._p.append(fld)


def para(doc,text="",boldlead=None,align=None,first=True):
    p=doc.add_paragraph();
    if boldlead and text.startswith(boldlead):
        p.add_run(boldlead).bold=True; p.add_run(text[len(boldlead):])
    else: p.add_run(text)
    if align is not None: p.alignment=align
    if not first: p.paragraph_format.first_line_indent=Cm(0)
    return p


def equation(doc,text):
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.first_line_indent=Cm(0)
    r=p.add_run(text); r.italic=True; r.font.name="Cambria Math"; r.font.size=Pt(11)
    return p


def table(doc, headers, rows, widths=None, fontsize=8.5):
    t=doc.add_table(rows=1, cols=len(headers)); t.alignment=WD_TABLE_ALIGNMENT.CENTER; t.autofit=False
    set_repeat_table_header(t.rows[0])
    for j,h in enumerate(headers):
        c=t.rows[0].cells[j]; c.text=str(h); set_cell_shading(c,"345B73"); set_cell_border(c)
        for r in c.paragraphs[0].runs: r.font.color.rgb=RGBColor(255,255,255); r.font.bold=True; r.font.size=Pt(fontsize)
        c.paragraphs[0].alignment=WD_ALIGN_PARAGRAPH.CENTER; c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for i,row in enumerate(rows):
        cells=t.add_row().cells
        for j,v in enumerate(row):
            c=cells[j]; c.text=str(v); set_cell_border(c); c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if i%2: set_cell_shading(c,"F3F7FA")
            c.paragraphs[0].alignment=WD_ALIGN_PARAGRAPH.LEFT if len(str(v))>18 else WD_ALIGN_PARAGRAPH.CENTER
            c.paragraphs[0].paragraph_format.first_line_indent=Cm(0)
            for rr in c.paragraphs[0].runs: rr.font.size=Pt(fontsize)
    if widths:
        for row in t.rows:
            for j,w in enumerate(widths): row.cells[j].width=Cm(w)
    doc.add_paragraph().paragraph_format.space_after=Pt(1)
    return t


def caption(doc,text):
    p=doc.add_paragraph(text); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.first_line_indent=Cm(0); p.paragraph_format.keep_with_next=False
    for r in p.runs: r.font.size=Pt(9); r.font.bold=True


def add_figure(doc,path,cap,width=15.3):
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.first_line_indent=Cm(0); p.paragraph_format.keep_with_next=True
    p.add_run().add_picture(str(path),width=Cm(width)); caption(doc,cap)


def add_landscape_figure_page(doc,path,cap):
    sec=doc.add_section(WD_SECTION.NEW_PAGE)
    sec.orientation=WD_ORIENT.LANDSCAPE; sec.page_width=Cm(29.7); sec.page_height=Cm(21.0)
    sec.top_margin=Cm(0.5); sec.bottom_margin=Cm(0.5); sec.left_margin=Cm(1.1); sec.right_margin=Cm(1.1)
    # Keep the high-resolution qualitative figure and its caption on one page.
    add_figure(doc,path,cap,width=22.0)
    sec=doc.add_section(WD_SECTION.NEW_PAGE)
    sec.orientation=WD_ORIENT.PORTRAIT; sec.page_width=Cm(21.0); sec.page_height=Cm(29.7)
    sec.top_margin=Cm(2.2); sec.bottom_margin=Cm(2.0); sec.left_margin=Cm(2.5); sec.right_margin=Cm(2.3)


def main():
    OUT.parent.mkdir(parents=True,exist_ok=True); make_kg_figure(); make_model_comparison_figure(); doc=Document(); setup(doc)
    p=doc.add_paragraph(style="Title"); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.add_run("建筑废弃物实例分割与选择性视觉语言模型复核\n动态知识图谱方法")
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER; p.paragraph_format.first_line_indent=Cm(0)
    r=p.add_run("方法论 结果与结论整编稿"); r.bold=True; r.font.size=Pt(12)
    para(doc,"本文围绕受控二维建筑废弃物感知构建可审计的YOLO-VLM-KG流程。核心思路是由YOLO11-seg负责候选发现、实例分割和初始类别判断，由视觉语言模型（VLM）仅对满足路由条件的候选进行语义确认，动态知识图谱（KG）保存长期类别知识、短期对象状态和追加式事件记录。实验表明，混合域训练能够在公开域与实验室域之间取得较稳定的平衡；VLM可从中置信候选中筛选高可靠子集，但不能替代YOLO的候选发现、几何定位或掩膜质量控制。")
    para(doc,"本文仅报告已完成的二维实例分割、语义复核和知识状态原型验证。RGB-D几何对齐、真实机械臂抓取、ROS2闭环执行及施工现场长期运行不属于当前证据范围。",boldlead="本文仅报告")

    doc.add_heading("1 方法论",level=1)
    doc.add_heading("1.1 研究任务与系统边界",level=2)
    para(doc,"研究任务是在建筑废弃物图像中尽可能完整地发现可操作实例，生成类别、边界框和实例掩膜，并在YOLO语义不确定时进行受约束的VLM复核。系统输出不是机械臂自由文本指令，而是可追溯的对象状态，为后续抓取资格判断、行动规划和ROS2执行接口提供输入。")
    equation(doc,"D_i = {B_i, M_i, c_i, C_i}")
    para(doc,"其中，B_i为第i个候选的边界框，M_i为实例掩膜，c_i为YOLO Top-1类别，C_i∈[0,1]为检测置信度。YOLO在本研究中承担候选生成器、实例分割器和初始类别假设生成器三项职责。VLM不重新扫描整幅图像，也不生成掩膜。")

    doc.add_heading("1.2 数据来源 类别体系与划分",level=2)
    para(doc,"研究数据由三个公开来源和一个实验室来源构成。统一目标体系包含11个明确视觉类别：concrete、brick、tile、wood、gypsum_board、foam、metal、soft_plastic、hard_plastic、paperboard和glass。unknown不是YOLO训练类别，而是复核冲突、人工未知或类别集外对象形成的系统状态。公开数据用于模型A训练及公开域评价；实验室数据独立划分后用于模型B适配，并与公开回放数据共同构成模型C的混合微调集。")
    table(doc,["来源","本研究图像","原始或本地来源类别","统一后类别","标注与限制"],[
        ["CODD","2,660","concrete、brick、tile、wood、gypsum board、foam、pipes","concrete、brick、tile、wood、gypsum_board、foam、hard_plastic","XML多边形转YOLO分割；pipes映射为hard_plastic；缺少polygon时转换代码允许矩形回退"],
        ["Instance Segmentation","2,501","aggregate、cardboard、hard plastic、metal、soft plastic、timber","concrete、paperboard、hard_plastic、metal、soft_plastic、wood","本地Roboflow COCO实例分割导出；aggregate是骨料集合，映射后concrete具有混凝土 骨料合并语义"],
        ["Glass Debris","248","Glass、Not Glass","glass","仅保留Glass并映射为class 10；Not Glass不构成研究实体，全部过滤"],
        ["实验室数据","239","按统一类别人工标注","除gypsum_board外的10类","YOLO polygon；674个实例；无石膏板实物"]],[2.0,1.5,4.0,4.0,4.7],7.3)
    para(doc,"按当前发布标签逐行统计，CODD含15,203个实例，覆盖7个统一类别；Instance Segmentation含110,530个实例，覆盖6类；Glass Debris含1,887个glass实例；实验室数据含674个实例，覆盖10类。来源间类别不是完全重合：brick、tile、foam和gypsum_board主要由CODD补充，metal、soft_plastic和paperboard主要由Instance Segmentation补充，glass由Glass Debris补充，实验室数据提供目标工作域的10类外观。")
    table(doc,["来源","混凝土","砖","瓷砖","木材","石膏板","泡沫","金属","软塑料","硬塑料","纸板","玻璃"],[
        ["CODD","3,411","2,089","2,061","2,055","1,777","1,332","0","0","2,478","0","0"],
        ["Instance Seg.","44,682","0","0","11,218","0","0","23,168","5,496","20,107","5,859","0"],
        ["Glass Debris","0","0","0","0","0","0","0","0","0","0","1,887"],
        ["实验室","65","94","74","92","0","61","55","40","65","79","49"]],[1.8,1.3,1.2,1.1,1.2,1.2,1.1,1.3,1.3,1.3,1.5,1.1],6.5)
    para(doc,"类别映射在合并前完成。名称先统一为小写下划线形式，再执行aggregate、stone、concrete或brick→mineral_aggregate，cardboard→paperboard、timber→wood、pipe或pipes→hard_plastic、gypsum→gypsum_board等显式映射。没有明确语义对应的类别不强行并入10类；Glass Debris中的Not Glass直接过滤。所有保留实例最终写为同一YOLO segmentation类别编号0至9。这里的映射是工程标签协调，不等于证明来源间材料本体完全相同，尤其是矿物骨料合并和pipes→hard_plastic需作为标签语义限制披露。")
    para(doc,"合并时为文件增加codd、instseg和glassdebris来源前缀，保存逐图来源、原划分和SHA-256。公开集优先保留原train/val/test归属；发现跨划分同源编号或重复图像时按test、val、train的优先级保留一个版本，并排除2幅需复核图、1幅完全重复图、94幅跨划分编号冲突图和8幅同像素异标签图。随后完成图像解码、标签配对、类别范围、归一化坐标、多边形点数与面积检查，形成3,756/822/831的公开train/val/test，共5,409幅图像。")
    table(doc,["数据域","训练","验证","测试","合计","实例数"],[
        ["公开三来源","3,756","822","831","5,409","127,583 有效去重口径"],
        ["实验室","167","36","36","239","674"]],[3.2,2.1,2.1,2.1,2.1,5.2])
    para(doc,"实验室239幅图像通过感知哈希和缩略图差异形成155个近似组，再按组搜索接近70/15/15且三集合均覆盖10个实际类别的划分，避免近重复图跨集合。模型C没有把全部公开集与实验室集直接混在一起：训练条目由501幅公开训练图和167幅实验室训练图构成，实验室图每幅重复引用3次，得到1,002个每轮采样条目；公开和实验室验证集各36幅。重复引用改变采样频率，不增加独立图片数量。")
    para(doc,"公开数据仍含连续帧、同一物体重复出现、边缘小目标、漏标和不规则掩膜等风险，且没有完整的物体身份或拍摄会话元数据。因此，公开完整集指标表示当前发布标签下的系统行为；涉及VLM语义复核的候选级结果必须另报告人工审核资格、覆盖率和标注限制，不能把经过筛选的可辨认实例代替总体性能。")

    doc.add_heading("1.3 YOLO训练阶段与模型选择",level=2)
    para(doc,"模型演进分为三个阶段。模型A在清理后的公开数据上训练100轮，建立公开域实例分割基线。模型B从A的权重出发，以实验室训练集进行监督微调，用于检验同一实验环境内的适配上限。模型C在公开数据回放与实验室数据混合条件下训练，以减轻B对公开域知识的遗忘。输入分辨率固定为640，后续阈值和VLM实验均绑定模型C、固定预处理、NMS IoU 0.7及候选数量上限。")
    table(doc,["模型","训练策略","研究作用"],[
        ["A","公开数据训练100轮","公开域基线与直接跨域评价"],
        ["B","A权重加实验室数据微调","实验室域适配与遗忘诊断"],
        ["C","公开数据回放加实验室混合微调","稳定前端与跨域折中"]],[2,6.2,8.3])
    para(doc,"模型选择只保留能够回答研究问题的A、B、C主线。后续选择性VLM实验统一冻结模型C，使语义复核结果不会与前端权重变化混杂。")
    add_figure(doc,FIGDIR/"fig1_model_progression.png","图1  A B C模型的实验室适配与公开域保持能力")

    doc.add_heading("1.4 三阈值选择性复核路由",level=2)
    para(doc,"三阈值分别解决三个不同问题。候选阈值T_p回答是否保留该预测；语义复核下界T_r回答该候选是否已具备送入VLM并允许自动确认的最低条件；直接接受阈值T_a回答YOLO证据是否足以跳过VLM。设T_p<T_r<T_a。C_i<T_p的预测不进入后续对象状态；T_p≤C_i<T_r的候选仍被保存，但只能进入review_required；T_r≤C_i<T_a的候选调用Qwen；C_i≥T_a的候选直接接受YOLO类别。")
    equation(doc,"route(C_i) = discard, if C_i<T_p; review, if T_p≤C_i<T_r; VLM, if T_r≤C_i<T_a; accept, if C_i≥T_a")
    para(doc,"阈值只使用公开验证集确定。首先把模型C的候选缓存阈值降到0.01，以类别无关的一对一几何匹配统计每个候选阈值下的保留数和GT候选召回。令R_p(t)为阈值t下至少被一个候选匹配的GT比例，开发规则选择在相对0.01损失不超过0.2个百分点时能够删除最多低分候选的最高扫描阈值：")
    equation(doc,"T_p = max{t : R_p(t) ≥ R_p(0.01) - 0.002} = 0.10")
    table(doc,["候选阈值t","保留候选","匹配GT","GT候选召回","相对0.01损失"],[
        ["0.01","3,439","2,234","97.683%","0"],
        ["0.05","3,137","2,232","97.595%","0.088 pp"],
        ["0.10","3,043","2,231","97.551%","0.131 pp"],
        ["0.15","3,010","2,229","97.464%","0.219 pp"],
        ["0.20","2,974","2,224","97.245%","0.438 pp"],
        ["0.25","2,940","2,218","96.983%","0.700 pp"],
        ["0.30","2,910","2,214","96.808%","0.875 pp"]],[3,3,2.8,3.2,3.2],8)
    para(doc,"T_r没有与T_p相同的尖锐拐点，因此不把它描述为自动寻优结果。0.10≤C<0.15包含33个候选但只增加2个匹配GT，定位有效率约6.1%；0.15≤C<0.20包含36个候选，只增加5个匹配GT，定位有效率约13.9%。这些候选的主要问题是定位和视觉充分性，而非类别语义。因而T_r=0.20被定义为工程边界：0.10至0.20保留供人工或后续质量门控处理，0.20以上才允许Qwen参与自动确认。验证集0.20≤C<0.80共有262个候选，均获得Qwen缓存并完成人工审核。")
    para(doc,"T_a依据有效定位候选中的条件类别准确率确定。提高阈值会提高直接接受可靠性，但也会减少可直接接受的有效实例。0.80之后准确率增益明显变小：从0.80提高到0.85只增加0.087个百分点，却减少31个有效定位候选；升到0.90只再增加0.020个百分点，却再减少127个。因此取收益递减工作点T_a=0.80。")
    table(doc,["直接接受阈值t","有效定位候选","类别正确","条件类别准确率","相对上一点变化"],[
        ["0.60","2,167","2,143","98.892%","—"],
        ["0.70","2,157","2,137","99.073%","+0.181 pp"],
        ["0.75","2,144","2,128","99.254%","+0.181 pp"],
        ["0.80","2,125","2,113","99.435%","+0.181 pp"],
        ["0.85","2,094","2,084","99.522%","+0.087 pp"],
        ["0.90","1,967","1,958","99.542%","+0.020 pp"],
        ["0.95","1,073","1,068","99.534%","-0.008 pp"]],[3.1,3.4,2.8,3.4,3.4],8)
    para(doc,"最终开发期工作点为T_p=0.10、T_r=0.20、T_a=0.80。图2把两条扫描曲线与四段路由同时展示；表中给出曲线原始数据，避免仅凭图形主观判断。三个阈值并非同一目标函数产生的唯一全局最优值：T_p受候选召回约束，T_r受定位质量和复核资格约束，T_a受直接接受可靠性与覆盖数量约束。阈值与模型C、640输入、固定预处理、NMS IoU 0.7和当前验证集绑定，独立测试前必须冻结配置，不能依据测试结果再次调整。")
    add_figure(doc,FIGDIR/"fig4_threshold_selection.png","图2  验证集三阈值选择依据及覆盖 精度与召回之间的关系")

    doc.add_heading("1.5 双图VLM语义复核",level=2)
    para(doc,"复核模型固定为Qwen3.8-max。每个候选同时输入两幅图：第一幅为带洋红色目标轮廓的完整场景，用于明确待复核实例及其上下文；第二幅为以掩膜或边界框为中心向外扩展约30%的无标记裁剪，用于提高目标像素占比并保留邻近边缘。精简运行版V3提示词不提供YOLO预测类别和置信度，只提供固定10类全集，从而使VLM形成相对独立的语义判断。")
    para(doc,"VLM返回Top-1、Top-2、decision以及正反可见证据，不输出未经校准的数值置信度。其输出定义为：")
    equation(doc,"V_i = {ĉ_i^V, ĉ_i,2^V, d_i, E_i^+, E_i^-},  d_i∈{supported, ambiguous, unknown}")
    equation(doc,"v_i = 1(d_i=supported and ĉ_i^V=c_i)")
    para(doc,"最终采用保守确认规则：只有d_i=supported且VLM Top-1与YOLO类别一致时，候选才被自动确认；VLM与YOLO不一致、证据不足或输出unknown时均进入review_required。VLM提出的新类别不直接覆盖YOLO。这一设计将VLM的价值限定为语义冲突检查和高可靠候选确认，避免语言模型在目标定位错误、多物体混入或裁剪不完整时放大误差。")

    doc.add_heading("1.6 冻结提示词及其设计依据",level=2)
    para(doc,"System Prompt如下：",first=False)
    prompt1=("You are a construction-waste visual verifier. Classify only the magenta-marked target. Image 1 shows its location in the whole scene; Image 2 is an expanded unmarked crop of the same target. Use visible target evidence, not nearby objects. Select one of the supplied categories or unknown. Descriptions are possible appearances and include explicit decision boundaries. Do not infer invisible composition, density, stiffness, or mechanical properties. If the diagnostic evidence required by a description is not visible and alternatives remain plausible, return ambiguous rather than forcing a class. Return JSON only with exactly: top_1_class, top_2_class, decision, evidence_for_top_1, evidence_against_top_1. decision is supported, ambiguous, or unknown. Do not output confidence. Evidence lists contain at most three short visible observations.")
    p=para(doc,prompt1,first=False); p.paragraph_format.left_indent=Cm(.7); p.paragraph_format.right_indent=Cm(.7); p.paragraph_format.first_line_indent=Cm(0)
    para(doc,"User Prompt使用同一目标双图，并附固定类别视觉参考：混凝土强调断裂水泥质基体和可见骨料；砖强调较均一的细粒砌体与角状残边；瓷砖强调薄而平的片状形态、光滑面及锐利断边；木材强调方向性纹理、纤维、劈裂或板材形态；石膏板仅在可见浅色芯层、粉化断面或纸面芯层结构时支持；泡沫强调孔隙或珠粒；金属强调薄板折痕、制造边缘、集中反射、涂层或锈蚀；软塑料强调薄膜、袋、包装及褶皱叠层；硬塑料强调保持形状的实体、容器、碎片、管材和导管；纸板强调纸纤维、层状边缘、瓦楞、印刷、折痕或撕裂边；玻璃强调背景透射、集中反光与锐利断裂边。")
    para(doc,"提示词采用短而受限的设计。固定类别集抑制开放式发散；supported/ambiguous/unknown允许模型弃权；不输出自报置信度避免与YOLO概率直接混合；证据最多三条且必须可见，使复核结果可审计。颜色、背景、推测密度、推测刚度和不可见内部成分不作为强证据，以减少光照、污染和场景捷径的影响。")

    doc.add_heading("1.7 动态知识图谱结构与职责",level=2)
    para(doc,"KG不直接计算分类结果，也不把类别改善全部归因于图数据库。Python程序负责阈值路由、VLM结果校验和状态转换；KG负责保存领域知识、对象状态和证据溯源。其结构分为长期知识层、短期状态层和追加式事件层。")
    para(doc,"长期知识层以WasteCategory表示11个明确类别，保存category_name、risk_level、fragility、graspability_prior、vlm_review_policy、default_handling_policy以及轻量视觉参考和冲突边界。这些字段服务于后续风险过滤和机械臂任务约束，不能把不可见机械属性重复塞入VLM提示词。短期状态层以Scene、ObjectInstance、UnknownSample和UnknownCluster表示当前场景、实例及未知状态。ObjectInstance不把类别冗余固化为节点属性，而通过CANDIDATE_OF和CONFIRMED_AS关系表达候选类别与确认类别。unknown不建立为第12个WasteCategory。")
    para(doc,"事件层采用追加式记录，包含DetectionEvent、VLMReviewEvent、DepthUpdateEvent、HumanReviewEvent、PlanningEvent、ExecutionEvent和KnowledgeEvolutionEvent。每次模型推理、人工复核、知识演化和后续执行都保留来源、输入、输出、时间和关联对象，从而支持审计、回放与责任追踪。当前已验证的是知识状态原型和接口逻辑，尚未据此宣称真实机械臂闭环成功。")
    add_figure(doc,KGFIG,"图3  选择性感知与动态知识图谱的三层结构 职责边界和下游接口")

    doc.add_heading("1.8 评价指标",level=2)
    para(doc,"评价分为分割层、选择性语义层和端到端层。YOLO实例分割使用Box Precision、Box Recall、Box mAP50、Box mAP50-95及对应的Mask指标。Mask Precision表示预测掩膜中满足类别与IoU匹配条件的比例；Mask Recall表示GT实例中被正确掩膜检出的比例；Mask mAP50-95在IoU 0.50至0.95上平均，更严格地反映边界质量。VLM不生成掩膜，因此不能把类别复核收益写成Mask质量提升。")
    equation(doc,"Precision = TP/(TP+FP),  Recall = TP/(TP+FN)")
    para(doc,"选择性语义层同时报告候选级类别准确率、自动接受精度P_accept和覆盖率Coverage。只报告P_accept会鼓励系统把更多样本拒绝给人工，从而得到虚高精度。为此增加一个无需人为权重的派生指标——有效自动覆盖率Effective Automatic Coverage，记为EAC。它表示全部合格候选中既被自动接受又分类正确的比例，并恒等于自动接受精度与覆盖率的乘积。")
    equation(doc,"P_accept = N_correct,accepted/N_accepted,  Coverage = N_accepted/N_eligible")
    equation(doc,"EAC = N_correct,accepted/N_eligible = P_accept × Coverage")
    para(doc,"为衡量VLM是否真的把YOLO错误送入复核，再报告错误捕获率Error Capture Rate：被路由到review_required的YOLO错类数占全部YOLO错类数的比例。该指标不奖励盲目改类，而是评价选择性复核作为安全门控的能力。")
    equation(doc,"ECR = N_wrong,review/N_wrong,YOLO")
    para(doc,"端到端层采用类别无关的一对一几何匹配建立候选与GT对应，再同时要求最终类别正确。正确GT召回表示全部合格GT中被正确定位且最终类别正确的比例；候选接受精度表示自动输出中正确实例的比例。端到端比较必须使用相同候选缓存和相同输出数量，或明确报告不同路由造成的输出差异。EAC和ECR是透明计数比率，不包含人为权重，也不替代标准Mask mAP。")

    doc.add_heading("2 Results and Discussion",level=1)
    doc.add_heading("2.1 公开域基线与实验室域迁移",level=2)
    para(doc,"模型A在公开测试集上取得Mask Precision 94.803%、Mask Recall 91.962%、Mask mAP50 95.744%和Mask mAP50-95 76.785%，说明公开测试分布内的分割性能较高。然而，A直接迁移到实验室测试集时Mask mAP50-95降至38.353%，表明背景、拍摄距离、物体外观和堆叠方式的变化造成显著域差异。")
    para(doc,"模型B经实验室数据微调后，实验室Mask Precision达到95.810%、Mask Recall达到96.189%、Mask mAP50-95达到90.054%；但在历史公开VLM图像子集上，Mask mAP50-95从A的64.93%降至29.17%，体现明显的灾难性遗忘。模型C通过公开数据回放与实验室混合微调，将公开测试集Mask mAP50-95保持在76.17%，实验室测试集为89.62%，历史VLM子集为63.26%。因此，C虽然没有在单一域上超过B，却形成更适合作为后续选择性复核前端的跨域折中。")
    table(doc,["模型/数据域","Mask Precision","Mask Recall","Mask mAP50","Mask mAP50-95"],[
        ["A 公开测试","94.803%","91.962%","95.744%","76.785%"],
        ["A 实验室测试","—","—","—","38.353%"],
        ["B 实验室测试","95.810%","96.189%","—","90.054%"],
        ["C 公开测试","—","—","—","76.17%"],
        ["C 实验室测试","—","—","—","89.62%"],
        ["C 历史VLM子集","—","—","—","63.26%"]],[3.8,3,3,3,3.2])

    doc.add_heading("2.2 固定视觉前端的确定",level=2)
    para(doc,"后续实验统一采用模型C，并冻结权重、640输入、NMS IoU 0.7和候选数量上限。正文不把未形成稳定收益的探索性结构作为方法贡献或正式消融；相关代码和运行记录仅作为项目研究档案保留。这样，2.3至2.5的差异只来自VLM模型、路由阈值和采用规则，而不是YOLO前端同时发生变化。")

    doc.add_heading("2.3 VLM独立识别与模型选择",level=2)
    para(doc,"整图VLM基线来自早期保留的18幅公开图像，其中17幅具有可读取标签，1幅无标签图不进入指标；17幅图按当时已有VLM缓存保留，并非从831幅公开测试图中随机或分层抽取。当前标签共记录532个实例。旧缓存采用整图输入、矩形框输出和历史贪心匹配，GLM与Qwen正确实例占现有GT的比例分别为2.63%和3.57%。这组结果只能说明整图VLM在密集实例定位和分割方面存在明显不足，不能作为精确的总体性能估计。")
    para(doc,"17幅图像不足以支撑最终统计结论，关键原因不是532这个实例数本身，而是实例在图像和连续帧内聚集、场景来源不均衡、选择过程不是概率抽样，并且人工检查已发现现有GT可能漏掉可见对象。漏标会把正确预测误计为额外候选，也会改变召回分母。因而本稿不再把2.63%和3.57%绘入主消融图，只把整图VLM保留为历史可行性基线和定性对照。")
    para(doc,"如果论文需要给出独立VLM检测器的正式定量结论，不必重标全部5,409幅公开图像，但必须建立版本化gold subset：从未用于提示词和模型选择的图像中按来源、类别和拍摄序列分层抽取独立场景，对每幅图执行全实例补标、类别复核和mask完整性复核。建议至少审核60至100幅相互独立图像，并以图像或序列为重采样单位报告置信区间。当前17幅图可以补标后用于开发诊断，但因为已经参与历史比较，不应再充当最终冻结测试集。")
    para(doc,"VLM模型选择使用另一组候选级开发实验。先从100个中置信候选中得到76个定位有效、单目标、视觉充分且类别明确的项目，再按序列、人工类别和粗空间位置代理压缩为65个代表项，以降低连续帧重复。相同双图输入和提示词下，YOLO为41/65；GLM直接替换后为34/65，纠正9项但误伤16项；Qwen直接替换后为49/65，纠正11项、误伤3项。该开发结果用于选择Qwen，不作为最终总体准确率。")
    table(doc,["方法","正确数","正确率","纠正YOLO错误","误伤YOLO正确","净变化"],[
        ["纯YOLO","41/65","63.1%","—","—","—"],
        ["GLM直接替换","34/65","52.3%","9","16","-7"],
        ["Qwen直接替换","49/65","75.4%","11","3","+8"]],[3.2,2.3,2.3,3.1,3.1,2.2],8)
    para(doc,"Qwen在该开发集上优于GLM，但自动替换仍改变原始类别并存在误伤，因此最终方法固定为Qwen只确认YOLO：同类且supported才自动接受，不同类、ambiguous或unknown全部转入review_required。图4改用全部262个中置信候选的人工审核结果及完整验证集同输出量结果，避免让17幅旧图的标签缺陷主导结论。")
    add_figure(doc,FIGDIR/"fig3_vlm_ablation.png","图4  人工审核候选上的Qwen语义复核与完整验证集端到端收益")
    para(doc,"为避免用YOLO本身分类较差的图像夸大VLM作用，主效果图先按当前数据集标签执行类别无关的一对一Mask IoU匹配（IoU≥0.50），再核对匹配实例类别。S01和S03的匹配后类别准确率仅为57.1%和62.5%，因而不作为主图。图5选用S07和S08：S07展示总体分类较好时的单个语义冲突，S08作为一致性对照。这里的GT只是当前数据集参考标签，不等同于经全场景补标的gold truth；未标出的可见对象不得据此判定为YOLO假阳性。")
    table(doc,["案例","GT实例","YOLO候选","Mask匹配","匹配类别正确","匹配类别准确率","图中作用"],[
        ["S07","50","57","47","46","97.9%","单个语义冲突"],
        ["S08","58","61","51","51","100.0%","一致性对照"]],[1.5,1.8,2,2,2.5,2.8,4.5],8)
    para(doc,"图中每个YOLO掩膜直接标注预测类别。相对现有标签，S07匹配47/50个已标注GT，47个匹配实例中46个类别相同；星号目标的标签为paperboard，YOLO为hard plastic，Qwen提出paperboard冲突，系统保留掩膜并转入review_required。S08匹配51/58个已标注GT，51个匹配实例类别均与当前标签相同；Qwen与YOLO对星号目标均为soft plastic，系统保守接受。直接Qwen只输出矩形框，不提供实例掩膜，S08响应还未通过固定Schema校验。该图只解释三种流程的输出差异，不替代完整场景补标后的定量评价。")
    add_landscape_figure_page(doc,MODELFIG,"图5  经逐实例审核筛选后的YOLO定位 直接VLM识别与选择性语义复核对比")

    doc.add_heading("2.4 中置信候选的人工审核结果",level=2)
    para(doc,"完整验证集中0.20≤C_i<0.80的262个候选全部完成人工审核，其中Instance Segmentation 154项、CODD 105项、Glass Debris 3项。审核分两轮完成：早期130项和补充132项。两轮共同记录定位有效、单目标、视觉充分、人工类别和尺寸条件；共有213项同时满足定位有效、单目标、视觉充分、类别属于当前词表且640输入下短边不少于64 px。其余49项至少存在定位无效、多物体混入或类别不明确等问题；各原因可以重叠，不能简单相加。该段属于历史候选审核结果，不能替代当前10类独立测试。")
    table(doc,["流程阶段","候选数","CODD","Instance Seg.","Glass","说明"],[
        ["中置信总体","262","105","154","3","全部调用Qwen并人工审核"],
        ["共同合格子集","213","83","127","3","可用于类别语义比较"],
        ["不合格或不明确","49","22","27","0","至少一项质量条件不满足"]],[2.7,1.8,1.6,2.2,1.3,6.0],8)
    table(doc,["方法","正确数/总数","候选级结果","含义"],[
        ["纯YOLO","146/213","68.54%","困难中置信候选基线"],
        ["Qwen独立Top-1","158/213","74.18%","有语义增益但不含掩膜"],
        ["Qwen直接替换","166/213","77.93%","纠正36项 误伤16项"],
        ["Qwen仅确认YOLO","106/108","98.15%接受精度","覆盖108/213 即50.70%"]],[3.7,3,3.2,6.0])
    para(doc,"直接替换把36个YOLO错误改对，同时把16个YOLO正确结果改错，净增20项，但不符合最终只确认、不改类规则。保守确认自动接受108项，其中106项正确；剩余105项进入人工复核。213项中YOLO原本有67个错类，自动接受集合只留下2个，因此65个YOLO错误被成功拦截；同时有40个原本正确的YOLO候选也被送入人工复核。")
    equation(doc,"P_accept=106/108=98.15%,  Coverage=108/213=50.70%,  EAC=106/213=49.77%")
    equation(doc,"ECR=(67-2)/67=65/67=97.01%")
    para(doc,"这些指标说明选择性复核的主要收益是错误分流：它能捕获97.01%的YOLO错类，并把自动接受集合的正确率提高到98.15%；代价是只有50.70%的合格候选被自动处理，且105个复核项中有40个实际上是YOLO正确结果。EAC为49.77%，更直观地表明全部合格候选中只有约一半同时满足自动接受和类别正确。")
    para(doc,"补充审核的132项还单独记录了mask完整性，其中92项进一步满足定位有效、单目标、视觉充分、类别明确且mask完整。在该严格子集上，YOLO为59/92（64.13%），Qwen Top-1为62/92（67.39%），直接替换为69/92（75.00%）；保守确认39/41正确，P_accept=95.12%，Coverage=44.57%，EAC=39/92=42.39%，并捕获31/33=93.94%的YOLO错类。严格子集指标低于共同合格子集，说明掩膜完整性会改变可复核样本构成。早期130项没有独立mask完整性字段，因此不能把92项结果外推为全部262项的掩膜结论。")
    para(doc,"上述资格条件由人工提供，属于oracle分析，当前在线程序尚不能完全自动复现。它证明了先判断候选是否可看清、是否只含一个目标，再做语义确认的必要性；但不能把人工筛选后的98.15%描述成无需人工的端到端系统精度。")

    doc.add_heading("2.5 完整验证集端到端结果",level=2)
    para(doc,"端到端回放从置信度0.01的3,439个缓存候选开始。应用T_p=0.10后保留3,043项，其中2,712项满足C_i≥0.80并直接接受；69项位于0.10≤C_i<0.20，只进入review_required；262项位于0.20≤C_i<0.80并调用Qwen。Qwen对其中130项给出与YOLO同类的supported确认，132项因异类、ambiguous或unknown转入review_required。因此最终自动接受2,842项，待复核201项，Qwen调用262次。")
    table(doc,["路由区间或结果","候选数","处理方式"],[
        ["C<0.10","396","由0.01缓存中剔除"],
        ["0.10≤C<0.20","69","保留但仅人工或质量门控复核"],
        ["0.20≤C<0.80","262","调用Qwen；130确认，132转复核"],
        ["C≥0.80","2,712","直接接受YOLO"],
        ["最终自动接受","2,842","2,712高置信加130个Qwen确认"],
        ["最终review_required","201","69低质量加132个Qwen未确认"]],[4.4,2.2,9.2],8)
    table(doc,["方案","自动接受数","正确实例","接受精度","正确GT召回","Qwen调用"],[
        ["纯YOLO conf≥0.20","2,974","2,166","72.831%","94.709%","0"],
        ["纯YOLO conf≥0.80","2,712","2,113","77.913%","92.392%","0"],
        ["纯YOLO 相同输出Top-2,842","2,842","2,148","75.581%","93.922%","0"],
        ["三阈值加Qwen","2,842","2,152","75.721%","94.097%","262"]],[3.8,2.5,2.5,2.5,2.8,2.2],8)
    para(doc,"为了避免自动接受数量不同造成偏差，主要比较使用与三阈值方案相同的2,842个纯YOLO最高置信输出。纯YOLO含2,148个正确实例，三阈值加Qwen为2,152个，仅净增4个；接受精度从75.581%升至75.721%，增加0.140个百分点；正确GT召回从93.922%升至94.097%，增加0.175个百分点。按调用成本表示，每262次Qwen调用只增加4个净正确输出，即1.53个净正确结果/100次调用。该值是描述性效率，不代表统计显著性。")
    equation(doc,"ΔN_correct=4,  ΔP=0.140 pp,  ΔR_GT=0.175 pp,  NetGain/Call=4/262=1.53%")
    para(doc,"候选级结果与端到端结果并不矛盾。人工合格的213项排除了定位错误、多目标和不可判定候选，因此Qwen能表现出较高错误捕获率；完整路由必须处理全部262个中置信候选，其中包含重复候选、不完整掩膜、未匹配预测和标签缺陷。VLM可以判断裁剪中的材料语义，却不能修复YOLO漏检、重复实例、错误mask或场景GT漏标，所以全验证集净收益很小。")
    para(doc,"这部分结果支持的结论是：选择性Qwen适合作为错误拦截和人工复核分流器，而不是提高总体Mask mAP的模块。若论文需要证明总体准确度显著改善，必须先建立完整补标、按场景或序列独立的gold test，并实现可在线复现的候选质量门控；在此之前应完整报告有限增益，而不通过删除困难候选或只报告98.15%的条件精度来放大效果。")

    doc.add_heading("2.6 知识图谱在流程中的实际贡献",level=2)
    para(doc,"当前证据支持KG的三项作用。第一，KG以统一类别节点和关系表达YOLO候选、VLM确认、人工复核和unknown状态，减少跨模块类别语义漂移。第二，事件层保留模型、阈值、提示词、候选、复核结论和状态变化，使同一实例的判断路径能够回放；SceneTransitionEvent进一步把控制器执行报告与动作后视觉结果分开。第三，长期知识层保存风险、易碎性、可抓取先验和默认处置策略，为后续机械臂硬过滤与人工确认提供结构化查询入口。")
    para(doc,"分类性能的变化主要来自YOLO训练数据、模型参数、VLM提示词与程序采用规则，不能笼统归因于使用图数据库。KG的贡献应通过状态一致性、查询正确性、事件完整性和审计可追溯性验证；机械臂任务价值则需在后续RGB-D、抓取规划和执行反馈实验中单独评价。")

    doc.add_heading("2.7 综合讨论",level=2)
    para(doc,"实验揭示了语义能力与几何能力的清晰边界。模型C能够稳定地产生掩膜和候选，是整条流水线的基础。VLM在目标已正确定位、裁剪中只有一个主要物体且可见特征充分时，能够补充类别语义；面对极小目标、边缘截断、多目标混入或不规则掩膜时，VLM输出不可靠。因而，先回答实例是否看清，再回答实例属于什么类别，比单纯扩大VLM调用区间更符合系统误差结构。")
    para(doc,"选择性复核的论文价值不应表述为大幅提高全数据集准确率，而应表述为：在不让VLM承担检测和分割的前提下，用受约束语义模型从中置信候选中识别高可靠一致子集，并把冲突样本显式转入人工复核；KG进一步把这一判断过程转换为可审计的知识状态。当前总体增益很小，但候选级条件可靠性较高，这一差异应完整报告。")

    doc.add_heading("3 Conclusion",level=1)
    para(doc,"本研究构建了面向建筑废弃物感知的YOLO11-seg、选择性VLM复核与动态知识图谱流程。公开域基线模型A具有较高的分割性能，但直接迁移到实验室域时性能明显下降；实验室微调模型B改善目标域结果但产生公开域遗忘；混合域模型C在公开测试集和实验室测试集上分别取得76.17%和89.62%的Mask mAP50-95，因此被固定为后续语义复核前端。")
    para(doc,"整图VLM历史基线只有17幅带标签图像，且存在非随机选样、连续观察和GT漏标风险，只能作为可行性诊断。基于模型C的双图定位与受限提示词后，Qwen对213个合格中置信候选获得98.15%的自动接受精度、50.70%的覆盖率、49.77%的有效自动覆盖率，并捕获97.01%的YOLO错类；但在完整验证集同等输出量下仅增加4个正确实例，接受精度和正确GT召回分别提高0.140和0.175个百分点。Qwen当前更适合承担错误拦截和人工复核分流，而不是替换YOLO类别或改善掩膜。")
    para(doc,"动态知识图谱将10类长期知识、场景对象短期状态和八类追加式事件组织在统一结构中，为类别语义一致性、人工复核、状态回放和后续任务查询提供基础。控制器成功只把对象保持为processing；只有动作后新场景确认目标removed才转为completed。当前人工移除前后图可验证这一场景状态更新，但不能等同于真实机械臂抓取成功。其贡献在于知识组织和审计，不等同于分类性能提升。当前限制包括公开数据中的连续帧和重复物体、部分GT漏标与不规则掩膜、人工质量门控尚未完全自动化，以及尚未完成RGB-D几何和真实机械臂闭环。")

    doc.add_page_break(); doc.add_heading("附录A 关键配置与复现实验边界",level=1)
    table(doc,["项目","固定内容"],[
        ["视觉前端","模型C YOLO11-seg 输入640"],
        ["候选后处理","NMS IoU 0.7 固定候选数量上限"],
        ["冻结三阈值","Tp=0.02 Tr=0.40 Ta=0.80"],
        ["VLM","Qwen3.8-max 双图输入"],
        ["裁剪","目标外扩约30% 无标记裁剪"],
        ["采用规则","只确认YOLO 不自动采用VLM新类别"],
        ["KG类别","10个WasteCategory；unknown为系统短期状态"],
        ["当前证据边界","受控二维实例分割到可审计知识状态原型"]],[4.2,12.2])
    para(doc,"正式独立测试前，应同步工程配置、保存模型权重哈希、数据清单、提示词版本和阈值配置。阈值冻结后不得依据独立测试结果再次调参；如需修改，应建立新的开发集版本并重新报告。")
    doc.core_properties.title="建筑废弃物实例分割 选择性视觉语言模型复核与动态知识图谱"
    doc.core_properties.subject="方法论 Results Conclusion论文整编稿"
    doc.core_properties.author=""
    doc.save(OUT)
    print(OUT)

if __name__ == "__main__": main()
