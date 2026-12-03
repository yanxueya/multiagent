"""实现 OpenAI-compatible 大模型视觉复核器。"""

from __future__ import annotations

import base64
import importlib
import json
import mimetypes
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from wastekg.perception.evidence import ReviewResult
from wastekg.core.taxonomy import UNKNOWN_CATEGORY, canonicalize_category_name

DEFAULT_LLM_BASE_URL = "https://api.deepseek.com"
DEFAULT_LLM_MODEL = "deepseek-ai/DeepSeek-V4-Pro"
DEFAULT_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def _clamp_confidence(value: Any, fallback: float = 0.0) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return fallback
    return max(0.0, min(1.0, numeric))


def _parse_json_object(text: str) -> Dict[str, Any]:
    # 大模型返回可能包裹在 Markdown fence 或 box 标签中，先抽出 JSON 主体再解析。
    content = text.strip()
    fenced = re.match(r"^```(?:json)?\s*(.*?)\s*```$", content, re.DOTALL)
    if fenced:
        content = fenced.group(1).strip()
    boxed = re.match(r"^<\|begin_of_box\|>\s*(.*?)\s*<\|end_of_box\|>$", content, re.DOTALL)
    if boxed:
        content = boxed.group(1).strip()
    if not content.startswith("{"):
        start = content.find("{")
        end = content.rfind("}")
        if start >= 0 and end > start:
            content = content[start : end + 1]
    return json.loads(content)


def _parse_env_file(path: Path) -> Dict[str, str]:
    if not path.exists():
        return {}
    values: Dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        # 只解析简单 KEY=VALUE，避免把注释和空行误认为配置。
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def _env_file_values() -> Dict[str, str]:
    path = Path(os.getenv("LLM_ENV_FILE") or DEFAULT_ENV_PATH)
    return _parse_env_file(path)


def _first_non_empty(*values: Any, default: Any = None) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return default


