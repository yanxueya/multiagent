"""Revise code-native mechanism figure to use only implemented identifiers."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
src=ROOT/'paper_experiments/scripts/draw_selective_kg_mechanism_20261016.py'
out=ROOT/'artifacts/aei1023_full_audit/figures';out.mkdir(exist_ok=True)
code=src.read_text(encoding='utf8')
code=code.replace("OUT = ROOT / 'paper_experiments/figures/mechanism_20261016'", "OUT = ROOT / 'artifacts/aei1023_full_audit/figures'")
code=code.replace('scene_version / trace_id：状态与事件关联','scene_id / instance_id / event_id：证据关联')
code=code.replace('scene_version / trace_id link states and events','scene_id / instance_id / event_id link evidence')
code=code.replace('p_i','C_i')
code=code.replace('T_a = 0.80','T_a').replace('0.40 \\leq C_i < 0.80','T_r \\leq C_i < T_a').replace('0.02 \\leq C_i < 0.40','T_p \\leq C_i < T_r')
code=code.replace('$T_r=0.40\\quad T_p=0.02$','$T_p < T_r < T_a$')
code=code.replace('$C_i$ < 0.02','$C_i < T_p$')
code=code.replace("stem=OUT/f'mechanism_{lang}'","stem=OUT/f'selective_kg_mechanism_{lang}'")
env={'__file__':str(src),'__name__':'__main__'}
exec(compile(code,str(src),'exec'),env)
(out/'figure_edit_contract.json').write_text(json.dumps({'backend':'Python/matplotlib','source_figure':'editable mechanism drawing','changes':['implemented IDs only','C_i score notation','symbolic thresholds in method figure'],'generated_predictions':False},ensure_ascii=False,indent=2),encoding='utf8')
