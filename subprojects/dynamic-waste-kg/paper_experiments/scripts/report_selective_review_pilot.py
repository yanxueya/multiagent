"""Render the frozen pilot evidence, including negative and same-coverage findings."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'artifacts/selective_review_natural6_20260914'

def main():
    s=json.loads((OUT/'summary.json').read_text(encoding='utf-8'))
    m=json.loads((OUT/'manifest.json').read_text(encoding='utf-8'))
    names={'YOLO_conf030':'YOLO阈值0.30','YOLO_conf085':'YOLO阈值0.85','all_review':'全量复核','selective_030_085':'选择性复核0.30/0.85'}
    lines=['# 选择性语义复核：自然候选6图开发小试','',
      '结论：在本批6张开发图片上，选择性复核比全量复核少调用68.1%，并保留更多正确候选；但同样接受96项时，YOLO单独排序为95对1错，选择性复核为93对3错。因此本轮尚未证明VLM带来超越YOLO置信度筛选的净收益，不据此冻结路由阈值或扩大正式部署。该相同覆盖率比较是开发集事后诊断，下一批需独立确认。','',
      '本轮固定公开val与实验室val各3张，按种子和文件名哈希排序取样，不使用类别、置信度或正确性选图；保留全部候选。域配比为实验设计，不代表部署分布。只调用Qwen、仅类别名；未训练YOLO或融合模型。', '',
      '## 1. 实验口径','',
      '三种方法使用同一批候选：YOLO单独按置信度接受；全量复核对全部候选调用VLM，只有supported且同意YOLO才接受；选择性复核在C≥0.85时直接接受，在0.30≤C<0.85时调用并按同一规则裁决，其余待复核。全量复核不自动改类，所以本实验验证调用路由，不是全面交给VLM重新分类。', '',
      '固定C-60、imgsz=640、rect=False、batch=1、NMS IoU=0.7、conf底线0.05、max_det=100。实际采用方形输入，与此前rect/batch设置不同，不直接合并旧评价数字；本轮各对照内部完全一致。候选原图标记与扩边30%裁剪共同发送；最长边限制分别1600/1024，不放大，不向VLM透露预测类别、置信度或GT。', '',
      '正确候选定义为：在全部冻结候选中通过类别无关的一对一mask IoU≥0.5配对，且YOLO类别等于该GT。未匹配候选按本评价为错误，可能包括定位不足、重复或误检，不全是材料误判。IoU在640×640 polygon栅格上计算。配对在阈值扫描前固定，不是对每个接受集合重新算COCO AP。异类GT重叠≥0.8时保留争议状态，不强行判对错。', '',
      '## 2. 图片与候选','', '|图像|域|GT|全部候选|mask匹配数|', '|---|---|---:|---:|---:|']
    for im in m['images']: lines.append(f"|{im['id']}|{im['domain']}|{im['gt_count']}|{im['candidate_count']}|{im['mask_matches']}|")
    lines+=['',f"总候选{s['fixed'][0]['candidates']}；标签争议{s['label_unknown']}；API状态：{s['response_counts']}。各候选均记录调用，不自动重试；失败计入待复核并单列，不能视为成功的语义拦截。",'',
            '## 3. 固定阈值结果','', '|方案|接受数|正确接受|错误接受|覆盖率|接受错误率（已知标签）|调用数|调用失败|','|---|---:|---:|---:|---:|---:|---:|---:|']
    def pct(value): return 'NA' if value is None else f'{value:.2%}'
    for r in s['fixed']:
        lines.append(f"|{names[r['name']]}|{r['accepted']}|{r['accepted_correct']}|{r['accepted_wrong']}|{pct(r['coverage'])}|{pct(r['accepted_error_rate_known'])}|{r['vlm_calls']}|{r['vlm_failures_in_route']}|")
    lines+=['','|方案|正确候选转复核|错误候选未接受|接受的未匹配候选|接受的已匹配错类候选|','|---|---:|---:|---:|---:|']
    for r in s['fixed']: lines.append(f"|{names[r['name']]}|{r['correct_deferred']}|{r['wrong_deferred']}|{r['accepted_unmatched']}|{r['accepted_matched_wrong_class']}|")
    lines+=['','## 4. 相同接受数量的YOLO对照','',
            '下表只作同开发数据的事后诊断：将YOLO置信度排序，取与相应复核方案相同数量的候选。阈值不是独立验证得到，不能冻结或用作测试结论。检查相同覆盖率能避免把少接受目标造成的错误减少误认为VLM收益。','',
            '|参照|YOLO事后阈值|接受数|正确接受|错误接受|数量完全相同|','|---|---:|---:|---:|---:|---|']
    for r in s['same_coverage_diagnostic']: lines.append(f"|{r['name']}|{r['posthoc_cutoff']:.6f}|{r['accepted']}|{r['accepted_correct']}|{r['accepted_wrong']}|{r['exact_count_match']}|")
    lines+=['','## 5. 域与图像分解','', '|域|方案|接受|正确接受|错误接受|调用|','|---|---|---:|---:|---:|---:|']
    for domain,rs in s['by_domain'].items():
        for r in rs: lines.append(f"|{domain}|{names[r['name']]}|{r['accepted']}|{r['accepted_correct']}|{r['accepted_wrong']}|{r['vlm_calls']}|")
    lines+=['','|图像|方案|接受|错误接受|调用|','|---|---|---:|---:|---:|']
    for ident,rs in s['by_image'].items():
        for r in rs:
            if r['name'] in ('all_review','selective_030_085'): lines.append(f"|{ident}|{names[r['name']]}|{r['accepted']}|{r['accepted_wrong']}|{r['vlm_calls']}|")
    lines+=['','## 6. 调用与可复现性','',
            '本轮为比较方案实际调用全量候选。选择性调用数量、token与耗时总和是从相同缓存子集离线计算，表示按规则运行的需求，不表示本轮已经少付了对应费用。三个并发请求的运行墙钟时间不等于各HTTP耗时之和；不能据此宣称在线端到端加速倍数。','',
            '|方案|路由调用数|返回token合计|HTTP耗时串行求和（秒）|','|---|---:|---:|---:|']
    for r in s['fixed']:
        if r['vlm_calls']: lines.append(f"|{names[r['name']]}|{r['vlm_calls']}|{r['tokens_sum']}|{r['serial_http_seconds_sum']:.2f}|")
    lines+=['','## 7. 结论使用边界','',
            '该6图小试用于验证流程与发现代价，不能证明跨场景泛化或统计显著性。公开图中拥挤场景可能贡献大量候选，不能把144个实例当作144个独立场景。没有对这些6图进一步清洗至人工金标准；既有公开标签的不完整与类别冲突检测遗漏仍会影响结果。', '',
            '目前只在开发数据离线扫描阈值并保存grid；不从同一批结果挑最佳阈值后宣称最终性能。若VLM不能在相近覆盖率下降低错误率，不能仅凭调用量较小声称选择性复核成功。', '',
            '本批116个GT中112个达到mask配对条件，110个同时类别正确；已配对错类仅2项（其中1项低于0.30）。因此当前样本主要检验多余或定位不足候选的处理，而不足以精确估计语义错类纠正能力。YOLO_conf030接受17个错误中16个未匹配；选择性接受的3个错误全部未匹配。不能把上述差额全部解释为材料识别提升。', '',
            '下一步优先审查选择性仍接受的3个未匹配候选，以及被VLM拒绝却被同覆盖率YOLO保留的候选，核对是重复/定位问题、标签遗漏还是语义误判。复用缓存，不继续调整提示词，也不把事后阈值0.7795作为最终参数。', '',
            '脚本：paper_experiments/scripts/run_selective_review_pilot.py（prepare/run/summarize）；报告生成：report_selective_review_pilot.py。产物：artifacts/selective_review_natural6_20260914/。selection.json在推理前固定图片；manifest.json冻结权重/参数/提示词/输入哈希；responses保存原始返回；summary.json包含逐候选、逐图、分域、相同覆盖率与阈值网格统计。']
    target=ROOT/'paper_experiments/docs/selective_review_natural6_results_20260914_zh.md'
    target.write_text('\n'.join(lines)+'\n',encoding='utf-8'); print(target)
if __name__=='__main__': main()