def _parse_bool(value: Any, *, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _local_config_value(name: str, default: Any = None) -> Any:
    """Read optional user-only config from wastekg/local_llm_config.py.

    That file is ignored by git and is intended for a beginner-friendly local API
    key placeholder. Environment variables still take priority.
    """

    try:
        module = importlib.import_module("wastekg.local_llm_config")
    except ModuleNotFoundError:
        return default
    return getattr(module, name, default)


@dataclass(slots=True)
class LLMReviewerConfig:
    provider_name: str = "openai_compatible"
    api_key: Optional[str] = None
    base_url: str = DEFAULT_LLM_BASE_URL
    model: str = DEFAULT_LLM_MODEL
    timeout: int = 30
    temperature: float = 0.0
    # 两阶段证据 JSON（7 属性 + 7 关系 + reason）实测约 600-900 tokens，
    # 400 会被截断导致解析失败 -> review_error。
    max_tokens: int = 1200
    response_format_json: bool = True
    disable_thinking: bool = True

    @classmethod
    def from_environment(cls, *, prefix: str = "LLM", provider_name: str = "openai_compatible") -> "LLMReviewerConfig":
        # 配置优先级：环境变量 > .env > 本地忽略文件 > 默认值。
        env_file = _env_file_values()
        return cls(
            provider_name=provider_name,
            api_key=_first_non_empty(
                os.getenv(f"{prefix}_API_KEY"),
                os.getenv("LLM_API_KEY"),
                env_file.get(f"{prefix}_API_KEY"),
                env_file.get("LLM_API_KEY"),
                _local_config_value("API_KEY"),
            ),
            base_url=_first_non_empty(
                os.getenv(f"{prefix}_BASE_URL")
                or os.getenv("LLM_BASE_URL"),
                env_file.get(f"{prefix}_BASE_URL"),
                env_file.get("LLM_BASE_URL"),
                _local_config_value("BASE_URL"),
                default=DEFAULT_LLM_BASE_URL,
            ).rstrip("/"),
            model=_first_non_empty(
                os.getenv(f"{prefix}_MODEL"),
                os.getenv("LLM_MODEL"),
                env_file.get(f"{prefix}_MODEL"),
                env_file.get("LLM_MODEL"),
                _local_config_value("MODEL"),
                default=DEFAULT_LLM_MODEL,
            ),
            timeout=int(
                _first_non_empty(
                    os.getenv(f"{prefix}_TIMEOUT"),
                    os.getenv("LLM_TIMEOUT"),
                    env_file.get(f"{prefix}_TIMEOUT"),
                    env_file.get("LLM_TIMEOUT"),
                    _local_config_value("TIMEOUT", 30),
                )
            ),
            temperature=float(
                _first_non_empty(
                    os.getenv(f"{prefix}_TEMPERATURE"),
                    os.getenv("LLM_TEMPERATURE"),
                    env_file.get(f"{prefix}_TEMPERATURE"),
                    env_file.get("LLM_TEMPERATURE"),
                    _local_config_value("TEMPERATURE", 0.0),
                )
            ),
            max_tokens=int(
                _first_non_empty(
                    os.getenv(f"{prefix}_MAX_TOKENS"),
                    os.getenv("LLM_MAX_TOKENS"),
                    env_file.get(f"{prefix}_MAX_TOKENS"),
                    env_file.get("LLM_MAX_TOKENS"),
                    _local_config_value("MAX_TOKENS", 1200),
                )
            ),
            response_format_json=_parse_bool(
                _first_non_empty(
                    os.getenv(f"{prefix}_RESPONSE_FORMAT_JSON"),
                    os.getenv("LLM_RESPONSE_FORMAT_JSON"),
                    env_file.get(f"{prefix}_RESPONSE_FORMAT_JSON"),
                    env_file.get("LLM_RESPONSE_FORMAT_JSON"),
                    _local_config_value("RESPONSE_FORMAT_JSON", True),
                ),
                default=True,
            ),
        )


@dataclass(slots=True)
class OpenAICompatibleReviewer:
    """通用 OpenAI-compatible 大模型复核器。

    只要服务商提供 `/chat/completions` 兼容接口，就可以通过更换
    `base_url`、`model`、`api_key` 来复用，不需要改 YOLO 或知识图谱逻辑。
    """

    config: Optional[LLMReviewerConfig] = None

    def __post_init__(self) -> None:
        self.config = self.config or LLMReviewerConfig.from_environment()

    def review(
        self,
        crop_or_image_ref: Any,
        *,
        yolo_class_name: str,
        yolo_confidence: float,
        allowed_classes: List[str],
    ) -> ReviewResult:
        if self.config is None or not self.config.api_key:
            raise RuntimeError(
                "缺少大模型 API key。请设置 LLM_API_KEY 环境变量，"
                "或在 wastekg/local_llm_config.py 中填写 API_KEY。"
            )

        payload = self._build_payload(
            crop_or_image_ref,
            yolo_class_name=yolo_class_name,
            yolo_confidence=yolo_confidence,
            allowed_classes=allowed_classes,
        )
        response = self._post_chat_completion(payload)
        return self._review_result_from_response(response, yolo_class_name=yolo_class_name, allowed_classes=allowed_classes)

    # ── 证据提取提示词（系统分工: VLM 只负责「观察到什么 + 多可靠」，不做类别判定） ──
    #
    # 设计要点:
    #   1. 单次请求中的两个提示段：先描述属性，再做逐维假设检验。
    #      候选类别在同一请求内可见，不构成隔离的盲提取实验。
    #   2. 每维输出 value + observability（可靠性自评，程序按权重折算）
    #   3. 第二阶段输出逐维 attribute_relations（support/conflict/unknown），
    #      仅作为证据存档；类别得分与最终决策由程序 + KG 计算（judge_evidence_support）
    #   4. VLM 不输出任何数值分数
    _EVIDENCE_SYSTEM_PROMPT = "你是工业视觉证据记录员，只依据图像可见证据客观记录，不做任何分类判断。"

    _EVIDENCE_USER_PROMPT = (
        "你是建筑废弃物智能分拣系统中的「视觉证据提取与假设检验」模块。"
        "系统分工如下：YOLO负责快速检测并提出候选类别；"
        "VLM负责从目标图像中提取可观察的视觉证据；"
        "知识图谱（KG）负责提供类别的先验视觉原型、属性约束和处理知识；"
        "最终类别决策由系统根据视觉证据与KG知识进行计算，而不是由你直接完成分类。\n"
        "你将收到同一实例的三张图：原始场景图、扩边裁剪图、mask高亮图。\n\n"

        "【核心原则】\n"
        "1. 你的首要任务不是猜测物体类别，而是客观描述图像中可以观察到的视觉属性。\n"
        "2. 必须区分「观察到」和「推测得到」。"
        "无法从图像可靠判断的属性必须填写 unknown，不得根据常识补全。\n"
        "3. 不得因为YOLO给出的候选类别而主动寻找支持该类别的证据。"
        "同样不得为了否定YOLO而刻意寻找反例。\n"
        "4. 属性提取阶段不得使用类别名称解释属性。"
        "例如不能因为怀疑是木材而把纹理描述为wood_grain。\n"
        "5. 你的输出是视觉证据，不是最终分类结果。\n\n"

        "【第一阶段：独立视觉属性提取】\n"
        "在读取YOLO候选类别之前，首先仅依据目标图像提取以下属性。"
        "每个属性必须从限定词表中选择一个值；无法可靠判断时填写unknown。\n\n"

        "- dominant_color: gray|white|brown|red_brown|yellow_brown|dark_gray|black|beige|red|yellow|mixed"
        "|clear|light_green|light_blue|unknown "
        "(clear=无色/近无色透明体；light_green/light_blue=绿玻/蓝玻色调)\n"
        "- transparency: transparent|translucent|opaque|unknown\n"
        "- glossiness: low|medium|high|unknown "
        "判定依据：low=基本无明显局部高光；medium=存在较明显但柔和的反光；"
        "high=存在清晰、局部、近镜面式高光。不得因为物体看起来像金属而直接填写high。\n"
        "- surface_texture: smooth|rough|powdery|granular|fibrous|porous|wrinkled|layered|grooved|unknown\n"
        "- edge_shape: smooth_edge|sharp_edge|flat_cut|broken_edge|torn_edge|folded_edge|irregular_edge|unknown\n"
        "- shape_hint: block_like|thin_plate|sheet_like|film_like|irregular_chunk|rod_like|fragment|other|unknown\n"
        "- surface_condition: clean|dusty|paint_residue|soil_contaminated|oil_like|mixed_contamination|unknown\n\n"

        "【属性可靠性】\n"
        "对于每个属性，同时判断其可观察程度：\n"
        "- high: 图像中该属性清晰可见；\n"
        "- medium: 可以观察，但受到一定距离、光照、遮挡或分辨率影响；\n"
        "- low: 仅能看到很弱的线索；\n"
        "- unknown: 无法可靠观察。\n\n"
        "特别注意：如果目标存在严重遮挡、目标区域过小、严重模糊、强反光或光照不足，"
        "不要强行推断属性，应降低observability或填写unknown。\n\n"

        "【第二阶段：YOLO假设检验】\n"
        "完成上述属性提取后，再参考YOLO提出的候选类别：yolo_class_name=__CLASS_NAME__。\n\n"
        "此阶段不是重新分类，而是回答："
        "「当前观察到的视觉证据是否与YOLO提出的候选假设一致？」\n\n"
        "对于每一个视觉属性，将其与该类别的典型视觉原型进行比较，"
        "输出以下三种关系之一：\n"
        "- support：当前观察结果支持该候选类别；\n"
        "- conflict：当前观察结果与该候选类别存在明确矛盾；\n"
        "- unknown：当前属性无法可靠判断，因此不能用于支持或反驳该类别。\n\n"
        "注意：unknown不等于support，也不等于conflict。unknown只能表示「当前证据不足」。\n\n"

        "【关键判断原则】\n"
        "1. 明确矛盾的视觉属性应被记录为conflict；\n"
        "2. 明确支持的视觉属性记录为support；\n"
        "3. 无法判断的属性记录为unknown；\n"
        "4. 不允许因为某一个属性支持候选类别，就忽略其他属性中的明确冲突；\n"
        "5. 不允许把多个unknown人为解释成support；\n"
        "6. 如果图像证据不足以区分多个候选类别，应明确指出可能混淆类别，而不是强行确定。\n\n"

        "【证据解释】\n"
        "reason必须严格基于已经提取出的视觉属性。"
        "先列出明确冲突证据；如果没有，写「无明确冲突」；"
        "再列出明确支持证据；如果没有，写「无明确支持」；"
        "最后指出最可能的1-2个混淆类别及其原因。\n\n"

        "【输出要求】\n"
        "只返回合法JSON，不输出任何额外解释。格式如下：\n"
        '{"visual_attributes": {'
        '"dominant_color": {"value": "unknown", "observability": "unknown"}, '
        '"transparency": {"value": "unknown", "observability": "unknown"}, '
        '"glossiness": {"value": "unknown", "observability": "unknown"}, '
        '"surface_texture": {"value": "unknown", "observability": "unknown"}, '
        '"edge_shape": {"value": "unknown", "observability": "unknown"}, '
        '"shape_hint": {"value": "unknown", "observability": "unknown"}, '
        '"surface_condition": {"value": "unknown", "observability": "unknown"}'
        '}, '
        '"hypothesis_check": {'
        '"yolo_top1": "__CLASS_NAME__", '
        '"attribute_relations": {'
        '"dominant_color": "support|conflict|unknown", '
        '"transparency": "support|conflict|unknown", '
        '"glossiness": "support|conflict|unknown", '
        '"surface_texture": "support|conflict|unknown", '
        '"edge_shape": "support|conflict|unknown", '
        '"shape_hint": "support|conflict|unknown", '
        '"surface_condition": "support|conflict|unknown"'
        '}, '
        '"overall_evidence": "support|mixed|insufficient|conflict", '
        '"possible_confusing_classes": [], '
        '"reason": ""'
        '}'
        '}'
    )

    def _build_payload(
        self,
        crop_or_image_ref: Any,
        *,
        yolo_class_name: str,
        yolo_confidence: float,
        allowed_classes: List[str],
    ) -> Dict[str, Any]:
        """构建包含属性提取和假设检验两个提示段的单次请求。

        注意: yolo_confidence / allowed_classes 不进入提示词（防锚定）；
        候选类别名出现在第二段，但同次请求不能保证隔离类别锚定影响。
        最终得分与决策由程序 + KG 计算（judge_evidence_support），VLM 不输出数值分数。
        """
        assert self.config is not None
        # 结构缺失/文件缺失均抛异常（见 _visual_evidence_paths），不再静默退化纯文本。
        visual_paths = _visual_evidence_paths(crop_or_image_ref)
        prompt_text = self._EVIDENCE_USER_PROMPT.replace(
            "__CLASS_NAME__", canonicalize_category_name(yolo_class_name)
        )
        if len(visual_paths) == 2:
            prompt_text = prompt_text.replace("原始场景图、扩边裁剪图、mask高亮图", "扩边裁剪图、mask高亮图").replace("三张图", "两张图")
        prompt_text += "\nmask高亮图只用于确定目标区域；颜色、纹理和光泽请依据未着色的原始裁剪图，忽略高亮叠加颜色。"
        user_content: list[dict[str, Any]] = [{"type": "text", "text": prompt_text}]
        user_content.extend(
            {"type": "image_url", "image_url": {"url": _image_data_url(path)}} for path in visual_paths
        )
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": self._EVIDENCE_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        if self.config.response_format_json:
            payload["response_format"] = {"type": "json_object"}
        if self.config.disable_thinking and _is_siliconflow_base_url(self.config.base_url):
            payload["enable_thinking"] = False
        elif self.config.disable_thinking:
            payload["thinking"] = {"type": "disabled"}
        return payload

    def _post_chat_completion(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        assert self.config is not None
        request = urllib.request.Request(
            f"{self.config.base_url}/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            hint = ""
            if exc.code == 401:
                # 认证失败通常来自 key/base_url 不匹配，这里给出可操作的排查方向。
                hint = (
                    "\n排查建议：当前 API key 未通过认证。请确认 LLM_API_KEY 是否填错；"
                    "如果使用中转站 token，LLM_BASE_URL 必须填写中转站地址，而不是官方地址；"
                    "如果使用官方 key，LLM_BASE_URL 必须填写官方地址。"
                )
            raise RuntimeError(f"{self.config.provider_name} API 请求失败：HTTP {exc.code} {detail}{hint}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"{self.config.provider_name} API 网络连接失败：{exc.reason}") from exc

    def _review_result_from_response(
        self,
        response: Dict[str, Any],
        *,
        yolo_class_name: str,
        allowed_classes: List[str],
    ) -> ReviewResult:
        content = response["choices"][0]["message"]["content"]
        data = _parse_json_object(content)
        yolo_class = canonicalize_category_name(yolo_class_name)

        # ── 新路径: 两阶段证据 schema（VLM 给证据+逐维关系，得分与判定由程序计算） ──
        visual_attributes_raw = data.get("visual_attributes")
        hypothesis = data.get("hypothesis_check")
        if isinstance(visual_attributes_raw, dict) and (
            "evidence_reliability" in data or isinstance(hypothesis, dict)
        ):
            # 拆开嵌套 {value, observability} / 旧版平铺 {dim: value}
            visual_attributes: Dict[str, Any] = {}
            reliability: Dict[str, Any] = {}
            if all(isinstance(v, dict) and ("value" in v or "observability" in v) for v in visual_attributes_raw.values()):
                for dim, spec in visual_attributes_raw.items():
                    if isinstance(spec, dict):
                        visual_attributes[dim] = spec.get("value", "unknown")
                        reliability[dim] = spec.get("observability", "unknown")
                    else:
                        visual_attributes[dim] = spec
            else:
                visual_attributes = visual_attributes_raw
                rel_raw = data.get("evidence_reliability")
                if isinstance(rel_raw, dict):
                    for dim, spec in rel_raw.items():
                        if isinstance(spec, dict):
                            reliability[dim] = spec.get("reliability", spec.get("observability", "unknown"))
                        else:
                            reliability[dim] = spec
            hypothesis = hypothesis if isinstance(hypothesis, dict) else {}
            attribute_relations = hypothesis.get("attribute_relations")
            overall_evidence = str(hypothesis.get("overall_evidence", "") or "")
            confusing = hypothesis.get("possible_confusing_classes")
            reason = str(hypothesis.get("reason", "") or "")
            return ReviewResult(
                class_name=yolo_class,  # 回显候选；VLM 不做类别判定
                confidence=0.0,
                risk_hint="unknown",
                reason=reason,
                need_human_review=False,
                consistency_status="not_checked",
                consistency_score=0.0,
                visual_attributes=visual_attributes,
                evidence_reliability=reliability,
                attribute_relations=attribute_relations if isinstance(attribute_relations, dict) else {},
                vlm_overall_evidence=overall_evidence,  # 仅存档，不参与程序决策
                possible_confusing_classes=list(confusing) if isinstance(confusing, list) else [],
                decision="evidence_only",
            )

        allowed = {canonicalize_category_name(item) for item in allowed_classes}

        # ── 旧版兼容路径 1: 顶层 hypothesis_check（consistency_status + score 由 VLM 给出） ──
        # 仅当响应不含新两阶段 schema（visual_attributes/hypothesis_check 嵌套结构）时到达这里。
        if "hypothesis_check" in data:
            check = data.get("hypothesis_check") or {}
            status = str(check.get("consistency_status", "insufficient")).strip().lower()
            score = _clamp_confidence(check.get("vlm_consistency_score"))
            reason = str(check.get("reason", ""))
            visual_attributes = data.get("visual_attributes") if isinstance(data.get("visual_attributes"), dict) else {}
            if status == "support":
                return ReviewResult(
                    class_name=yolo_class,
                    confidence=score,
                    risk_hint="unknown",
                    reason=reason,
                    need_human_review=False,
                    consistency_status="support",
                    consistency_score=score,
                    visual_attributes=visual_attributes,
                    decision="support",
                )
            if status == "conflict":
                return ReviewResult(
                    class_name=UNKNOWN_CATEGORY,
                    confidence=score,
                    risk_hint="unknown",
                    reason=reason or "VLM attributes conflict with the YOLO hypothesis.",
                    need_human_review=True,
                    consistency_status="conflict",
                    consistency_score=score,
                    visual_attributes=visual_attributes,
                    decision="conflict",
                )
            return ReviewResult(
                class_name=yolo_class,
                confidence=score,
                risk_hint="unknown",
                reason=reason or "VLM evidence is insufficient for accepting the YOLO hypothesis.",
                need_human_review=True,
                consistency_status="insufficient",
                consistency_score=score,
                visual_attributes=visual_attributes,
                decision="insufficient",
            )

        # Legacy response compatibility: VLM can agree, reject, or mark uncertain,
        # but it must not directly replace the YOLO class with another class.
        if "decision" in data:
            decision = str(data.get("decision", "")).strip().lower()
            reason = str(data.get("reason", ""))
            proposed_class = canonicalize_category_name(str(data.get("proposed_class", "")))
            requires_human_review = bool(data.get("requires_human_review", False))
            if decision == "uncertain":
                # 不确定结果不能覆盖 YOLO，只能降低置信度并转人工复核。
                return ReviewResult(
                    class_name=yolo_class,
                    confidence=0.0,
                    risk_hint="unknown",
                    reason=reason or "Visual evidence is insufficient for a safe category decision.",
                    need_human_review=True,
                    decision="uncertain",
                )
            if decision == "agree":
                return ReviewResult(
                    class_name=yolo_class,
                    confidence=_clamp_confidence(data.get("confidence")),
                    risk_hint="unknown",
                    reason=reason,
                    need_human_review=requires_human_review,
                    consistency_status="support",
                    consistency_score=_clamp_confidence(data.get("confidence")),
                    visual_attributes=data.get("visual_attributes") if isinstance(data.get("visual_attributes"), dict) else {},
                    decision="support",
                )
            if decision == "change" and proposed_class in allowed:
                return ReviewResult(
                    class_name=UNKNOWN_CATEGORY,
                    confidence=_clamp_confidence(data.get("confidence")),
                    risk_hint="unknown",
                    reason=reason or f"VLM proposed {proposed_class}; route to review instead of auto-changing class.",
                    need_human_review=True,
                    consistency_status="conflict",
                    consistency_score=_clamp_confidence(data.get("confidence")),
                    visual_attributes=data.get("visual_attributes") if isinstance(data.get("visual_attributes"), dict) else {},
                    decision="conflict",
                )
            return ReviewResult(
                class_name=yolo_class,
                confidence=0.0,
                risk_hint="unknown",
                reason=reason or f"Invalid visual review decision or proposed class: {decision}/{proposed_class}",
                need_human_review=True,
                decision="invalid",
            )
        class_name = canonicalize_category_name(str(data.get("class_name", "")))
        confidence = _clamp_confidence(data.get("confidence"))
        if class_name == yolo_class:
            return ReviewResult(
                class_name=yolo_class,
                confidence=confidence,
                risk_hint=str(data.get("risk_hint", "unknown")),
                reason=str(data.get("reason", "")),
                need_human_review=bool(data.get("need_human_review", False)),
                consistency_status="support",
                consistency_score=confidence,
                decision="support",
            )
        return ReviewResult(
            class_name=UNKNOWN_CATEGORY,
            confidence=confidence,
            risk_hint=str(data.get("risk_hint", "unknown")),
            reason=str(data.get("reason", f"大模型返回 {class_name}，与 YOLO 假设 {yolo_class} 不一致，进入复核。")),
            need_human_review=True,
            consistency_status="conflict",
            consistency_score=confidence,
            decision="conflict",
        )


def _is_siliconflow_base_url(base_url: str) -> bool:
    return "api.siliconflow.cn" in base_url.lower()


def _visual_evidence_paths(value: Any) -> list[Path]:
    """解析视觉证据引用；任何形式的结构缺失都视为调用方错误。

    与"缺文件抛 FileNotFoundError"的防伪装强度对齐：非 dict / 缺关键键
    同样直接抛 ValueError，禁止退化为纯文本调用（否则模型可在无图条件
    下幻觉出词表内属性，下游 consistency 会为伪证据打分）。
    """
    if not isinstance(value, dict):
        raise ValueError(
            "视觉复核输入必须是包含 visual_evidence 的 dict（original_image/"
            "crop_image/mask_overlay_image 三图路径），禁止无图纯文本调用。"
        )
    evidence = value.get("visual_evidence", value)
    if not isinstance(evidence, dict):
        raise ValueError(
            "visual_evidence 必须是 dict（original_image/crop_image/mask_overlay_image 三图路径），"
            "禁止无图纯文本调用。"
        )
    keys = ("crop_image", "mask_overlay_image")
    if evidence.get("send_original_image", True):
        keys = ("original_image",) + keys
    if not all(evidence.get(key) for key in keys):
        missing = [key for key in keys if not evidence.get(key)]
        raise ValueError(
            f"视觉证据缺少必要图像键：{', '.join(missing)}（需要原图/裁剪图/mask 高亮图三图协议）。"
        )
    paths = [Path(str(evidence[key])) for key in keys]
    missing_files = [str(path) for path in paths if not path.is_file()]
    if missing_files:
        # 视觉证据缺失时直接失败，避免大模型在无图条件下伪装成视觉复核。
        raise FileNotFoundError(f"视觉复核证据文件不存在：{', '.join(missing_files)}")
    return paths


def _image_data_url(path: Path) -> str:
    mime_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    if not mime_type.startswith("image/"):
        raise ValueError(f"视觉复核证据不是图像文件：{path}")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"
