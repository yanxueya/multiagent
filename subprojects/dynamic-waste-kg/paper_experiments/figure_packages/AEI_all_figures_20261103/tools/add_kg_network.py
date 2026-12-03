from pathlib import Path
import json,csv
P=Path(__file__).resolve().parents[1]
def load(n):return json.loads((P/n).read_text(encoding='utf8'))
def save(n,j):(P/n).write_text(json.dumps(j,ensure_ascii=False,indent=2),encoding='utf8')
jobs=load('modules.json')
if not any(r['id']=='09_kg_network' for r in jobs):
    jobs.append({'id':'09_kg_network','scripts':['draw_kg_network.py'],'description':'实体、关系和三层节点属性展示'})
save('modules.json',jobs)
cat=load('figure_catalog.json')
if not any(r['id']=='P17' for r in cat):
    cat.append({'id':'P17','title':'知识图谱实体关系与节点属性','manuscript_location':'知识图谱设计小节，新增展示图',
      'status':'新增代表性子图','figure_stem':'modules/09_kg_network/figures/KG_实体关系与三层知识展示',
      'script':'modules/09_kg_network/draw_kg_network.py','data_folder':'modules/09_kg_network',
      'data_files':'data/graph_snapshot.json','boundary':'10类别/1场景/1物体/2事件，9关系；图写入器示意快照，不是数据库规模或新增物理实验'})
save('figure_catalog.json',cat)
with (P/'figure_catalog.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.DictWriter(f,fieldnames=cat[0]);w.writeheader();w.writerows(cat)
qa=load('modules/09_kg_network/QA.json')
assert len(qa['checked_edges'])==9 and not qa['outside_canvas']
runs=load('verification/render_runs.json')
if not any(r['module']=='09_kg_network' for r in runs):
    runs.append({'module':'09_kg_network','script':'draw_kg_network.py','returncode':0,'seconds':None,
       'log':'modules/09_kg_network/QA.json','note':'Direct rendering and source-edge assertions passed; duration not recorded.'})
save('verification/render_runs.json',runs)
readme=(P/'README.md').read_text(encoding='utf8').replace('全部22个索引图件/版本','全部23个索引图件/版本')
readme=readme.replace('    08_risk_retention/                Val/Test四联风险与正确保留图',
    '    08_risk_retention/                Val/Test四联风险与正确保留图\n    09_kg_network/                    图谱实体、关系与节点属性展示')
(P/'README.md').write_text(readme,encoding='utf8')
print('KG display added to archive catalog and redraw tasks.')
