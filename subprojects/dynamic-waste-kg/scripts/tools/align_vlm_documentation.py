"""Link current VLM authority and mark historical prose without rewriting results."""
from pathlib import Path
import os

KG=Path(__file__).resolve().parents[2]
ROOT=KG.parents[1]
AUTH=KG/'docs/vlm_system_logic_zh.md'

def note(path,text):
    body=path.read_text(encoding='utf-8-sig')
    marker='<!-- vlm-consistency-20260904 -->'
    if marker in body:
        body=body.replace('本轮 R0–R3 对照','当前三组实验对照')
        path.write_text(body,encoding='utf-8')
        return
    lines=body.splitlines(keepends=True)
    lines.insert(1,'\n'+marker+'\n'+text+'\n\n')
    path.write_text(''.join(lines),encoding='utf-8')

def main():
    current=[ROOT/'README.md',ROOT/'subprojects/README.md',KG/'README.md',KG/'docs/README.md',
             KG/'docs/knowledge_seed_zh.md',KG/'docs/yolo_vlm_math_framework.md',
             KG/'docs/yolo_llm_integration_zh.md',KG/'docs/llm_reviewer_config_zh.md',
             KG/'paper_experiments/README.md',ROOT/'subprojects/dynamic-waste-agent/README.md',
             ROOT/'subprojects/dynamic-waste-ui/README.md']
    for path in current:
        link=os.path.relpath(AUTH,path.parent).replace('\\','/')
        note(path,f'VLM 当前统一入口：[运行主线与实验基线]({link})。在线属性假设检验与离线直接分类分开；未实现的实验方案不代表当前运行能力。')
    historical=[KG/'paper_experiments/protocols/e2_vlm_review.md',KG/'docs/working/小论文实验完善指令_完善版.md']
    historical += [p for p in (KG/'paper_experiments/docs').glob('*.md') if p.name.startswith('小论文') or p.name in {'journal_manuscript_draft_zh.md','paper_method_system_design_zh.md','e0_e4_experiment_results_and_feedback_explanation_zh.md'}]
    for path in historical:
        link=os.path.relpath(AUTH,path.parent).replace('\\','/')
        note(path,f'> 历史草稿/协议：保留当时实验与设计，不作为当前 VLM 配置或实现依据。旧 C1/C2 编号、模型与数据结果不得直接替代当前三组实验对照。当前方案及实现状态见[统一逻辑]({link})；文中模型可用性与既有统计未在本轮重新验证。')
    for rel in ['docs/llm_reviewer_config_zh.md','docs/annotated_image_kg_walkthrough_zh.md']:
        p=KG/rel
        p.write_text(p.read_text(encoding='utf-8').replace('0.75','0.85'),encoding='utf-8')
    p=KG/'docs/yolo_llm_integration_zh.md'
    body=p.read_text(encoding='utf-8').replace('VLM 不建议直接负责“整张图实时检测”，也不建议直接自由回答“这是什么物体”。它更适合做下面几件事：','在线运行主线采用以下受控职责；整图直接检测和独立材料分类允许作为离线基线，见统一逻辑文档：')
    p.write_text(body,encoding='utf-8')
    print(f'Linked {len(current)} current entries; marked {len(historical)} historical documents.')

if __name__=='__main__':main()
