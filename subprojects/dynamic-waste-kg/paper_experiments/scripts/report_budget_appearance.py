"""Report paired diagnostics and preserve their limited inferential scope."""
import csv
import json
from pathlib import Path
import numpy as np
from diagnose_budget_appearance import OUT, ROOT, read, save, write_csv, paired_interval, arrays, pair


def table(headers,rows):
    return '\n'.join(['|'+'|'.join(headers)+'|','|'+'|'.join(['---']*len(headers))+'|']+['|'+'|'.join(map(str,row))+'|' for row in rows])


def pct(x):return '—' if x is None else f'{100*x:.2f}'
def interval(obj):return f"{pct(obj['estimate'])} [{pct(obj['ci95'][0])}, {pct(obj['ci95'][1])}]"


def main():
    assert read(OUT/'completion.json')['status']=='complete'
    budget=read(OUT/'budget_summary.json');appearance=read(OUT/'appearance_summary.json')
    protocol=read(OUT/'protocol.json')
    with (OUT/'appearance_per_image.csv').open(encoding='utf-8-sig') as f:per_image=list(csv.DictReader(f))
    with (OUT/'matching_sensitivity.csv').open(encoding='utf-8-sig') as f:sensitivity=list(csv.DictReader(f))
    labels=dict(clean='原图',global_dark='整图亮度×0.8',global_bright='整图亮度×1.2',global_warm='整图暖偏',global_cool='整图冷偏',
                background_dark='仅背景亮度×0.8',background_bright='仅背景亮度×1.2',background_warm='仅背景暖偏',background_cool='仅背景冷偏')
    predictions=read(OUT/'appearance_predictions.json')
    clean_records={(r['model'],r['domain'],r['file']):r for r in predictions if r['condition']=='clean'}
    transition_rows=[]
    for r in predictions:
        if r['condition']=='clean':continue
        clean=clean_records[r['model'],r['domain'],r['file']]
        ia=np.flatnonzero(np.asarray(clean['confidence'])>=.1);ib=np.flatnonzero(np.asarray(r['confidence'])>=.1)
        aa,bb=arrays(clean,ia),arrays(r,ib)
        pa=dict(pair(aa['box_iou'],.5));pb=dict(pair(bb['box_iou'],.5))
        for g,gt in enumerate(r['gt_classes']):
            a=int(ia[pa[g]]) if g in pa else None;b=int(ib[pb[g]]) if g in pb else None
            transition_rows.append(dict(model=r['model'],domain=r['domain'],file=r['file'],condition=r['condition'],gt_id=g,gt_class=gt,
                clean_pred=clean['pred_classes'][a] if a is not None else None,perturbed_pred=r['pred_classes'][b] if b is not None else None,
                clean_mask_iou=float(aa['mask_iou'][g,pa[g]]) if a is not None else None,
                perturbed_mask_iou=float(bb['mask_iou'][g,pb[g]]) if b is not None else None,
                clean_confidence=clean['confidence'][a] if a is not None else None,
                perturbed_confidence=r['confidence'][b] if b is not None else None))
    write_csv(OUT/'appearance_object_transitions.csv',transition_rows)
    lines=['# 同候选预算、共同实例掩膜与验证集外观扰动：成对诊断报告', '',
        '日期：2026-09-05。仅评价既有冻结 C0 和 M，不训练、不选新权重、不修改原数据。C0为从C出发额外训练30轮的原版；M为同起点、同预算的共享多尺度模型。', '',
        '## 1. 研究问题与结论摘要', '',
        '问题一：M在固定置信度下检出更多严格掩膜，是否仍能在相同候选数量与同一真实物体上成立？问题二：相同验证图片仅改变亮度或通道增益时，漏检、错类与轮廓会如何变化，新增融合是否改善稳定性？', '',
        '第一部分不支持M具有稳定轮廓优势：严格相同候选数量下，四种K仅净增1、1、1、2个IoU≥0.75掩膜；共同实例的平均掩膜IoU在四种预算下均降低。这与“只看固定conf时匹配数增加”形成区别。', '',
        '第二部分显示：实验室92个GT在全部条件下，两个模型的严格掩膜覆盖均维持90/92，但暖色通道扰动使原版4个正确对象变为错类，M发生6个对→错、1个错→对。公开943个GT上原版严格掩膜召回的下降范围为0.11—2.12个百分点，最大类别正确覆盖下降2.65个百分点。温和亮度/通道变化未复现真实换场景图像上的大幅崩溃，不能据此把其主因归结为亮度。背景范围和整图范围不同的扰动也不能视为相同剂量。', '',
        '## 2. 在计算之前固定的协议', '',
        f'- 协议保存时间（UTC）：{protocol["created_utc"]}。文件为同目录protocol.json，在读取新诊断结果之前写入；这是本地分析计划记录，不是公开预注册。',
        '- 主模型与对照的SHA256分别锁定，输入权重与原始图像/标签检查后保持不变。',
        '- 第一部分使用已保存的19张换背景图、152个真值的全部conf≥0.05且经过NMS的候选，不重新推理。先核对每张图的名称、图像哈希、标签哈希、GT类别序列与尺寸完全一致。',
        '- K固定为5、10、15、20，全部报告；主要读数预先设为严格同数量K=10时的掩膜IoU≥0.75召回变化，不事后挑选最优K。',
        '- 第二部分使用既有混合验证清单的全部72张图：公开36张、实验室36张；不因预测好坏挑图。图像均来自val，图片哈希无重复。它们此前参与过选模，属于验证诊断而非外部测试。',
        '- 两模型各评价9种输入，共1296次图片推理：原图、整图亮/暗/暖/冷、仅背景亮/暗/暖/冷。输入参数640，FP32，batch=1，GPU0，NMS IoU=0.7，max_det=300，候选池conf≥0.05，主要分析conf≥0.10。',
        '- 本次不计算原生mAP。所有召回均是当前多边形标注下的实例微平均，不能与类别宏平均Recall混用。若标签原文含加载器会合并的实例，本诊断保留原文逐行GT；图像中实例编号对应标签行序。', '',
        '## 3. 数学定义：配对、预算、共同实例与区间', '',
        '### 3.1 一对一配对', '',
        '先将IoU低于门槛的边排除，优先最大化匹配数量，再在同等数量下最大化总IoU。实现使用带未匹配虚拟列的线性分配：合法边分数B+IoU，虚拟边0，非法边−B，其中B=min(Ngt,Npred)+1。因为所有IoU的总增益不足B，所以增加一个合法匹配始终优先于改善已有匹配的IoU。',
        '该规则不使用类别或掩膜质量来选择共同实例的框对应。它与旧版仅最大匹配数量、优先尝试高IoU的算法不同；覆盖数量应相同，但具体对象—候选对应可能不同。本报告将旧算法作为敏感性检查，见第4.4节。',
        '已检查贪心易失败的竞争边、空预测、空GT、刚好达到阈值以及同匹配数量下总IoU择优的边界案例。', '',
        '### 3.2 候选数量', '',
        '同上限：每个模型每张图保留前min(K,Nmodel)个候选；实际数量可不同。严格同数量：同一图片两模型各保留前q=min(K,N_C0,N_M)个候选。按置信度降序稳定排序。后一种方法保证每图实际数量一致，但q依赖两模型输出，因此是一项诊断标准化，不是部署策略。候选池中没有的低分目标不在此比较中。', '',
        '### 3.3 共同真实实例与选择偏差', '',
        '先独立用框IoU≥0.5完成匹配，取两个模型匹配到的GT编号交集G。对每个g∈G，读取其对应预测掩膜与同一个GT掩膜的IoU，计算d_g=IoU_M−IoU_C0。共同实例均值为Σd_g/|G|。不对掩膜设置额外门槛，也不要求类别正确，以免人为挑选高质量轮廓。',
        '这一指标仍条件于“两模型均能用框定位”的对象，存在共同检出子集选择效应。因此同时报告全部GT上的掩膜召回、候选数和不同类别正确性组，不能仅靠共同实例均值评价总能力。框选取也可能不对应最高掩膜IoU，所测量的是固定几何候选的轮廓质量。', '',
        '### 3.4 图片簇成对bootstrap', '',
        '重复2000次，每次有放回抽取相同数量的图片，C0/M或原图/扰动始终使用同一批抽取索引；图片内实例保留在一起。召回差使用Σ匹配数差/ΣGT数，共同实例IoU差使用Σ实例IoU差/Σ共同实例数，取2.5%和97.5%分位数。seed=20260905。',
        '区间只反映当前固定模型与图片集合的经验变动，不包含训练种子不确定性。没有拍摄会话标识，若图片间相关，区间可能过窄；大量条件未做多重比较校正，均为探索性区间，不作正式显著性主张。极小类别组不报告区间推断。', '',
        '当所有抽样图片的某项成对变化都是0时，bootstrap区间退化为[0,0]，仅表示当前样本的该项阈值计数没有变化，不表示真实总体风险为0；连续IoU仍可能变化，见全GT质量差。', '',
        '## 4. 第一部分结果', '', '### 4.1 相同上限与严格相同数量', '']
    rows=[]
    for r in budget:
        a,b=r['C0'],r['M']
        rows.append(['同上限' if r['mode']=='cap' else '严格同数量',r['K'],f"{a['candidates']} / {b['candidates']}",
            f"{a['box50']} / {b['box50']}",f"{a['mask50']} / {b['mask50']}",f"{a['mask75']} / {b['mask75']}",interval(r['paired_delta']['mask75'])])
    lines += [table(['预算','K','候选C0/M','框≥0.5 C0/M','掩膜≥0.5 C0/M','掩膜≥0.75 C0/M','严格掩膜召回差百分点[95%区间]'],rows),'',
        '### 4.2 共同实例的掩膜质量', '', '下表IoU均值以百分数表示，差值为百分点。', '']
    rows=[]
    for r in budget:
        c=r['common']['all']
        rows.append([r['mode'],r['K'],c['count'],pct(c['C0_mean']),pct(c['M_mean']),interval(c['delta'])])
    lines += [table(['预算','K','共同GT数','C0平均IoU','M平均IoU','M−C0[图片bootstrap区间]'],rows),'',
        '### 4.3 K=10严格同数量：类别正确性分组', '',
        '分组先依据上述框匹配，再看材料类别，不重新按类别找更有利的候选。两模型都错也可能预测为不同错误类别。以下分组仅描述现有共同实例，小组不作统计推断。', '']
    r=next(r for r in budget if r['mode']=='equal' and r['K']==10)
    rows=[]
    for key,name in [('11','两者都正确'),('10','C0对、M错'),('01','C0错、M对'),('00','两者都错误')]:
        c=r['common'][key];rows.append([name,c['count'],pct(c['C0_mean']),pct(c['M_mean']),pct(c['delta']['estimate'])])
    lines += [table(['分组','共同GT','C0平均IoU','M平均IoU','差值百分点'],rows),'', '### 4.4 配对规则敏感性', '']
    rows=[]
    for k in [5,10,15,20]:
        for matcher in ['cardinality_then_iou','legacy_cardinality']:
            selected=[r for r in sensitivity if r['mode']=='equal' and int(r['K'])==k and r['matcher']==matcher]
            n=sum(int(r['common']) for r in selected);delta=sum(float(r['sum_delta']) for r in selected)
            rows.append([k,matcher,n,pct(delta/n if n else None)])
    lines += [table(['严格同数量K','匹配规则','共同GT数','共同掩膜IoU差百分点'],rows),'',
        '对应原始文件：budget_per_image.csv、common_objects.csv、matching_sensitivity.csv、budget_summary.json。共同实例表保留图片、GT行号、类别、两个IoU、正确性分组，便于人工复核。', '',
        '## 5. 第二部分扰动定义与不变性检查', '',
        '亮度条件分别将uint8 sRGB通道乘0.8或1.2；暖偏B/G/R乘[0.9,1,1.1]，冷偏乘[1.1,1,0.9]。这是可复现的数字亮度/通道扰动，不是线性光照渲染、真实色温模拟或新场景合成。未同时改变对比度、纹理、几何或遮挡，以减少因素混杂。',
        '仅背景条件使用全部已标注前景并集，7×7膨胀保护约3像素，外围12像素距离过渡。保护区域最后逐像素恢复原图。没有标签的物体可能被当成背景，因此“背景”仅相对于当前标注；透明物体掩膜内的背景也被保护，不模拟透射和反射变化。',
        '原图条件逐像素一致、仅背景条件前景像素一致均在运行中断言；模型权重以及72张源图片和标签的SHA256在评价后核对未变。图像以内存数组推理，避免JPEG重编码改变目标像素。',
        '整图与仅背景采用相同乘数，但受影响像素数、亮度裁剪和局部颜色不同，不能通过“整图下降−背景下降”得到目标外观的独立因果贡献。每图保存changed_fraction、mean_abs_change、clipped_channel_fraction、foreground_change，便于审查实际扰动程度。', '',
        '## 6. 全部验证条件结果', '',
        'conf固定0.10。GT和数量从原始多边形逐行计算；“类别正确覆盖”=框IoU≥0.5固定匹配且类别正确的数量/全部GT，不是原生类别宏平均Recall。掩膜覆盖独立匹配。', '']
    for domain in ['lab','public']:
        lines += ['### '+('实验室验证36张' if domain=='lab' else '公开验证子集36张'), '']
        rows=[]
        for r in appearance:
            if r['domain']!=domain:continue
            t=r['totals'];n=t['gt']
            rows.append([r['model'],labels[r['condition']],n,t['candidates'],pct(t['box50']/n),pct(t['mask50']/n),pct(t['mask75']/n),pct(t['box_correct']/n),t['box_extra']])
        lines += [table(['模型','条件','GT','候选','框覆盖%','掩膜≥0.5%','掩膜≥0.75%','类别正确覆盖%','未匹配候选框'],rows),'']
    lines += ['## 7. 成对变化：漏检、错类、轮廓和鲁棒性', '',
        '“新增漏匹配”只统计原图已框匹配、扰动后失去匹配的GT；“新增检出”为反方向变化。类别翻转仅在原图/扰动均框匹配的GT交集统计，不把漏检伪装为类别不变。',
        '两次推理按同一GT编号关联，但各自候选独立匹配；拥挤区域可能发生候选重新对应，所以“类别翻转”描述最终匹配给该GT的类别变化，不证明是同一个网络位置的分类分数翻转。逐GT对应、掩膜IoU与置信度保存于appearance_object_transitions.csv。',
        '全GT质量变化：用框匹配选定每个GT对应的预测掩膜，未框匹配时置0，平均其掩膜IoU变化。这是包含定位丢失的辅助分数，不是mAP或纯边界质量。', '']
    for domain in ['lab','public']:
        lines += ['### '+domain+'：扰动−各自原图', '']
        rows=[]
        for r in appearance:
            if r['domain']!=domain or r['condition']=='clean':continue
            t=r['totals'];d=r['paired_changes']
            rows.append([r['model'],labels[r['condition']],f"{t['lost']} / {t['gained']}",f"{t['class_flips']} / {t['common']}",
                f"{t['correct_to_wrong']} / {t['wrong_to_correct']}",interval(d['mask75']),interval(d['box_correct']),interval(d['all_gt_quality'])])
        lines += [table(['模型','条件','新增漏匹配/新增检出','类别翻转/共同GT','对→错/错→对','严格掩膜召回差pp[区间]','类别正确覆盖差pp[区间]','全GT质量差pp[区间]'],rows),'']
    # Difference of paired changes, same image sampled across all four cells.
    cross=[]
    for domain in ['lab','public']:
        for condition in labels:
            if condition=='clean':continue
            parts={}
            for model in ['C0','M']:
                for cond in ['clean',condition]:
                    parts[model,cond]=[r for r in per_image if (r['model'],r['domain'],r['condition'])==(model,domain,cond)]
            a=parts['C0','clean'];b=parts['C0',condition];c=parts['M','clean'];d=parts['M',condition]
            assert [r['file'] for r in a]==[r['file'] for r in b]==[r['file'] for r in c]==[r['file'] for r in d]
            obj=dict(domain=domain,condition=condition)
            for key in ['mask75','box_correct']:
                obj[key]=paired_interval([float(dd[key])-float(cc[key])-float(bb[key])+float(aa[key]) for aa,bb,cc,dd in zip(a,b,c,d)], [float(r['gt']) for r in a])
            cross.append(obj)
    save(OUT/'robustness_difference_of_changes.json',cross)
    lines += ['### 模型鲁棒性差异：不能只比较扰动后的绝对分数', '',
        '定义D=(M扰动−M原图)−(C0扰动−C0原图)。D>0表示M在该指标上的扰动影响更有利，D<0则相反；不是因果归因于某一参数。下面按同图片对四个值一起重采样。', '',
        table(['域','条件','严格掩膜D百分点[区间]','类别正确覆盖D百分点[区间]'],
              [[r['domain'],labels[r['condition']],interval(r['mask75']),interval(r['box_correct'])] for r in cross]), '',
        '## 8. 解读和后续方向', '',
        '第一部分已削弱“共享融合提升了轮廓，只是分类拖后腿”的假设。严格拉齐候选数量后覆盖增益很小，共同实例轮廓还更差，因此当前不应直接以M为基础追加边界模块，或声称已经验证了多尺度几何收益。',
        '第二部分实测更明确地指向“部分材料判断对颜色变化敏感”，而非“温和亮度变化导致大量物体消失”。原实验室全部条件均维持90个合格框和90个IoU≥0.75掩膜；这也是容易验证集合的阈值天花板，不能以阈值召回不变替代连续轮廓比较。暖偏下C0类别正确覆盖从97.83%降至93.48%，M从92.39%降至86.96%，可作为后续颜色稳定性研究的开发证据。',
        '逐GT核对发现，实验室暖偏条件下C0的4次对→错包括纸板→砖块2次、泡沫→瓷砖1次、玻璃→硬塑料1次。M的6次对→错包括瓷砖→石膏板3次、瓷砖→砖块1次、泡沫→瓷砖2次，另有纸板由错判砖块恢复正确1次。这些是本次匹配输出的具体变化，不代表这些类别总体必然对颜色不稳。',
        '公开验证子集的变化总体较小但并非完全不敏感。C0仅背景变暗时严格掩膜覆盖由805/943降为785/943（−2.12个百分点），整图冷偏时类别正确覆盖由881/943降至856/943（−2.65个百分点）。M在若干公开条件下掩膜覆盖降幅较小，但其他条件和分类指标并不一致，而且其原始基线分数不同，不能称为全面鲁棒性提升。',
        '这些温和扰动未复现真实换场景数据的严重下降。既不能认定光照是主因，也不能排除更强光照、背景纹理、透明物体反射、遮挡、物体身份或尺度等尚未受控的因素。若需要继续，先在既有失败图中核对真实GT与预测、背景/目标比例和类别映射，或用合理颜色增强做小型独立验证；当前没有证据要求马上追加更复杂网络。',
        '若后续训练增强，应先做原版＋单项增强对照，保持其他训练与选权设置一致；本轮没有训练或证明增强有效。不应在这批诊断结果上继续挑选最佳阈值、扰动强度或checkpoint。', '',
        '## 9. 复核材料与限制', '',
        '- protocol.json：运行前固定模型、72张验证图及哈希、全部条件、主要读数和区间方法。',
        '- appearance_predictions.json：1296次推理的GT/预测类别、置信度、框与掩膜IoU矩阵以及解码输入哈希。',
        '- appearance_per_image.csv、appearance_summary.json：全部逐图计数、扰动程度和分域汇总。',
        '- appearance_object_transitions.csv：逐GT原图/扰动对应类别、置信度与掩膜IoU，漏匹配明确留空。',
        '- robustness_difference_of_changes.json：两模型成对扰动影响差。',
        '- preview_*.png：每域固定首图的原图及8个扰动预览，仅用于输入检查；预览缩放，原始推理用内存原尺寸图。',
        '- completion.json：完成及源文件/权重不变记录。',
        '- audit.json：100个3×3随机矩阵的穷举最优配对校验，1296条预测完整性，原图输入成对哈希一致，验证与混合训练无完全相同图像，未触及300候选上限；验证GT为公开943、实验室92，未见完全重复标签行。',
        '- 执行记录：首次汇总遇到NumPy整数不能JSON序列化，1296次预测与CSV已保存；修复类型转换后由原CSV重建汇总，没有重复推理或改变条件。',
        '- 最大单图通道裁剪比例约10.20%，亮度增益作用在8位sRGB上可能造成高亮截断；其逐图值已记录。背景扰动前景像素变化的全量最大值为0，不只依据预览判断。',
        '- 复现脚本：paper_experiments/scripts/diagnose_budget_appearance.py（拒绝覆盖输出目录）；report_budget_appearance.py（由已有结果汇总，不调用训练）。',
        '- bootstrap未覆盖同物体/会话相关性、模型训练种子和新场景抽样；共同检出指标有条件选择偏差；所有结果为开发诊断。', '']
    report=ROOT/'paper_experiments/docs/budget_appearance_diagnosis_20260905_zh.md'
    report.write_text('\n'.join(lines),encoding='utf-8')
    previous=0
    for line in report.read_text(encoding='utf-8').splitlines():
        if line.startswith('|') and line.endswith('|'):
            columns=line.count('|')
            assert previous in [0,columns],line
            previous=columns
        else:previous=0
    # Compact model-visible summary, complete values remain in report.
    print('BUDGET equalK10',json.dumps(next(r for r in budget if (r['mode'],r['K'])==('equal',10)),ensure_ascii=False))
    for r in appearance:
        if r['condition']=='clean':continue
        print(r['domain'],r['model'],r['condition'],'mask75 delta',pct(r['paired_changes']['mask75']['estimate']),
              'class correct delta',pct(r['paired_changes']['box_correct']['estimate']),'lost',r['totals']['lost'],'flip',r['totals']['class_flips'])
    print(report)


if __name__=='__main__':main()
