"""Summarize frozen diagnostic outputs without inference or API calls."""
import csv
import json
from pathlib import Path
import numpy as np
from evaluate_background_localization import matching

KG = Path(__file__).resolve().parents[2]
OUT = KG / 'artifacts/model_c_background_localization_20260904'
c = json.loads((OUT / 'results.json').read_text(encoding='utf-8'))
b = json.loads((KG / 'artifacts/lab_background_localization_20260904/results.json').read_text(encoding='utf-8'))
assert c['weights_sha256'] == '3fc8baa299d295735b3e8ea2b2d124523ca8dcd86ef272570ca2a8b2a8f058a9'
assert c['imgsz'] == 640
# Legacy B JSON omitted imgsz; its archived diagnostic report records 640.
assert 'imgsz' not in b or b['imgsz'] == 640
assert [(r['file'], r['image_sha256'], r['label_sha256']) for r in c['records']] == [(r['file'], r['image_sha256'], r['label_sha256']) for r in b['records']]
names = ['concrete','brick','tile','wood','gypsum_board','foam','metal','soft_plastic','hard_plastic','paperboard','glass']
details = []
for r in c['records']:
    for cutoff in [.25, .10, .05]:
        ids = np.flatnonzero(np.array(r['confidence']) >= cutoff)
        for kind in ['box', 'mask']:
            matrix = np.array(r[kind + '_iou']).reshape(len(r['gt_classes']), len(r['pred_classes']))[:, ids]
            pairs = dict(matching(matrix, .5))
            for g, gc in enumerate(r['gt_classes']):
                p = int(ids[pairs[g]]) if g in pairs else None
                pc = r['pred_classes'][p] if p is not None else None
                details.append(dict(file=r['file'], threshold=cutoff, kind=kind, gt_index=g,
                    gt_class=names[gc], pred_index=p, pred_class=names[pc] if pc is not None else '',
                    confidence=r['confidence'][p] if p is not None else '',
                    iou=matrix[g, pairs[g]] if p is not None else '',
                    status='unmatched' if p is None else ('correct_class' if pc == gc else 'wrong_class')))
