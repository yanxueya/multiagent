# YOLO＋Qwen当前接入指南

版本：2026-09-25  
状态：当前10类模型C主线

## 1. 固定对象

```text
YOLO权重：完整标注 mineral10 模型C best.pt
权重SHA-256：76511f0d3644726d0431428c1c7948791b24c847a4c2a823c7176c349faddd79
输入：640
NMS IoU：0.70
max_det：300
类别：10类 mineral10
阈值：Tp=0.02, Tr=0.40, Ta=0.80
VLM新调用协议：pure_qwen_top1_v3
```

类别顺序：

```text
mineral_aggregate, tile, wood, gypsum_board, foam,
metal, soft_plastic, hard_plastic, paperboard, glass
```

禁止把旧11类权重、旧类别ID或旧响应缓存直接混入当前运行。

## 2. 输入输出边界

YOLO候选：

\[
D_i=(B_i,M_i,c_i,C_i),
\]

其中\(B_i\)是边界框，\(M_i\)是实例掩膜，\(c_i\)是YOLO Top-1类别，\(C_i\)是置信度。Qwen不接收\(c_i\)或\(C_i\)，只接收：

1. 带洋红目标定位标记的完整场景图；
2. 同一目标约30%扩边后的无标记裁剪图；
3. 固定10类视觉参考。

Qwen返回Top-1、Top-2和可见证据。框、掩膜和最终自动类别都不由Qwen修改。

## 3. 三阈值路由

```text
C < 0.02          -> discarded，不写入ObjectInstance
0.02 <= C < 0.40  -> review_required，不调用Qwen
0.40 <= C < 0.80  -> 调用Qwen
C >= 0.80         -> 直接接受YOLO，不调用Qwen
```

中置信分支只有在Qwen合法Top-1与YOLO类别一致时接受原类别。其他情况保留候选并转人工复核。所有10类使用同一规则，无玻璃或石膏板例外。

## 4. 当前V3输出

```json
{
  "top_1_class": "glass",
  "top_2_class": "hard_plastic",
  "evidence_for_top_1": ["background visible through fragment", "sharp reflective edge"],
  "evidence_against_top_1": []
}
```

只接受这四个字段。类别只能是正式10类或`unknown`；证据列表各不超过三项。不接受VLM自报置信度，也没有`decision`字段。

提示词全文以[V3协议](../paper_experiments/protocols/mineral10_pure_qwen_v3/prompt.md)和`wastekg/llm/pure_qwen_prompt.py`为准。

## 5. 运行入口

核心逻辑：

```text
wastekg/perception/pure_qwen_verifier.py
wastekg/interfaces/selective_qwen.py
scripts/llm/run_pure_qwen_verifier.py
```

脚本要求显式传入三阈值。默认只回放已有缓存；只有显式添加`--allow-api`才允许新调用。缓存复用按完整请求哈希校验，不能只凭候选ID同名复用。

示例：

```powershell
cd C:\Users\12279\Documents\multiagent\subprojects\dynamic-waste-kg
.\.venv\Scripts\python.exe scripts\llm\run_pure_qwen_verifier.py `
  --manifest <当前V3双图manifest> `
  --responses <与该manifest请求哈希匹配的响应目录> `
  --out <新的输出目录> `
  --tp 0.02 --tr 0.40 --ta 0.80
```

若要实际调用API，再显式添加`--allow-api`。不要把凭据写入命令、文档或Git。

## 6. 写入知识图谱

推荐使用`selective_qwen_to_vision_detection()`，而不是旧属性融合入口。

```python
from wastekg import VLMCallAudit, selective_qwen_to_vision_detection
from wastekg.perception.pure_qwen_verifier import Thresholds

detection = selective_qwen_to_vision_detection(
    temp_id="obj_01",
    yolo_class_name="metal",
    yolo_confidence=0.62,
    thresholds=Thresholds(tp=0.02, tr=0.40, ta=0.80),
    response={
        "top_1_class": "metal",
        "top_2_class": "hard_plastic",
        "evidence_for_top_1": ["folded reflective sheet edge"],
        "evidence_against_top_1": [],
    },
    call_audit=VLMCallAudit(
        model_name="qwen",
        attempted=True,
        latency_ms=1380.0,
        input_tokens=820,
        output_tokens=46,
    ),
    mask_ref="masks/obj_01.png",
    crop_ref="crops/obj_01.jpg",
)
```

低于`Tp`时返回`None`，不得写入`VisionPacket`。中置信一致时写入`agree + accepted`；不一致、`unknown`或响应无效时写入`review_required`。只有人工`mark_unknown`才创建`UnknownSample`。

## 7. 提示词版本与已有实验

已有700项验证缓存和400项独立test调用使用历史V1五字段提示词。当前程序可以忽略其中`decision`并按Top-1一致规则回放，但不得把这些响应标记为V3生成。

当前报告必须分别记录：

```text
prompt_version
response_schema_version
model_name
request_hash
thresholds
latency_ms
input_tokens / output_tokens
```

## 8. 能力边界

- Qwen不提升或评价Mask mAP；Mask质量由YOLO和标注决定。
- 定位无效、重复或局部候选可能仍被Qwen语义接受。
- 当前独立test支持定位有效候选上的高精度语义确认，尚未统计确认端到端显著优于纯YOLO。
- KG保存状态与证据，不应被描述成提高分类准确率的模型。
- 当前仓库没有证明真实机械臂抓取或ROS2闭环已经完成。

相关文档：

- [当前统一逻辑](vlm_system_logic_zh.md)
- [三阈值运行说明](pure_qwen_verification_zh.md)
- [选择性Qwen—KG接口](selective_qwen_kg_integration_zh.md)
- [独立测试结果](../paper_experiments/docs/model_c_selective_qwen_independent_test_20260925_zh.md)
