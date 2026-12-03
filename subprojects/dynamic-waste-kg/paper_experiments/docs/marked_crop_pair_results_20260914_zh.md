# 裁剪目标标记配对试验：面向完整实例识别的评价

目标：尽可能多地保留定位匹配且类别正确的建筑垃圾实例，为后续动作提供可审查感知输入。本实验不验证实际抓取成功。

## 设置与边界

冻结C、640输入、NMS IoU 0.7、候选上限100、0.05底线、0.30/0.85路由。原6张开发图共116个GT、144候选；对全部46个中等置信候选追加Qwen调用。其余候选处理不变，不按结果挑图。
输入仍为整图与扩边30%裁剪。仅增加裁剪图预测掩膜外侧一像素洋红轮廓，并将user中的unmarked改成对应的标记描述。模型、system、类别全集、温度、token上限不变。不透露YOLO类别，不自动改类别；supported且同意YOLO才接受。
这验证的是目标指向干预，不是掩膜改进、重新检测或最终三阈值学习。46次调用集中在公开图，不能推断实验室域同样获益。旧回答来自缓存，新旧调用未同时随机交错，单次API输出存在波动。

## 最终接受集合结果

按每个接受集合重新进行类别无关mask IoU≥0.5一对一匹配（640栅格），再核对类别。正确实例召回率=正确接受数/116；这是单阈值诊断，不是COCO mAP。漏检、弃权、错类都不能算正确识别。

|方案|接受数|正确接受|错误/未匹配|精确率|正确实例召回率|未正确接受GT|
|---|---:|---:|---:|---:|---:|---:|
|YOLO030|124|110|14|88.71%|94.83%|6|
|old_selective|96|94|2|97.92%|81.03%|22|
|marked_selective|99|96|3|96.97%|82.76%|20|
|YOLO_same_count_new|99|99|0|100.00%|85.34%|17|

相同数量YOLO对照为事后开发诊断，不将截断值作为正式阈值。现有标签疑似漏标未修改，未匹配不全等于类别错误。

## 逐候选变化与成本

以下按原冻结候选标签统计，与上表接受集合复配对口径分开：
- 恢复接受的原正确候选：['N06_d046', 'N06_d054', 'N06_d056', 'N06_d058', 'N06_d061']
- 新增拒绝的原正确候选：['N06_d042', 'N06_d047', 'N06_d048']
- 新调用46次；失败1次；返回记录token合计65378；各HTTP耗时之和240.7秒（三并发，不是墙钟时间）。
失败保留原始响应，不自动重试、不计为有效语义拒绝。

|候选|原同意|新同意|原YOLO正确|新VLM类别|新决策|
|---|---|---|---|---|---|
|N06_d042|True|False|True|concrete|ambiguous|
|N06_d046|False|True|True|concrete|supported|
|N06_d047|True|False|True|concrete|ambiguous|
|N06_d048|True|False|True|hard_plastic|ambiguous|
|N06_d051|False|False|True|soft_plastic|supported|
|N06_d054|False|True|True|concrete|supported|
|N06_d056|False|True|True|metal|supported|
|N06_d058|False|True|True|metal|supported|
|N06_d061|False|True|True|metal|supported|
|N06_d062|False|False|False|brick|supported|
|N06_d079|False|True|False|metal|supported|

## 复现与用途

脚本：`paper_experiments/scripts/probe_marked_crop.py`，prepare/run/report分别准备、实际API调用及离线报告。
缓存：`artifacts/selective_review_natural6_20260914/marked_crop_pair/`，含manifest、双图引用、response、paired_summary及最终集合匹配明细。
保持旧pipeline不变。语义复核不能新增漏检实例或修复错误mask。后续机械臂还需几何与执行资格检查，不能将本表的正确匹配直接称为可抓取。

## 审查结论与下一步

本轮标记比原选择性方案多保留2个正确实例，但新增1个未匹配接受，仍落后于相同接受数量的YOLO排序。不能据此替换正式pipeline或声称整体识别收益已建立。
d061由brick改为metal，回答开始描述细弯杆，与标记目标相符；d051仍描述塑料，目标指向或视觉歧义未解决。d042/d047/d048仍给出与YOLO相同的类别但转为ambiguous，造成新增弃权。单次响应变化不能全归因于标记。
d062的真实标签为soft_plastic，YOLO为concrete，VLM两次均为brick：拦截错误YOLO不等于识别出了正确类别。当前仅同意才接受的复核规则没有纠正类别能力，更无法新增漏检。因此不能把错误拦截率替代正确实例召回率。
面向最初目标，保留完整候选记录并区分“发现”“类别确认”“待复核”，不要在对象清单中抹去弃权目标；但待复核也不计为已准确识别。后续行动资格与感知候选清单分开。此处是后续设计建议，本轮没有修改KG或动作接口。
下一步应在固定定位匹配的实例上，先量化VLM真正修正错类的潜力与损害正确类别的风险，再决定是否设计受约束的类别修正机制。不能直接改为无条件采用VLM类别；本轮没有验证该机制。若语义纠错潜力不足，应将资源转向YOLO定位/掩膜与数据，而不是持续追加prompt规则。
evaluation中的all_review混合了新中置信回答和旧区间外缓存，仅为复用诊断程序的附带输出，不是新全量标记试验，不能作为该方法结果引用。正式对比仅使用本报告四行。
