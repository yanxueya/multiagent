"""Revise the delivered manuscript without altering experiment populations/results."""
from pathlib import Path
import json,hashlib,zipfile
from docx import Document
from docx.shared import Inches,Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"artifacts/threshold_mechanism_examples_20261020"
SRC=ROOT/"paper_experiments/docs/小论文_单一验证集开发与测试统一稿_20261019.docx"
DST=ROOT/"paper_experiments/docs/小论文_阈值计数解释与选择性复核实例修订稿_20261020.docx"
doc=Document(SRC)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
original_sha=sha(SRC)
changes=[]
def find(prefix):
    hits=[p for p in doc.paragraphs if p.text.startswith(prefix)]
    assert len(hits)==1,(prefix,len(hits))
    return hits[0]
def replace(prefix,new):
    p=find(prefix);changes.append({"old":p.text,"new":new});p.text=new;return p
def after(p,text):
    e=OxmlElement("w:p");p._p.addnext(e);n=Paragraph(e,p._parent);n.style=doc.styles["Normal"];n.text=text
    return n
def picture(caption_prefix,filename,new_caption):
    cap=find(caption_prefix);node=cap._p.getprevious();p=Paragraph(node,cap._parent)
    assert len(p._p.xpath(".//w:drawing"))==1
    p.clear();p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next=True
    p.add_run().add_picture(str(OUT/"figures"/filename),width=Inches(6.85))
    changes.append({"old":cap.text,"new":new_caption});cap.text=new_caption
    return cap

replace("5.2.2 共同分支准则","5.2.2 双分支开发准则与复核下界的计数依据")
replace("在700项中固定的408项定位有效候选内",
    "在同一700项开发样本中，以408项离线定位有效候选诊断语义接受可靠性。95%是本文为两条自动接受分支设定的开发点估计目标，不是从样本中计算得到的常数，也不是统计保证。先按表21检查直接接受下界：Tₐ＝0.70时为221/239＝92.47%；0.80时为164/172＝95.35%；0.85时为85/88＝96.59%。在已测网格中选择满足目标的最低Tₐ＝0.80，以保留较大的YOLO直接接受分支；再固定该上界比较Tᵣ。此处使用GT进行离线参数评价，不表示实际调用前能够读取GT或排除定位失效。")
replace("Tr＝0.30时复核确认精度",
    "固定Tₐ＝0.80后，Tᵣ分别取0.30、0.40、0.50、0.60、0.70，对应确认结果依次为：118项正确／126项接受，105／110，80／85，64／69，37／41；精度为93.65%、95.45%、94.12%、92.75%、90.24%（表22、图5b）。这些结果来自同一批候选的嵌套区间，而不是五批独立样本。只有0.40在该网格上达到设定目标，需要由组成计数解释，不能仅以曲线最高点作为理论依据。")
p=replace("0.40同时是该离散曲线",
    "设A(r)为区间[r,0.80)内经VLM同类确认且类别正确的候选数，B(r)为经同类确认但类别错误的候选数，二者均在离线定位有效条件下计数。确认精度为P确认(r)＝A(r)／[A(r)＋B(r)]。当下界由r提高到r′时，从原区间移除的正确、错误确认数分别记为a、b，则新精度为[A(r)−a]／[A(r)＋B(r)−a−b]。因此，提高YOLO置信度下界并不必然提高VLM确认精度；还取决于移出的结果中错误所占比例。")
p=after(p,
    "图5c将嵌套区间拆成互不重叠的置信层。移除[0.30,0.40)时，共移除13项正确确认和3项错误确认，故(118−13)／(126−16)＝105／110＝95.45%；再移除[0.40,0.50)时，移出的25项全部正确，错误确认数仍为5，故(105−25)／(110−25)＝80／85＝94.12%。继续移除[0.50,0.60)又减少16项正确确认而没有减少错误确认，得到64／69＝92.75%。[0.70,0.80)内仍有4项错误共识，说明高于复核下界的YOLO分数本身不能排除两模型共同误判。")
p=after(p,
    "上述计数支持将0.40作为本次开发网格的工作点，却不足以证明其为稳定最优下界或数学拐点。105／110仅比95%目标高0.45个百分点；若其中1项正确判断改判为错误，即104／110＝94.55%，则不再达标。本文据此保留已冻结的0.02、0.40、0.80配置，并在独立test评价其效果；不通过调整测试结果反向寻找更好阈值。95%目标与离散网格属于可复现的开发决策，跨样本稳定性属于另一个需要额外证据的问题。")
