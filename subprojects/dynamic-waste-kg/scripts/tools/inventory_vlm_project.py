"""Inventory owned VLM text and preserve selected historical evidence; no API calls."""
from pathlib import Path
import os,re,json,hashlib,shutil

KG=Path(__file__).resolve().parents[2]
ROOT=KG.parents[1]
OUT=KG/'artifacts/vlm_consistency_20260904'
SKIP={'.git','.venv','node_modules','__pycache__','datasets','outputs','runs','dist','.next','.cache'}

def main():
    OUT.mkdir(exist_ok=True)
    entries=[]
    for directory,dirs,files in os.walk(ROOT):
        dirs[:]=[d for d in dirs if d not in SKIP and d!='artifacts']
        for name in files:
            p=Path(directory)/name
            if p.suffix not in {'.py','.md','.ts','.tsx'} or name=='local_llm_config.py':continue
            body=p.read_text(encoding='utf-8-sig',errors='replace')
            hits=[i for i,line in enumerate(body.splitlines(),1) if re.search(r'vlm|视觉复核|视觉证据',line,re.I)]
            if hits:entries.append({'path':p.relative_to(ROOT).as_posix(),'lines':hits,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    source=Path(r'E:\博论相关\constructionwaste\multiagent-master\subprojects\dynamic-waste-kg')
    archived=[]
    for rel in ['wastekg/baselines/vlm_baseline.py','wastekg/baselines/dataset.py','artifacts/baselines/0817/baseline_comparison.md','artifacts/baselines/0817/BASELINE_REPORT.md']:
        p=source/rel
        dest=OUT/'historical_evidence'/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(p,dest)
        archived.append({'source':str(p),'snapshot':str(dest.relative_to(KG)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    (OUT/'inventory.json').write_text(json.dumps({'scope':'Owned source/docs/prompts across workspace; excludes secrets, dependencies, binary data, generated outputs and historical artifacts; separately inspected selected E-drive baseline sources/reports. Inventory is discovery, not proof every line was manually audited.','files':entries,'historical_evidence':archived},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'vlm_related_text_files':len(entries),'historical_snapshots':len(archived)}))

if __name__=='__main__':main()
