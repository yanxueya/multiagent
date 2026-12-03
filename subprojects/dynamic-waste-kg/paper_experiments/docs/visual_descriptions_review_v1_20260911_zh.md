# 11类视觉参考描述：逐类审核稿 v1

状态：待用户审核、待独立开发样本验证。类别名称已与core/taxonomy.py核对。不是材料鉴定标准，不自动覆盖正式KG及历史实验提示词。

## 共用原则

下面的线索是可能出现的外观，不是类别必须满足的条件。看不到某线索不构成反证。只有在当前目标上确实可见时才能引用；禁止根据描述补出不存在的细节。类别判断应结合目标自身整体外观，若多个类别仍合理则返回ambiguous。不得依据邻物类别推断目标，不推断成分、密度、刚性、重量或抓取性质。

## 中文审核表

|类别|优先观察线索|观察限制|
|---|---|---|
|concrete 混凝土|断面可能显示较大颗粒嵌入较细的连续基底，颗粒与基底之间存在可辨边界。|平整面、污物覆盖或模糊图像可能隐藏颗粒；粗糙本身不足以区分类别。|
|brick 砖|可能保留块体的平直成型边缘，断面呈较一致的细颗粒外观。|破碎后可能没有平直边缘；细颗粒断面也可能见于其他类别。|
|tile 瓷砖|可能呈较薄的平板碎片，表面与断面或背面的纹理有差异。|背面可能粗糙且不见釉面；薄板外形本身不足以判断。|
|wood 木材|表面或断口可能有沿一定方向延伸的纹理、纤维或细长劈裂痕迹。|切面、涂层或污物可能遮蔽方向纹理；细长形状本身不足以判断。|
|gypsum_board 石膏板|板状断口可能显示薄的面层覆盖在较厚、较细碎的芯层上。|仅见大面积面层时可能缺少断面信息；可见层次不唯一对应石膏板。|
|foam 泡沫|表面或断口可能显示重复孔胞，或有融合边界的珠粒状单元。|切面或覆盖层可能隐藏结构；一般孔洞和粗糙外观本身不足以判断。|
|metal 金属|可能见目标表面集中的反射亮带，结合薄片折边或加工边缘等形态。|涂层和表面氧化可能使其暗哑；高光或加工形态也可能见于塑料。|
|soft_plastic 软塑料|可能见薄膜状表面形成多处折叠、褶皱及重叠薄层。|不透明或平展薄膜可能缺少这些线索；纸质薄片也可能折皱，不能据此推断柔性。|
|hard_plastic 硬塑料|可能见成型表面上的接缝、规则曲面、边缘壁厚或重复结构。|碎片可能不保留成型线索；接缝和规则曲面并非塑料独有，不能据此推断刚性。|
|paperboard 纸板|边缘可能见纸样纤维、叠层或中间的波纹状结构。|覆膜面或完整表面可能隐藏边缘信息；层状外观也可能见于其他板材。|
|glass 玻璃|可能透见背景细节，断口边缘可能伴随局部集中的反射。|深色、磨砂或污物覆盖可能隐藏透视；透明塑料也可透视并反光。|

这些描述的区分能力并不相等：metal、hard_plastic和brick目前仍较弱。不得为了对齐各类表现而人为添加虚假差异；若现有照片缺少有效线索，应允许不确定。

## 对应英文输入草案

每类只含一句线索与一句限制。共用原则只在提示词中出现一次。

```json
{
  "concrete": {
    "cue": "A fracture may show distinct larger particles embedded in a finer continuous matrix.",
    "limit": "A flat, covered or blurred face may hide particles; roughness alone is not distinctive."
  },
  "brick": {
    "cue": "A piece may retain straight block edges and a relatively uniform fine-grained fracture.",
    "limit": "Fragments may lack straight edges; fine-grained fractures also occur in other categories."
  },
  "tile": {
    "cue": "A thin flat fragment may show a texture difference between its face and its fracture or reverse.",
    "limit": "The reverse may be rough with no visible glaze; a flat shape alone is not distinctive."
  },
  "wood": {
    "cue": "A surface or broken edge may show directional grain, fibres or elongated splitting traces.",
    "limit": "Cut faces or coatings may hide grain; an elongated shape alone is not distinctive."
  },
  "gypsum_board": {
    "cue": "A broken board edge may show a thin facing over a thicker, finely fragmented core.",
    "limit": "A broad face may hide the cross-section; layering alone does not distinguish this category."
  },
  "foam": {
    "cue": "A surface or fracture may show repeated cells or bead-like units with fused boundaries.",
    "limit": "Cut or covered faces may hide the structure; generic holes or roughness alone are not distinctive."
  },
  "metal": {
    "cue": "Concentrated reflected bands may occur together with folded sheet edges or machined-looking edges.",
    "limit": "Coatings or oxidation may make the surface dull; plastic may also show highlights and manufactured forms."
  },
  "soft_plastic": {
    "cue": "A film-like surface may form multiple folds, wrinkles and overlapping thin layers.",
    "limit": "Flat film may hide these cues; paper can also wrinkle, and flexibility must not be inferred."
  },
  "hard_plastic": {
    "cue": "A formed surface may show seams, regular curves, visible wall edges or repeated structures.",
    "limit": "Fragments may lose these cues; formed shapes are not unique to plastic, and rigidity must not be inferred."
  },
  "paperboard": {
    "cue": "An edge may show paper-like fibres, stacked layers or a corrugated structure between faces.",
    "limit": "A coated or intact face may hide edge details; other boards may also appear layered."
  },
  "glass": {
    "cue": "Background detail may be visible through the target, with localized reflections near fracture edges.",
    "limit": "Dark, frosted or dirty pieces may hide transmission; transparent plastic can also transmit and reflect light."
  }
}
```

## 审核与后续测试

首先由用户确认类别边界是否符合数据标注定义，特别是brick是否包含表面涂层样本、hard_plastic是否包含透明片材、paperboard是否包含非瓦楞纸板。以上不是新增类别限制；未确认前不据此排除样本。

先核验P11的既有类别标注和目标定位。使用既有标注作为审核起点，不根据VLM回答改标签。

此稿与仅类别名作下一轮对照时，使用相同整图定位、30%扩边裁剪、模型版本、解码参数和复核规则。新样本不得是用来修改本稿的那4个熟悉目标。按图像/拍摄组隔离开发和最终测试；记录共同错误、误拒绝、接受覆盖率及调用成本。不能以VLM一致率作为准确率。

只有观察到独立开发样本收益后才选择描述版本，并写入KG的版本化视觉描述。若无收益，保留更简单的类别名方案。融合学习继续暂缓。