picture("图5 ","figure5_count_mechanism.png",
    "图5 同一700项验证样本的阈值计数解释。（a）直接接受分支的正确数／接受数；（b）固定Tₐ＝0.80后，不同复核下界的正确数／确认数；虚线为95%开发目标；（c）互不重叠置信层中的正确确认与错误确认，解释提高下界为何反而降低精度；（d）选定配置下408项离线定位有效候选的完整分流：直接接受164＋8项，VLM确认105＋5项，暂缓82＋44项，绿色为YOLO类别正确、橙色为错误。后三组分母固定，不把暂缓项剔除。实际VLM调用为700项中的400项，其中197项定位失效仍包含在调用及完整评价中。")
replace("选定组合的直通分支为",
    "图5d按最终去向核算固定408项，而非再绘制一条优化曲线。直通分支为164项正确、8项错误；复核确认分支为105项正确、5项错误；暂缓分支包含82项原正确和44项原错误。合计自动接受269项正确与13项错误，总数282，精度269／282＝95.39%。原正确351项、原错误57项，因此正确保留率为269／351＝76.64%，错误拦截率为44／57＝77.19%，接受覆盖率为282／408＝69.12%。暂缓的82项正确结果体现可靠性提升的覆盖代价。该图用于解释选定配置的收益与代价；表23保留组合逐项数值用于复算，两者作用不同。")
cap7=picture("图7 ","figure7_I045_three_methods.png",
    "图7 复杂堆叠场景I045的三方法对照与错误拦截。整图含41个GT实例；三方法输出数依次为41、34、34。下排为相同位置放大：目标I045_p034的YOLO类别为paperboard，置信度0.711；目标复核Top-1为wood，与离线GT一致，原预测掩膜IoU为0.937。系统拒绝自动采用paperboard并转入待复核，不自动改成wood。黄色虚线仅为解释用局部区域或原目标轮廓，不计作自动输出。掩膜颜色和类别保持原模型输出；整图VLM独立输出框，未使用YOLO候选。")
cap8=picture("图8 ","figure8_I026_three_methods.png",
    "图8 复杂堆叠场景I026的三方法对照与金属件错误拦截。整图含35个GT实例；三方法输出数依次为38、35、31。目标I026_p033被YOLO判为hard_plastic，置信度0.770；目标复核Top-1为metal，与离线GT一致，原掩膜IoU为0.827。系统将该错误类别暂缓，旁侧置信度0.85的metal实例仍由YOLO直接接受。黄色虚线仅解释被暂缓目标的位置。放大图使用原像素，不补造纹理或改绘预测掩膜。")
after(cap8,
    "图7和图8从既定60张图像及其已缓存响应中，事后选取两类不同语义错误展示机制，不改变总体样本、匹配规则或表24指标；两图同属InstSeg来源，不能当作跨场景泛化证据。两例的整图VLM也识别出了所强调目标，因此其用途是说明阈值路由与正确拒绝，而不是证明整图VLM在这两个目标上更差。按固定候选—GT掩膜配对，I045的34项接受结果中32项正确、2项错误，并暂缓4项原正确结果；I026的31项接受结果全部正确。图中同时保留未被修复的预测及覆盖代价，不将局部成功推广为整幅图像无误。")
replace("复核上下界使用同一验证样本",
    "复核上下界使用同一验证样本、同一匹配键和双分支开发目标确定。0.40是Tₐ＝0.80时本次网格上唯一达到95%点估计目标的下界；其局部峰值来自低分层错误被移除、随后移除的主要是正确确认，而非已验证的普遍单调关系。1项确认正确性变化即可使95.45%降至94.55%，因此本研究将该组合表述为冻结工作点，不将其表述为稳定最优阈值。实际调用包括定位失效，独立测试中的条件与完整候选结果须分别报告。")
doc.save(DST)
assert sha(SRC)==original_sha
check=Document(DST);text="\n".join(p.text for p in check.paragraphs)
assert len(check.inline_shapes)==25
assert len(check.tables)==47
assert all(t in text for t in ["104／110＝94.55%","I045_p034","I026_p033","197项定位失效","0.02、0.40、0.80"])
assert "图7 CODD" not in text and "图8 实验室" not in text
(OUT/"manuscript_edit_audit.json").write_text(json.dumps({
    "source":str(SRC),"source_sha256":original_sha,"output":str(DST),"output_sha256":sha(DST),
    "tables":len(check.tables),"inline_images":len(check.inline_shapes),"changes":changes,
    "experiment_populations_unchanged":True,"api_calls":0},ensure_ascii=False,indent=2),encoding="utf8")
(OUT/"revised_paragraphs.txt").write_text("\n".join(f"{i} [{p.style.name}] {p.text}" for i,p in enumerate(check.paragraphs)),encoding="utf8")
print(DST)
print("Source preserved; 47 tables and 25 inline figures retained.")
