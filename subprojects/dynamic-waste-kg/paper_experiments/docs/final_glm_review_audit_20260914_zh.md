# GLM最终语义纠错审计

目的：检验VLM是否能在固定YOLO定位上增加正确实例识别，而非只通过拒绝降低错误。此轮不修改正式pipeline。

## 冻结协议

模型：zai-org/GLM-4.5V。原46个中等置信候选，整图+外侧一像素标记裁剪，原system与类别名prompt。温度0、max_tokens1536、enable_thinking=False（请求参数，不保证供应商内部实现）。不告诉YOLO类别。无训练、无自动重试、无阈值或prompt扫描。协议先于调用保存。
6图116个GT，候选底线0.05；评价集合为C≥0.30。≥0.85保持YOLO。46项调用均来自公开域；实验室图没有路由调用，因此不是实验室纠错能力验证。
不确定/unknown/失败均保留YOLO：复核没有证据，不等于YOLO错误。只有supported且为不同的11类之一，才触发冲突。分别测试暂缓确认和替换类别。

## 最终实例结果

各接受集合类别无关mask IoU≥0.5贪心一对一配对（640栅格）；再核对类别。不是COCO AP或抓取成功率。未匹配包含重复/定位/疑似漏标，不能都称材料错类。

|规则|接受|正确|错误/未匹配|精确率|正确实例召回率|
|---|---:|---:|---:|---:|---:|
|YOLO|124|110|14|88.71%|94.83%|
|conflict_defer|107|96|11|89.72%|82.76%|
|supported_replace|124|95|29|76.61%|81.90%|

纠正错类：[]；改坏正确类别：['N06_d041', 'N06_d042', 'N06_d044', 'N06_d045', 'N06_d048', 'N06_d053', 'N06_d055', 'N06_d056', 'N06_d059', 'N06_d061', 'N06_d063', 'N06_d067', 'N06_d071', 'N06_d072', 'N06_d074']；净收益：-15。
API失败11/46；返回token合计96993；HTTP时间累计129.2秒，三并发，不等于墙钟耗时。

## 所有明确冲突

|实例|YOLO|当前集合GT|GLM|
|---|---|---|---|
|N06_d041|concrete|concrete|wood|
|N06_d042|concrete|concrete|gypsum_board|
|N06_d044|paperboard|paperboard|wood|
|N06_d045|hard_plastic|hard_plastic|soft_plastic|
|N06_d048|hard_plastic|hard_plastic|gypsum_board|
|N06_d053|metal|metal|concrete|
|N06_d055|soft_plastic|soft_plastic|metal|
|N06_d056|metal|metal|concrete|
|N06_d059|hard_plastic|hard_plastic|concrete|
|N06_d060|metal|None|concrete|
|N06_d061|metal|metal|brick|
|N06_d062|concrete|soft_plastic|brick|
|N06_d063|hard_plastic|hard_plastic|concrete|
|N06_d067|soft_plastic|soft_plastic|glass|
|N06_d071|metal|metal|glass|
|N06_d072|hard_plastic|hard_plastic|wood|
|N06_d074|wood|wood|concrete|

## 结论与停止条件

净收益未改善：按事先协议停止本轮自动VLM类别修正方向，不再在这批图上改prompt、阈值或继续付费重试。保留YOLO为稳定感知前端；VLM不接管自动类别结果。
这说明当前模型、图像和规则组合的适用边界，不证明所有VLM无效。重复使用6图且有效语义错类很少，不做显著性或泛化声明。几何漏检和mask错误仍需检测端解决。
场景候选记录与行动资格分离：不确定候选保留在清单但不宣称已确认或可抓取。此次仅审计，无KG/机械臂接口变更。

## 复现

`paper_experiments/scripts/final_glm_review_audit.py`；缓存`artifacts/selective_review_natural6_20260914/final_glm_audit/`。manifest含冻结规则，responses保存原始回答，summary含全部配对与变化。
