# 模型 C＋VLM＋知识一致性校验：单对象真实调用

本次真实调用成功；它验证链路可运行，不是分类或复核性能实验。使用一张换背景图中的一个候选，不代表对整张图全部物体完成复核。

## 输入与过程

- 图像：`train__0e5e0ca4029b1bc55ca863ef61c7bba7_jpg.rf.CZOUQWMrLtFYxjWvXAk8.jpg`。
- YOLO：冻结模型 C 第 20 轮 last，imgsz=640、conf=0.10、NMS IoU=0.7。
- 图中产生 16 个候选；按现有策略，从符合 VLM 复核条件的候选中选置信度最高的一个 det_002，无真值参与选择。其余 15 个未进行本次 VLM 复核。
- YOLO 原类别 foam，置信度 0.7948559。
- 远程服务：本机已配置的 `zai-org/GLM-4.5V`；发送原图、扩边原始裁剪、mask 高亮三张图，单次真实 API 请求。
- 本次输出上限 1200 token、超时 60 秒，只在本次调用配置中设置，没有改写用户 .env。

## 返回与判断

VLM 返回 gray、opaque、low glossiness、rough、irregular_edge、irregular_chunk、clean，七维可观察程度均自报 high。程序计算 Vic=0.75，低于 support 阈值 0.8，因此 judgment 为 insufficient，最终 recognition_status=review_required，需要人工复核，保留原 YOLO 类别，不自动改类。

复核调用耗时 9.108 秒；服务端报告 prompt_tokens=9694、completion_tokens=293、total_tokens=9987、finish_reason=stop。耗时不是整图所有候选的端到端延迟。服务端 token 统计包含图像输入等开销，不能按文本长度推算。未进行人工真值对照，不声称这个物体的正确材料类别已被确定。

## 修复与离线重放

1. 默认 .env 路径此前指向 wastekg/.env，未读到项目根目录已存在的配置；已修正为 KG 根目录 .env，未输出密钥。
2. 真实响应有效，状态正确进入 review_required，但旧 KG 代码仅记录 support/conflict 事件，漏记了证据不足事件。已将 VLMReviewEvent.consistency 增加 insufficient，并保留该状态的有效视觉属性与理由。
3. 图像证据关联补齐 crop_ref 与 mask_ref；mask_ref 此处为高亮证据图，不是二值标注，分割几何仍在 mask_polygon。
4. 使用已缓存的真实响应结果在本地重放，确认存在 DetectionEvent 与 insufficient VLMReviewEvent；未发生第二次 API 请求。原始首次快照保留，修复后权威快照在 verified_replay 子目录。

初次预选的另一张图没有符合当前阈值的复核候选，预检停止，未请求 API；此后才使用上述图片。没有为了触发服务而伪造置信度或改变路由阈值。

## 回归检查

修复后运行 `python -m unittest discover -s tests`，138 项测试全部通过。测试中的配置读取已与本机真实密钥隔离；回归测试没有再次调用远程 VLM。

## 产物

根目录：`artifacts/model_c_vlm_smoke_20260904_r2/`。

- [输入目标裁剪](../../artifacts/model_c_vlm_smoke_20260904_r2/visual_evidence/det_002__crop.jpg)
- [YOLO 整图预测](../../artifacts/model_c_vlm_smoke_20260904_r2/prediction.jpg)
- [单次调用结果](../../artifacts/model_c_vlm_smoke_20260904_r2/summary.json)
- 原始响应 raw_response.json、输入清单 request_manifest.json、全部 YOLO 候选 all_yolo_candidates.json、复核属性 reviewed_records.json。
- [修复后事件记录](../../artifacts/model_c_vlm_smoke_20260904_r2/verified_replay/events.jsonl)
- [修复后图谱快照](../../artifacts/model_c_vlm_smoke_20260904_r2/verified_replay/graph_snapshot.json)

后续应先用少量人工检查的实例验证属性与规则是否合理，再进行完整固定候选评估。单图连通不代表当前规则的错误拦截收益已经成立。
