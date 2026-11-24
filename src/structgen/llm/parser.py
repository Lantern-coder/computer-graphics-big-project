"""解析层：JSON 提取、单位归一、规则兜底解析。

规则解析的意义：没有 API key 时系统也能完整跑通（评测与 CI 均依赖它）。
"""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import ValidationError

from structgen.schema import (
    Material,
    ParseResult,
    finalize,
    format_validation_error,
    validate_payload,
)


class ParseError(ValueError):
    """schema 校验失败：错误列表要回灌给 LLM。"""

    def __init__(self, errors: list[dict[str, str]], raw: str = ""):
        super().__init__("; ".join(f"{e['path']}:{e['expected']}" for e in errors))
        self.errors = errors
        self.raw = raw


_DIM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:mm|毫米|cm|厘米|m|米)")
_STRUCT_WORDS = {
    "table": ("桌", "餐台", "几"),
    "chair": ("椅", "凳"),
    "bridge": ("桥",),
    "shelf": ("架", "搁板", "柜"),
}


def extract_json(text: str) -> dict[str, Any]:
    """从模型输出里抓第一个 JSON 对象（容忍 ```json 包裹、前后废话）。"""
    if not text:
        raise ParseError([{"path": "$", "expected": "json_object", "got": "空响应"}])
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    start = cleaned.find("{")
    if start < 0:
        raise ParseError([{"path": "$", "expected": "json_object", "got": cleaned[:200]}])
    depth = 0
    in_str = False
    escape = False
    for i, ch in enumerate(cleaned[start:], start=start):
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(cleaned[start : i + 1])
    raise ParseError([{"path": "$", "expected": "json_object", "got": "花括号不闭合"}])


def ambiguity_questions(prompt: str) -> list[str]:
    """提示词本身缺关键信息时的问题（对应验收里"5 条刻意模糊"）。"""
    questions: list[str] = []
    if not any(w in prompt for w in sum(_STRUCT_WORDS.values(), ())):
        questions.append("要做哪一类结构：桌、椅/凳、桥，还是置物架？")
    if not _DIM_RE.search(prompt):
        questions.append("外形尺寸大概多少？例如「1.2 米长、0.6 米深、0.75 米高」，或给出跨度与承重即可。")
    return questions


_TYPE_ALIAS = {
    "desk": "table",
    "table": "table",
    "桌子": "table",
    "chair": "chair",
    "stool": "chair",
    "座椅": "chair",
    "bridge": "bridge",
    "shelf": "shelf",
    "rack": "shelf",
}


def normalize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """统一常见字段别名与单位（<15 的长度值按米处理）。"""
    if "spec" in payload and isinstance(payload["spec"], dict):
        payload = dict(payload["spec"])
    data = dict(payload)
    t = str(data.get("type", "")).strip().lower()
    data["type"] = _TYPE_ALIAS.get(t, t)
    for key, value in list(data.items()):
        if isinstance(value, (int, float)) and key.endswith(("_mm", "_cm")):
            if key.endswith("_mm") and 0 < float(value) < 15:
                data[key] = float(value) * 1000.0
            elif key.endswith("_cm"):
                data[key] = float(value) * 10.0
                data[key.replace("_cm", "_mm")] = data.pop(key)
    return data


def parse_payload(payload: dict[str, Any]) -> ParseResult:
    """LLM/规则输出 → ParseResult。schema 错误抛 ParseError 供重试。"""
    status = payload.get("status")
    if status in {"clarify", "reject"}:
        return ParseResult(
            status=status,
            clarify_questions=list(payload.get("clarify_questions") or payload.get("questions") or []),
            reject_reason=payload.get("reject_reason") or payload.get("reason"),
            assumptions=list(payload.get("assumptions") or []),
        )

    data = normalize_payload(payload)
    try:
        spec = validate_payload(data)
    except ValidationError as exc:
        raise ParseError(format_validation_error(exc), raw=json.dumps(payload, ensure_ascii=False)) from exc
    return finalize(ParseResult(status="ok", assumptions=list(payload.get("assumptions") or [])), spec)


# --------------------------------------------------------------------------- 规则兜底
_CN_NUM = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "八": 8}
_UNIT_TO_MM = {"mm": 1.0, "毫米": 1.0, "cm": 10.0, "厘米": 10.0, "m": 1000.0, "米": 1000.0}
_NUM_UNIT = re.compile(r"(\d+(?:\.\d+)?)\s*(mm|毫米|cm|厘米|m|米)")
_LOAD = re.compile(r"(?:承重|载荷|载重|承压)?\s*(\d+(?:\.\d+)?)\s*(?:公斤|千克|kg|KG)")
_LEGS = re.compile(r"(?:(\d+)|([一二两三四五六八]))\s*条腿")
_SEAT_H = re.compile(r"(?:座高|坐高)[^\d]{0,6}(\d+(?:\.\d+)?)\s*(mm|毫米|cm|厘米|m|米)")
_BACK_H = re.compile(
    r"(?:靠背|背高)[^\d]{0,6}(\d+(?:\.\d+)?)\s*(mm|毫米|cm|厘米|m|米)"
    r"|(\d+(?:\.\d+)?)\s*(mm|毫米|cm|厘米|m|米)\s*(?:高)?靠背"
)
_LEVELS = re.compile(r"(?:(\d+)|([一二两三四五六七八]))\s*层")


