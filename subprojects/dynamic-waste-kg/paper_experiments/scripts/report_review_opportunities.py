"""Summarize complete validation audit without selecting final test samples."""
from audit_review_opportunities import OUT,ROOT,read,save
from collections import Counter
def main():
    s=read(OUT/'summary.json'); cases=read(OUT/'wrong_candidates.json'); reliable=[c for c in cases if c['mask_iou']>=.75]
    byclass=Counter((c['yolo'],c['gt']) for c in reliable)
    bands={name:[c for c in reliable if lo<=c['confidence']<hi] for name,lo,hi in [('low',.05,.3),('middle',.3,.85),('high',.85,1.01)]}
    shortlist=sorted((c for c in reliable if not c['known_prior_pilot']),key=lambda c:(c['path'],-c['mask_iou']))
    save(OUT/'reliable_opportunities.json',shortlist)
    lines=['# 全验证集YOLO语义复核机会审计','',
        '本轮先选全部验证图片再推理：公开822张、实验室36张。不调用VLM、不训练、不改类别/标注，不依据最终测试集挑选复核案例。','',
        '固定C权重、imgsz640、rect=False、batch1、NMS IoU0.7、max_det100。每个置信度接受集合独立进行类别无关mask IoU≥0.5贪心一对一配对，之后才检查类别。cv2圆整栅格640，与此前PIL栅格可能存在少量边界差异，不直接拼接旧指标。','',
        '## YOLO当前表现','',
        '|域|阈值|GT实例|候选|匹配|正确类别|错类|未匹配候选|无匹配GT|精确率|正确实例召回率|匹配后分类准确率|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for domain,group in s['totals'].items():
        for threshold,v in group['thresholds'].items():
            lines.append(f"|{domain}|{threshold}|{group['gt']}|{v['pred']}|{v['matched']}|{v['correct']}|{v['class_wrong']}|{v['unmatched']}|{v['missed_gt']}|{v['precision']:.2%}|{v['correct_instance_recall']:.2%}|{v['classification_accuracy_matched']:.2%}|")
    lines+=['','精确率=匹配且类别正确/候选；正确实例召回率=匹配且类别正确/GT；匹配后分类准确率=类别正确/已匹配。三者分母不同。不是mAP。无匹配GT包含定位不足，不全等于模型未发现；未匹配候选包含重复、定位不足及潜在标注问题。','',
        '## 是否有值得检查的语义复核机会','',
        f"在0.05保留集合中发现{s['wrong_all']}个匹配后错类，分布在{s['wrong_images']}张图。提高定位要求至mask IoU≥0.75后，有{s['reliable_wrong']}个候选，来自{s['reliable_wrong_images']}张图、{s['reliable_unique_image_hashes']}个不同文件内容哈希。",
        '这里称为潜在复核机会：定位重叠较高且当前标签不一致，不代表已经人工确认标注正确、视觉清晰或VLM能够纠正。不能把定位IoU作为上线可获取的门控。','',
        '|置信度区间|高定位IoU错类数|涉及图片数|','|---|---:|---:|']
    for name,cs in bands.items(): lines.append(f"|{name}|{len(cs)}|{len(set(c['path'] for c in cs))}|")
    lines+=['',f"排除已扫描的既往pilot文件名后剩余{s['reliable_not_known_pilot']}个高IoU错类。此排除仅覆盖脚本列出的既往manifest，不是整个项目全部VLM历史的穷尽审查，也不代表独立新场景。",'',
        '## 高IoU候选的类别混淆','', '|YOLO→标注|数量|','|---|---:|']
    for (a,b),n in byclass.most_common(): lines.append(f'|{a}→{b}|{n}|')
    lines+=['','## 解释与下一步边界','',
        '此前6图小试不能代表这里全部图片。若完整验证集确有更多跨图错类，值得先人工审核这些机会；但之前改坏正确实例的证据仍然有效，后续不能只选错例。',
        '候选清单用于机制审计，按YOLO错误挑选后的集合不能用于宣称自然场景pipeline准确率。若做VLM验证，应有两套明确用途：完整图片自然样本评估整体收益；错类与正确对照评估纠错机制，分别报告。',
        '人工审核首先核对标签、单实例定位和可辨认性；同图实例不可当作独立图片。公开数据可能含相邻帧、同场景，文件内容哈希仅排除完全相同文件，不证明场景独立。实验室现有文档记录近似图分组，但不能保证会话/物体完全独立。',
        '此次未进行新的付费调用，不提前选择正式阈值。可靠错类候选及所有图片统计均保存，可先审核，再决定是否存在足够独立样本支撑一次固定协议实验。','',
        '## 复现与产物','',
        '`paper_experiments/scripts/audit_review_opportunities.py`：完整验证集推理，支持每图缓存续跑。',
        '`paper_experiments/scripts/report_review_opportunities.py`：离线报告。',
        '`artifacts/review_opportunities_fullval_20260914/summary.json`：汇总；`image_index.json`：每图统计；`wrong_candidates.json`：全部错类；`reliable_opportunities.json`：高IoU且不在已扫描pilot中的潜在机会。']
    (ROOT/'paper_experiments/docs/review_opportunities_fullval_20260914_zh.md').write_text('\n'.join(lines)+'\n',encoding='utf8')
    print('REPORT READY',len(shortlist));print(byclass.most_common(12))
if __name__=='__main__': main()