with (OUT / 'matched_objects.csv').open('w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(details[0])); w.writeheader(); w.writerows(details)

def get(data, threshold, kind, iou=.5):
    return next(t for t in data['totals'] if (t['confidence'], t['kind'], t['iou']) == (threshold, kind, iou))

lines = ['# C：换背景图片错误分解（640 输入）', '',
'结论：C 的类别无关定位覆盖率明显高于 B，但材料分类仍是明显短板；漏检、轮廓不足与多余候选也没有消失。本实验未训练模型、未调用 VLM。', '',
'## 设置与核验', '',
'使用冻结 C 的 last.pt，权重 SHA256：`' + c['weights_sha256'] + '`。19 张图片、152 个标注实例；已逐张核对与 B 的图像及标签哈希完全一致。GPU RTX 5060 Laptop，运行前可用显存约 7799 MiB。', '',
'固定 imgsz=640、batch=1、device=0、NMS IoU=0.7、max_det=300、默认按类别 NMS；在 conf=0.05 推理一次，再筛选 0.10/0.25。采用与 B 完全相同的最大基数一对一匹配与原尺寸多边形栅格化掩膜评估。召回率为实例汇总值，不等于类别平均 Recall 或原生 mask mAP。', '',
'## 1. 忽略类别的覆盖率：IoU≥0.50', '',
'|阈值|候选数|有效框 / 152|框召回率|有效掩膜 / 152|掩膜召回率|框未匹配候选|掩膜未匹配候选|',
'|---|---:|---:|---:|---:|---:|---:|---:|']
for t in [.25,.1,.05]:
    x,y=get(c,t,'box'),get(c,t,'mask')
    lines.append(f"|{t:.2f}|{x['candidates']}|{x['localized']}|{x['recall']:.2%}|{y['localized']}|{y['recall']:.2%}|{x['unmatched_candidates']}|{y['unmatched_candidates']}|")
lines += ['', '未匹配候选包括重复检测、背景误检和重叠不足等，不能全部称为背景假阳性。未匹配真值表示缺少达到本评估 IoU 的候选，不一定是完全没有模型响应。', '',
'## 2. 分类错误与定位错误分开', '',
'以下“配对正确/错误”是在类别无关几何匹配固定后统计，是真实配对下的分类计数；“要求同类最大匹配”重新匹配，是另一种口径，不可混用。几何配对按 IoU 偏好确定，但目标是最大匹配数量，并非最大总 IoU；拥挤场景中的个别错类配对可能随配对策略变化。', '',
'|阈值|类型|几何匹配数|配对类别正确|配对类别错误|真值未匹配|要求同类最大匹配|',
'|---|---|---:|---:|---:|---:|---:|']
for t in [.25,.1,.05]:
    for k in ['box','mask']:
        x=get(c,t,k); correct=x['correct_class_in_localization_matching']
        assert sum(d['status']=='wrong_class' for d in details if d['threshold']==t and d['kind']==k)==x['localized']-correct
        lines.append(f"|{t:.2f}|{k}|{x['localized']}|{correct}|{x['localized']-correct}|{152-x['localized']}|{x['class_aware_matches']}|")
lines += ['', '逐物体配对、真实类别、预测类别、IoU 与置信度已保存在 matched_objects.csv。', '',
'## 3. 更严格的轮廓与框质量：IoU≥0.75', '',
'|阈值|框召回率|掩膜召回率|', '|---|---:|---:|']
for t in [.25,.1,.05]:
    lines.append(f"|{t:.2f}|{get(c,t,'box',.75)['recall']:.2%}|{get(c,t,'mask',.75)['recall']:.2%}|")
lines += ['', '框匹配与掩膜匹配独立计算，不能将二者差值直接视为某些固定对象的轮廓错误数；以上指标不代表机械臂抓取成功率。', '',
'## 4. 与 B 同口径比较（IoU≥0.50）', '',
'|阈值|B→C 候选数|B→C 框匹配|B→C 掩膜匹配|B→C 同类框匹配|', '|---|---:|---:|---:|---:|']
for t in [.25,.1,.05]:
    x,y=get(b,t,'box'),get(c,t,'box')
    lines.append(f"|{t:.2f}|{x['candidates']}→{y['candidates']}|{x['localized']}→{y['localized']}|{get(b,t,'mask')['localized']}→{get(c,t,'mask')['localized']}|{x['class_aware_matches']}→{y['class_aware_matches']}|")
lines += ['', '这是同阈值对照，并非同候选预算对照；C 生成更多候选，不能单凭此表宣称在同复核成本下全面优于 B。B 来自既有冻结结果，本次未重新推理 B。', '',
'## 5. 对后续工作的含义', '',
'在 0.10 阈值下，C 有 117 个合格框，其中固定几何配对后仅 38 个类别正确、79 个类别错误，另有 35 个标注物体未匹配。说明材料判别改进值得研究，同时仍需处理几何漏检。要求类别一致重新最大匹配时为 45 个，不能把 117−45 当成固定配对错类数。', '',
'从 0.10 降到 0.05，候选增加 68 个，只新增 5 个有效框、4 个有效掩膜；候选负担增长明显。即使后端能完美修正类别且不改变几何，0.05 下的框覆盖上限也只有 122/152，掩膜为 116/152。当前 VLM 流程只做一致性复核，没有验证自动改类收益。', '',
'不确定性感知特征校准可以作为待验证的分类与干扰抑制方案，但本实验没有确定错误成因，也没有证明具体模块有效。后续应同时比较同候选预算覆盖率、分割精度和计算代价。三个阈值只用于诊断，本次没有调整系统门控。19 张图已用于方法开发，不应再称为未参与方案选择的最终独立测试集。', '',
'## 产物与复现', '',
'- [原始结果与 IoU 矩阵](../../artifacts/model_c_background_localization_20260904/results.json)',
'- [逐图指标](../../artifacts/model_c_background_localization_20260904/per_image.csv)',
'- [逐物体匹配与分类错误](../../artifacts/model_c_background_localization_20260904/matched_objects.csv)', '',
'```powershell',
'.\\.venv\\Scripts\\python.exe paper_experiments/scripts/evaluate_background_localization.py --imgsz 640 --min-conf 0.05 --weights artifacts/model_c_mixed_evaluation_20260904/frozen/last.pt --out artifacts/model_c_background_localization_20260904',
'```', '', '输出目录已存在时脚本拒绝覆盖；复跑请使用新目录。报告生成入口为 summarize_model_c_localization.py。', '']
(KG / 'paper_experiments/docs/model_c_background_localization_20260904_zh.md').write_text('\n'.join(lines), encoding='utf-8')
print('Verified frozen C hash, identical B/C images and labels, matching counts; report and matched_objects.csv written.')