def _match_mm(pattern: re.Pattern[str], prompt: str) -> float | None:
    m = pattern.search(prompt)
    if not m:
        return None
    groups = [g for g in m.groups() if g]
    for i, g in enumerate(groups):
        if re.fullmatch(r"\d+(?:\.\d+)?", g):
            unit = groups[i + 1] if i + 1 < len(groups) else "mm"
            return float(g) * _UNIT_TO_MM.get(unit, 1.0)
    return None


def _detect_type(prompt: str) -> str | None:
    """椅优先于桌：中文里「书桌椅」「餐桌椅」常常同时出现。"""
    for t, words in (
        ("chair", _STRUCT_WORDS["chair"]),
        ("bridge", _STRUCT_WORDS["bridge"]),
        ("shelf", _STRUCT_WORDS["shelf"]),
        ("table", _STRUCT_WORDS["table"]),
    ):
        if any(w in prompt for w in words):
            return t
    return None


def _detect_material(prompt: str) -> Material:
    if "橡" in prompt or "硬木" in prompt:
        return Material.oak
    if "铝" in prompt:
        return Material.aluminum
    if any(k in prompt for k in ("树脂", "PLA", "打印", "塑料")):
        return Material.pla
    return Material.pine


def _style_tags(prompt: str) -> list[str]:
    tags = []
    for t in ("极简", "原木风", "工业风", "现代", "复古", "轻奢"):
        if t in prompt:
            tags.append(t)
    return tags


def _dims(prompt: str) -> dict[str, float]:
    """抽取尺寸：先看数字后面的词（「1.2 米长」），再看前面的词（「长 1.2 米」）。"""
    out: dict[str, float] = {}
    keyword_map = (
        ("span", ("长", "跨", "总长")),
        ("width", ("宽",)),
        ("depth", ("深", "进深")),
        ("height", ("高",)),
        ("thickness", ("厚",)),
    )
    for m in _NUM_UNIT.finditer(prompt):
        value = float(m.group(1)) * _UNIT_TO_MM[m.group(2)]
        suffix = prompt[m.end() : m.end() + 3]
        prefix = prompt[max(0, m.start() - 8) : m.start()]
        key = None
        for name, words in keyword_map:
            if any(w in suffix for w in words):
                key = name
                break
        if key is None:
            for name, words in keyword_map:
                if any(w in prefix for w in words):
                    key = name
                    break
        if key and key not in out:
            out[key] = value
    return out


def rule_based_parse(prompt: str) -> ParseResult:
    """无 API key 时的确定性解析：够跑通链路、够做 CI 与离线演示。"""
    structure = _detect_type(prompt)
    questions = ambiguity_questions(prompt)
    if structure is None:
        return ParseResult(status="clarify", clarify_questions=questions or ["要做哪一类结构？"])

    dims = _dims(prompt)
    if not _DIM_RE.search(prompt):
        return ParseResult(
            status="clarify",
            clarify_questions=["外形尺寸大概多少？例如「1.2 米长、0.6 米深、0.75 米高」，或给出跨度与承重。"],
        )
    load_match = _LOAD.search(prompt)
    load = float(load_match.group(1)) if load_match else 30.0
    leg_match = _LEGS.search(prompt)
    if leg_match:
        legs = int(leg_match.group(1)) if leg_match.group(1) else _CN_NUM.get(leg_match.group(2), 4)
    else:
        legs = 6 if ("六" in prompt or "6" in prompt) else 4

    payload: dict[str, Any] = {
        "type": structure,
        "load_kg": load,
        "material": _detect_material(prompt).value,
        "style_tags": _style_tags(prompt),
    }

    if structure == "table":
        if "span" not in dims:
            return ParseResult(status="clarify", clarify_questions=questions[:1] or ["桌子多长、多深？"])
        payload.update(
            span_mm=dims["span"],
            depth_mm=dims.get("depth") or dims.get("width") or round(dims["span"] * 0.6),
            height_mm=dims.get("height", 720.0),
            top_thickness_mm=dims.get("thickness", 30.0),
            leg_count=legs,
        )
    elif structure == "chair":
        seat_h = _match_mm(_SEAT_H, prompt) or dims.get("height", 430.0)
        back_h = _match_mm(_BACK_H, prompt)
        if back_h is None:
            back_h = 0.0 if ("凳" in prompt and "靠背" not in prompt) else 400.0
        payload.update(
            seat_width_mm=dims.get("width") or dims.get("span") or 420.0,
            seat_depth_mm=dims.get("depth") or dims.get("span") or 420.0,
            seat_height_mm=seat_h,
            seat_thickness_mm=dims.get("thickness", 18.0),
            back_height_mm=back_h,
        )
    elif structure == "bridge":
        payload.update(
            span_mm=dims.get("span") or 1200.0,
            width_mm=dims.get("width") or dims.get("depth", 300.0),
            height_mm=dims.get("height", 300.0),
            deck_thickness_mm=dims.get("thickness", 25.0),
        )
    else:
        levels = None
        m = _LEVELS.search(prompt)
        if m:
            levels = int(m.group(1)) if m.group(1) else _CN_NUM.get(m.group(2), 4)
        payload.update(
            width_mm=dims.get("width") or dims.get("span") or 800.0,
            depth_mm=dims.get("depth") or 300.0,
            height_mm=dims.get("height", 1500.0),
            board_thickness_mm=dims.get("thickness", 18.0),
        )
        if levels:
            payload["levels"] = levels

    try:
        return parse_payload(payload)
    except ParseError as exc:
        return ParseResult(
            status="reject",
            reject_reason="参数不合法：" + "; ".join(f"{e['path']}({e['expected']})" for e in exc.errors),
        )


def describe_spec_brief(spec) -> str:
    from structgen.schema import describe

    return describe(spec)

