"""Build the val-only audit report and a V3 calibration manifest, without API use."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from wastekg.llm.pure_qwen_prompt import SYSTEM_PROMPT_V3,USER_PROMPT_V3,RESPONSE_SCHEMA_VERSION

OUT=ROOT/'artifacts/threshold_reconfirmation_val_20260927'
DOC=ROOT/'paper_experiments/docs/三阈值重新确认与证据边界_20260927.md'
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def pct(v): return f'{100*v:.2f}%' if v is not None else '未定义'
def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','|'+'|'.join(['---']*len(headers))+'|']+['| '+' | '.join(map(str,r))+' |' for r in rows])

def main():
    result=read(OUT/'result.json'); variants=result['variants']
    original=variants['public_original']; nms=variants['public_mask_nms080']
    # Reproduce the already published Tp evidence before making a recommendation.
    previous=read(ROOT/'artifacts/waste10_full_C_validation_thresholds_20260923/public_summary.json')
    for row in original['tp_curve']:
        expected=previous['threshold_totals'][str(row['tp'])]
        assert all(row[k]==expected[k] for k in ('candidates','matched','gt'))
    source_path=ROOT/'artifacts/waste10_full_C_vlm_probability_recalibration_20260923/manifest.json'
    source=read(source_path)
    bridge_root=ROOT/'artifacts/pure_qwen_v3_prompt_bridge_val_20260927'
    bridge=read(bridge_root/'manifest.json')
    assert bridge['system']==SYSTEM_PROMPT_V3 and bridge['user']==USER_PROMPT_V3
    source_by_id={x['id']:x for x in source['items']}
    assert len(source_by_id)==700
    for item in source['items']:
        assert len(item['paths'])==2
        assert [hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in item['paths']]==item['hashes']
    for item in bridge['items']:
        assert item['hashes']==source_by_id[item['id']]['hashes']
    v3=dict(source)
    v3.update(status='prepared_only_no_new_API_calls',purpose='complete frozen 700-candidate probability sample under V3; validation only',
              response_schema_version=RESPONSE_SCHEMA_VERSION,system=SYSTEM_PROMPT_V3,user=USER_PROMPT_V3,
              source_manifest=str(source_path),source_manifest_sha256=hashlib.sha256(source_path.read_bytes()).hexdigest())
    (OUT/'manifest_v3_700.json').write_text(json.dumps(v3,ensure_ascii=False,indent=2),encoding='utf-8')
    bridge_run=read(bridge_root/'run/result.json')
    bridge_ids={x['id'] for x in bridge_run['items']}
    assert bridge_ids<={x['id'] for x in source['items']}
    plan=dict(total=700,existing_v3_records=len(bridge_ids),missing_first_requests=700-len(bridge_ids),
              existing_valid=sum(bool(x.get('vlm_response_valid')) for x in bridge_run['items']),
              policy='Preserve existing failures as failures; do not selectively retry or replace by V1.',
              API_calls_this_audit=0,prepared_manifest='manifest_v3_700.json')
    (OUT/'v3_evidence_gap.json').write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    parts=[r'''# 三阈值重新确认与证据边界

日期：2026-09-27。只读取公开val、实验室val和验证候选的历史响应；本次不读取test，不训练，不新增API请求。

## 1. 结论先行

**可以复核支持 Tp=0.02；不能把 Tr=0.40、Ta=0.80 同时重新宣布为经过完整候选与V3验证的最终最优值。**

当前保留 0.02 / 0.40 / 0.80 作为冻结比较基线，不改正式入口。Tp有完整两域验证依据；Tr、Ta是历史开发工作点。新掩膜NMS 0.80仍是探索方案，不能因为test结果更好便直接纳入当前基线。若最终采用NMS，应将其作为另一套完整配置，在相同验证总体上标定。

这一判断不是认为VLM没有价值，而是防止把“定位有效时的类别确认精度”错误地用作“所有自动输出的精度”，以及将历史V1响应当作V3标定数据。

## 2. 固定定义与评价口径

模型C权重SHA256：76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79。输入640；原框NMS IoU=0.70，max_det=300；10类别；不进行尺寸、边缘或GT质量筛选。当前入口要求阈值显式传入。

记 c_i 为YOLO置信度，A_i为有效VLM响应且Top-1与YOLO类别相同的标记。运行规则为：

\[
Z_i=\mathbf 1(c_i\ge T_a)+\mathbf 1(T_r\le c_i<T_a)A_i.
\]

两个区间互斥，因此Z_i只取0或1。小于Tp的候选丢弃；Tp至Tr仅记录待复核；Tr至Ta调用VLM；大于等于Ta直接接受。GT不参与在线路由；不使用decision，也不自动改类别。

离线使用类别无关的一对一掩膜IoU≥0.50匹配，每个GT与预测最多匹配一次。固定Tp配对得到每个候选的L_i（定位有效）和Y_i（定位有效且类别正确）标签。固定配对方便追踪拒绝的是什么候选；正式输出集比较应再用同一规则对最终集合重新配对。两者不能混用。本轮联合政策网格是固定配对诊断，直通分支另提供最终集合重新配对结果。

本轮明确固定预测顺序为置信度降序、同分按候选编号，GT采用原缓存顺序。最大匹配未使用类别优化，但并非唯一的分类正确性分配；改变GT/候选顺序可能改变多重可行匹配的类别归属。其结果不能冒充官方COCO mask AP。

## 3. Tp：先说明允许损失多少，再从网格选择

G_d是域d的GT总数，M_d(t)是阈值t以上候选的一对一匹配数，参考下限t_0=0.01。沿用已有开发容忍预算：公开val最多少匹配206个GT，实验室val不允许额外少匹配。这分别对应 floor(20608×0.01) 与 floor(92×0.01)。

\[
T_p=\max\{t\in\mathcal T: M_d(0.01)-M_d(t)\le B_d,\ \forall d\}.
\]

这里B_d是上述整数预算，集合T为实际测试网格。最大阈值用于减少极弱候选；1个百分点是研究者的容忍选择，不能写成自然定律或统计推导出的最优预算。该选择仅相对于0.01缓存有效，不保证保留全部真实目标。
''']
    parts.append(table(['Tp','候选N','匹配M','相对0.01少匹配','≤206个预算'],[[r['tp'],r['candidates'],r['matched'],r['lost_vs_001'],'是' if r['eligible'] else '否'] for r in original['tp_curve']]))
    parts.append(r'''
0.02减少4,821个候选、少匹配139个；0.03少匹配220个，超过206。实验室两者都匹配90/92个。故当前配置下Tp=0.02可保留。由于Tr远高于Tp，将Tp从0.01改到0.02不会减少中置信API调用，只减少候选存储和待处理量。

## 4. Ta：0.80是取舍，不能声称达到95%总体精度

以下完全来自公开val所有候选，不先筛定位有效项。分子为该直通集合重新配对后定位且分类正确数，分母为直通输出总数。
''')
    parts.append(table(['Ta','直通输出数','定位且类别正确','端到端直通精度'],[[r['ta'],r['candidates'],r['correct'],pct(r['precision_rematched'])] for r in original['direct_curve']]))
    parts.append(r'''
0.80得到13,113/13,905=94.30%；0.85得到11,519/11,999=96.00%。提高Ta会将0.80至0.85的1,906项改为调用VLM，不能把额外调用本身当作提升。该段候选单独重新配对的精度也不能由两个集合正确数相减推得，因为GT归属可能改变。

如果研究事先要求“直通分支验证点精度至少95%”，则测试网格中0.85是最小满足值；但这是条件结论，并不证明整个三阈值系统达到95%，更不证明是95%置信下限。本次不为产生一个新阈值而临时新增95%硬目标。

0.80有低调用量的理由，但是否优于0.85，需要比较VLM复核0.80—0.85时拦截多少错误、损失多少正确候选，以及增加多少调用。单看高置信分支无法选择整个系统的Ta。

## 5. Tr：重新纳入定位失败后，历史高精度不代表总体

历史概率样本在七个置信层各取100项，包含所有尺寸和定位失败项。本轮重新计算Top-1同类确认，忽略旧decision字段；非法响应算未确认。下表为原前端各层的真实样本计数，采用一致的固定Tp配对。
''')
    parts.append(table(['区间','样本','原正确','VLM确认','确认正确','端到端确认精度','原正确被拒绝'],[[r['band'],r['sample'],r['original_correct'],r['accepted'],r['accepted_correct'],pct(r['precision']),r['correct_rejected']] for r in original['bins']]))
    parts.append(r'''
例如0.40—0.50内，51项被确认，其中25项定位且类别正确，接受精度为25/51=49.02%。这25个定位有效且确认项恰好都分类正确，条件语义精度是25/25=100%；不能用后一个数表示全部51个自动输出的正确性。

0.30—0.40层100项调用只有13项正确自动输出，45项被确认，其余32个确认项在当前固定配对中错误。这支持暂不盲目降低Tr，但并不数学上唯一确定Tr=0.40。0.50—0.60表现也并不单调；不能捏造一个清晰拐点。

## 6. 同一总体上的政策网格

各置信层总体数N_h不同，等量100项样本直接相加并不能还原实际总体。本轮按各层样本比例估计计数：

\[
\widehat A=\sum_h N_h\frac{a_h}{n_h},\qquad
\widehat T= T_{direct}+\sum_h N_h\frac{b_h}{n_h},\qquad
\widehat K=N_{direct}+\widehat A.
\]

n_h为该层样本数，a_h为确认数，b_h为确认且正确数。加入NMS时，用该层去重后的准确总体数和样本存活数。这是抽样数量还原，不是对精度、成本、覆盖率添加主观权重。

\[
\widehat P=\widehat T/\widehat K,\qquad
\Delta T@K=\widehat T-T_{YOLO@round(\widehat K)}.
\]

纯YOLO按相同候选池的置信度取相同输出量，使用同一固定配对标签。该诊断是估计值，不能作为最终集合重匹配的精确计数，也不是V3结果。
''')
    selected={(.3,.8),(.4,.7),(.4,.8),(.4,.85),(.4,.9),(.6,.85),(.7,.85),(.8,.85)}
    for label,variant in [('原前端，历史V1 Top-1复算',original),('探索性掩膜NMS 0.80，历史V1 Top-1复算',nms)]:
        parts.append('### '+label)
        parts.append(table(['Tr—Ta','调用候选数','自动输出估计','联合精度估计','同量YOLO','新增正确估计'],[[f"{r['tr']:.2f}—{r['ta']:.2f}",r['calls'],f"{r['outputs']:.2f}",pct(r['precision']),pct(r['same_k_yolo_precision']),f"{r['delta_correct_fixed']:+.2f}"] for r in variant['policies'] if (r['tr'],r['ta']) in selected]))
    parts.append(r'''
这些数是validation，不是上轮test结果。两者样本构成不同，不能拿本轮84.20%与上轮test的92.96%直接计算增减。本轮0.40—0.80对照不足以支持“在完整验证总体中优于同量纯YOLO”。提高Ta到0.85或0.90也未自动解决问题。少数较窄区间有正点估计，但它们来自同一网格搜索，不能只挑最大的值宣布最佳，也不能强行拓宽一个数据不支持的区间。

## 7. 掩膜NMS之后Tp是否变化
''')
    parts.append(table(['Tp','去重候选数','匹配GT数','相对去重后0.01少匹配'],[[r['tp'],r['candidates'],r['matched'],r['lost_vs_001']] for r in nms['tp_curve']]))
    parts.append(r'''
在相同206个公开域预算下，NMS之后0.02少匹配138个，0.03少匹配219个，所以Tp仍为0.02。这个比较先固定NMS，再改变Tp，不混用两种前端作为阈值参考基线。

上一轮“召回损失≤0.10个百分点”是看到NMS网格后给出的说明，不是事前选择约束。本轮已在原审计文档更正。NMS IoU是额外超参数，即使它不是置信度路由阈值，也不能被隐去后宣称系统总共只有三个参数。

## 8. 科学选择Tr和Ta到底需要什么

选择性确认是在准确度、正确覆盖与调用成本之间作取舍。仅要求“越准确越好”会导向几乎不接受；仅要求“正确输出越多越好”会导向尽量全部接受。没有取舍目标时，数据无法产生唯一最优区间。

可以采用无加权和的约束优化：先由应用确定可接受的错误比例r_max与调用预算B，再最大化正确GT覆盖。

\[
\max_{T_r<T_a}\; T(T_r,T_a)/G
\quad\text{s.t.}\quad
1-P(T_r,T_a)\le r_{max},\quad Q(T_r,T_a)\le B.
\]

T是最终集合重新配对后正确输出数；G是所有GT数；P=T/K，其中K是全部自动输出数；Q是需要VLM的候选数。失败请求仍属于Q，未确认项保留为待复核。若多个配置同样满足目标，再依次选调用少、结构简单的方案。无VLM纯YOLO必须同时列作对照，允许结果表明当前VLM不值得增加调用。

若暂时不想设r_max与B，则报告各配置的精度、覆盖、调用量和非劣解集合，不宣称某个数字由数学唯一推出。对最终候选池不能先按GT排除定位失败项；GT只用于离线评价。

在本项目中，固定模型及前处理后使用验证集调参、冻结后再测泛化，是必要步骤。但同一批已反复查看的val只能叫开发调参；反复选择的最佳点估计有乐观偏差。V3版本改变后须真实复测，旧V1缓存只能帮助规划区间，不能代替新提示词实验。

## 9. V3证据缺口和已准备的下一步

现有V3只有0.40—0.80的100项，且优先不同图像，属于提示词版本桥接。它不是覆盖所有候选区间的概率标定。不能把V3的26/27=96.30%条件精度写成全区间确认精度；其包含定位失败的确认精度为26/44=59.09%。

本轮已核验冻结700项概率样本共1,400个双图文件的SHA256，生成同一概率样本的V3 manifest，覆盖0.30—0.90七层，不根据GT正误或VLM结果挑选。既有100项来自这700项的子集，因此补全余下600项后可以恢复原概率设计；现有12项失败保留失败，不为提高结果单独重试。新API尚未调用。新的覆盖范围仍不支持外推到0.30以下或0.90以上。

应在查看新增V3结果前固定前端方案、比较网格和取舍目标；V3完成后评估同量YOLO对照。若仍没有收益，应接受结论并保留不调用VLM的可用基线，不能继续用test挑区间。

## 10. 当前能写入论文的结论

“候选下限依据两域验证集定位召回损失预算确定为0.02。复核下限0.40与自动接受下限0.80保留为既有开发配置；其早期选择依据来自定位有效的分层样本，尚不足以证明在完整候选总体及当前V3提示词下最优。本研究分别报告条件语义确认精度、端到端自动输出精度、正确覆盖与调用量，不将条件精度作为总体性能保证。”

不能写成：“本轮重新证明0.02、0.40、0.80为科学最优阈值”，或“掩膜去重后最终阈值已冻结验证”。本次未改变正式运行配置。

## 11. 方法依据与复现

- SelectiveNet将选择性预测表述为风险与覆盖之间的取舍；它支持本项目的评价框架，不提供可直接照搬的0.40或0.80：[Geifman & El-Yaniv, ICML 2019](https://proceedings.mlr.press/v97/geifman19a.html)。
- 阈值取决于应用目标，应在开发/验证数据上调整，并避免在相同数据上作无偏性能声明：[scikit-learn阈值调优官方文档](https://scikit-learn.org/stable/modules/classification_threshold.html)。

源数据：artifacts/waste10_full_C_validation_thresholds_20260923/ 下公开与实验室cache；artifacts/waste10_full_C_vlm_probability_recalibration_20260923/ 下manifest与qwen_replay_final/result.json。

本轮产物：artifacts/threshold_reconfirmation_val_20260927/result.json、各CSV网格、manifest_v3_700.json、v3_evidence_gap.json。代码：paper_experiments/scripts/reconfirm_thresholds_val_20260927.py 与 report_threshold_reconfirmation_20260927.py。

结果中的Pareto标记仅相对于列出的历史VLM政策网格，不包括所有连续阈值，也不是最终筛选依据。未对网格最大值提供选择后置信保证。
''')
    DOC.write_text('\n\n'.join(parts),encoding='utf-8')
    print(json.dumps(dict(report=str(DOC),v3_gap=plan,checks='Tp counts reproduce published validation counts; 1400 image hashes verified'),ensure_ascii=False,indent=2))

if __name__=='__main__': main()
