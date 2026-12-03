from pathlib import Path
import json,hashlib,re
from docx import Document
from docx.oxml.ns import qn
import pypdfium2 as pdfium
from lxml import etree
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/"artifacts/threshold_mechanism_examples_20261020"
load=lambda p:json.loads(p.read_text(encoding="utf8"))
audit=load(OUT/"manuscript_edit_audit.json");d=Document(audit["output"]);s=Document(audit["source"])
checks={
    "source_unchanged":hashlib.sha256(Path(audit["source"]).read_bytes()).hexdigest()==audit["source_sha256"],
    "all_47_tables_unchanged":len(d.tables)==len(s.tables)==47 and all(a._tbl.xml==b._tbl.xml for a,b in zip(d.tables,s.tables)),
    "all_equations_preserved":[etree.tostring(e) for e in d.element.xpath(".//m:oMath")]==[etree.tostring(e) for e in s.element.xpath(".//m:oMath")],
    "25_figures_retained":len(d.inline_shapes)==len(s.inline_shapes)==25,
}
def pictures(doc):
    out={}
    for p in doc.paragraphs:
        if p.style.name=="Caption" and re.match(r"(图\d+ |补充图S\d+ )",p.text):
            blip=p._p.getprevious().xpath(".//a:blip")
            if blip:out[p.text.split(" ")[0]]=doc.part.related_parts[blip[0].get(qn("r:embed"))].blob
    return out
dp,sp=pictures(d),pictures(s)
for name,blob in sp.items():
    checks[f"image_{name}"]=dp[name]!=blob if name in ["图5","图7","图8"] else dp[name]==blob
for kind in ["图","表","补充图S"]:
    nums=[int(m[1]) for p in d.paragraphs if p.style.name=="Caption" and (m:=re.match(kind+r"(\d+) ",p.text))]
    checks[f"{kind}_sequence"]=nums==list(range(1,len(nums)+1))
evidence=load(OUT/"example_evidence.json")
for ex in evidence:
    response=load(Path(ex["response"]));text=response["raw"]["choices"][0]["message"]["content"]
    parsed=json.loads(text.replace("```json","").replace("```","").strip())
    checks[f'{ex["image_id"]}_response_matches']=parsed["top_1_class"]==ex["target"]["vlm_top1"]==ex["target"]["gt_class"]
    checks[f'{ex["image_id"]}_withheld']=ex["target_id"] not in ex["accepted_ids"]
    checks[f'{ex["image_id"]}_review_interval']=.4<=ex["target"]["confidence"]<.8
    checks[f'{ex["image_id"]}_valid_mask']=ex["target"]["mask_iou"]>=.5
checks["threshold_count_arithmetic"]=(118-13,126-16,105-25,110-25,80-16,85-16)==(105,110,80,85,64,69)
checks["selected_partition"]=164+8+105+5+82+44==408
pdf=pdfium.PdfDocument(OUT/"word_final.pdf");texts=[]
for page in pdf:
    tp=page.get_textpage();texts.append(tp.get_text_range());tp.close();page.close()
pdf.close()
files=sorted((OUT/"rendered").glob("page-*.png"),key=lambda p:int(re.search(r"page-(\d+)",p.name)[1]))
checks["all_pages_rendered"]=len(files)==len(texts)
checks["no_empty_pages"]=all(len(t.strip())>10 for t in texts)
keypages=[{"page":i+1,"labels":[v for v in ["5.2.2","图5 ","图7 ","图8 ","I045_p034","I026_p033"] if v in t]} for i,t in enumerate(texts) if any(v in t for v in ["5.2.2","图5 ","图7 ","图8 ","I045_p034","I026_p033"])]
for j in range(0,len(files),8):
    sheet=Image.new("RGB",(1760,1320),"#ddd");dr=ImageDraw.Draw(sheet)
    for k,p in enumerate(files[j:j+8]):
        im=Image.open(p).convert("RGB");im.thumbnail((430,620));x=k%4*440;y=k//4*660
        sheet.paste(im,(x,y+25));dr.text((x+7,y+5),p.stem,fill="black")
    sheet.save(OUT/f"contact_{j//8+1}.jpg")
(OUT/"pdf_page_text.txt").write_text("\n".join(f"PAGE {i+1}\n{t}" for i,t in enumerate(texts)),encoding="utf8")
qa={"document":audit["output"],"checks":checks,"all_checks_passed":all(checks.values()),"pages":len(texts),"key_pages":keypages,"visual_review":"pending"}
(OUT/"document_qa.json").write_text(json.dumps(qa,ensure_ascii=False,indent=2),encoding="utf8")
assert all(checks.values()),{k:v for k,v in checks.items() if not v}
print(json.dumps({"checks":len(checks),"pages":len(texts),"key_pages":keypages},ensure_ascii=False,indent=2))
