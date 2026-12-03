# VLM首批3候选真实调用结果

2026-09-09。用户授权后执行，仅P01_gt2、P03_gt2、P05_gt10。未调用P11/P12、未扩展至20项、未训练。

## 调用结果

|候选|解析结果|请求耗时（秒）|输入token|输出token|总token|
|---|---|---:|---:|---:|---:|
|P01_gt2|completed|8.70|1606|402|2008|
|P03_gt2|failed|7.25|1198|363|1561|
|P05_gt10|completed|8.67|2008|383|2391|

共3个独立响应ID、3次HTTP请求、0次重试，总计5960 tokens（输入4812、输出1148），网络请求计时合计24.62秒，平均8.21秒。计时为请求与本地解析尝试耗时，不含YOLO准备；不是完整系统每张原图时延。未读取实时价格，不换算费用金额。

## 唯一实现修订：GLM外层标记

三个回复均带完整的<|begin_of_box|>与<|end_of_box|>外层标记。新增attribute_strict_glm_box_v1解析版本，仅剥离这一对精确外层标记，之后继续严格JSON与schema校验。不会修复括号、删除字段、改属性或从任意说明文字提取JSON。14项相关本地测试通过。

v1.2提示词、模型、采样参数和输入图片未改变。因代码哈希变化创建新准备目录attribute_pilot_v1_2_transport1_20260909，没有手改旧prepared哈希。P01原失败记录留在旧目录；新目录记录从原响应重解析及来源哈希，复用前确认完整请求SHA256相同，因此未重新调用P01。

P03去除外层标记后，visual_attributes结束位置出现方括号而非应有的对象右括号，JSON本体非法。按协议保留失败，不补括号、不重试。模型finish_reason=stop且输出仅363 tokens，不是达到3072上限造成的截断。

原始裸JSON严格率为0/3（均带服务模型包装）；采用公开记录的包装兼容后，结构化接收率为2/3。该比率只是3例格式验收，不是材料分类准确率。

## 属性内容审核

P01给出白色、不透明、低光泽、多孔、条杆形等；P05给出棕色、不透明、低光泽、平滑、破损边缘、薄板形等。这些是VLM输出，不是完整人工属性真值。两项都保持review_required，不触发KG改类。ReviewResult内部class_name是YOLO原类别回显，不能当成VLM分类。

两份合法回复对corrugated_core和facing_core_layers均填absent/high，但evidence又描述“无暴露截面”。按既定定义，未观察到所需截面时应是unknown；这是内容层面的规则违背，schema校验无法证明观察正确。没有将其自动改成unknown，也不根据这一错误改写提示词或追加重问。high使用普遍，不能把它当已校准的可靠性概率。

### P01_gt2

|字段|值|观察等级|原文依据|
|---|---|---|---|
|dominant_color|white|high|物体整体呈白色|
|transparency|opaque|high|完全遮挡背景，无透光现象|
|glossiness|low|high|表面无明显反光，呈漫反射状态|
|surface_texture|porous|high|表面可见密集细小孔隙结构|
|edge_fracture|smooth_edge|high|边缘呈圆滑过渡，无明显尖角或缺口|
|shape_form|rod_like|high|细长杆状，有可辨厚度|
|contamination_hint|clean|high|表面无明显附着物或污染痕迹|
|parallel_grain|absent|high|表面无连续走向或纹理条带|
|corrugated_core|absent|high|无暴露截面，未见到周期波纹夹芯及面层|
|facing_core_layers|absent|high|无暴露截面，未见到薄面层包覆芯层结构|
|bead_or_cell_structure|present|high|表面可见连续泡孔结构，符合珠粒或泡孔特征|
|embedded_aggregate|absent|high|无粒块嵌在连续基体内的情况|
|surface_body_contrast|absent|high|表面与本体无明显纹理或光泽差异|

### P05_gt10

|字段|值|观察等级|原文依据|
|---|---|---|---|
|dominant_color|brown|high|目标整体呈棕色|
|transparency|opaque|high|完全遮挡下方背景|
|glossiness|low|high|表面无明显反光，呈漫反射状态|
|surface_texture|smooth|high|表面平整无明显起伏|
|edge_fracture|broken_edge|high|边缘有不规则缺口和断裂痕迹|
|shape_form|thin_plate|high|有可辨厚度的平展薄板状|
|contamination_hint|dusty|low|表面有少量浮尘|
|parallel_grain|absent|high|表面无连续纹理条带|
|corrugated_core|absent|high|无暴露截面可见周期波纹夹芯及面层|
|facing_core_layers|absent|high|无暴露截面可见薄面层包覆较厚芯层|
|bead_or_cell_structure|absent|high|无结合珠粒或连续泡孔结构|
|embedded_aggregate|absent|high|无粒块嵌在连续基体内结构|
|surface_body_contrast|absent|high|表面与本体无纹理或光泽差异|

## 当前结论与后续边界

API、双图发送、GLM包装适配、严格解析和持久化已有完整成功案例；不能称所有输入均可稳定通过，更不能声称属性判断已可靠。保留1个格式失败与2个合法回复的内容问题，先审阅这些内容再决定是否继续20项；不自动扩大付费调用。

[汇总JSON](../../artifacts/attribute_pilot_v1_2_transport1_20260909/smoke_summary.json)；[新准备清单](../../artifacts/attribute_pilot_v1_2_transport1_20260909/prepared.json)。原响应在同目录responses内，首个重解析记录附原来源。
