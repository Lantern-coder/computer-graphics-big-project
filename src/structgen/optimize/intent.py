"""修改指令解析：把「腿粗一点」映射成（参数、方向、幅度）。

这一层只做一件事，但必须做对：方向绝不能反。
规则优先（离线可用、可测），解析不出方向就返回 None，让接口反问用户，
绝不猜、绝不默认朝某个方向走。
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from structgen.schema import ShelfSpec

Direction = Literal["thicker", "thinner", "auto"]
Unit = Literal["ratio", "mm", "abs"]

# 支持微调的参数：目前只有腿截面（桥/架没有腿，接口层会拒绝）
PARAM_LABELS = {"leg_section_mm": "腿截面", "board_thickness_mm": "层板/侧板厚度"}

_THICKER_WORDS = ("粗", "加厚", "加粗", "变厚", "壮实", "厚一点", "粗一点")
_THINNER_WORDS = ("细", "薄", "纤", "苗条", "减细")
_NEGATIONS = ("不要", "不用", "别", "勿", "无需", "不必", "没那么")

_OTHER_PARTS = ("桌面", "座面", "面板", "桥面", "层板", "靠背", "横撑")
_LEG_WORDS = ("腿", "脚", "支撑", "柱")

_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|％|个点)")
_ABSOLUTE_MM = re.compile(r"(?:到|至|改成|设为|调成)\s*(\d+(?:\.\d+)?)\s*(?:mm|毫米|MM)")
_DELTA_MM = re.compile(r"(\d+(?:\.\d+)?)\s*(?:mm|毫米|MM)")
_ONE_TENTH = re.compile(r"一\s*成")

# 材料别名 → schema 里的 material 键
MATERIAL_WORDS: dict[str, tuple[str, ...]] = {
    "aluminum": ("铝合金", "铝", "金属", "钢"),
    "pla": ("树脂", "PLA", "pla", "塑料", "打印件"),
    "oak": ("橡木", "硬木"),
    "pine": ("原木", "松木", "木头", "实木", "木质"),
}
MATERIAL_LABELS = {"pine": "原木", "oak": "橡木", "pla": "树脂", "aluminum": "铝合金"}
_CHANGE_HINTS = ("换成", "改成", "改用", "改为", "换为", "换作", "用")



@dataclass(frozen=True)
class ResizeIntent:
    param: str
    direction: Direction
    amount: float
    unit: Unit
    raw: str

    def echo(self) -> str:
        """回显给用户的一句话，用于"我理解成了什么"。"""
        label = PARAM_LABELS.get(self.param, self.param)
        if self.unit == "abs":
            return f"{label}：改为 {self.amount:g} mm"
        word = "加粗" if self.direction == "thicker" else "变细"
        if self.unit == "mm":
            return f"{label}：{word} {self.amount:g} mm"
        return f"{label}：{word} {self.amount * 100:g}%"


@dataclass(frozen=True)
class MaterialIntent:
    """换材料：改的是力学参数（E、许用应力、密度），必须重算，不能只换贴图。"""

    param: str
    material: str
    raw: str

    def echo(self) -> str:
        return f"材料：改为 {MATERIAL_LABELS.get(self.material, self.material)}"


def _direction(text: str) -> Direction | None:
    """找方向词，并处理「不要太粗」这类否定。"""
    hits: list[tuple[int, Direction]] = []
    for word in _THICKER_WORDS:
        pos = text.find(word)
        if pos >= 0:
            hits.append((pos, "thicker"))
    for word in _THINNER_WORDS:
        pos = text.find(word)
        if pos >= 0:
            hits.append((pos, "thinner"))
    if not hits:
        return None
    pos, direction = min(hits, key=lambda h: h[0])
    head = text[max(0, pos - 4) : pos]
    if any(neg in head for neg in _NEGATIONS):
        return "thinner" if direction == "thicker" else "thicker"
    return direction


def _amount(text: str) -> tuple[float, Unit]:
    m = _ABSOLUTE_MM.search(text)
    if m:
        return float(m.group(1)), "abs"
    m = _DELTA_MM.search(text)
    if m:
        return float(m.group(1)), "mm"
    m = _PERCENT.search(text)
    if m:
        return float(m.group(1)) / 100.0, "ratio"
    if _ONE_TENTH.search(text):
        return 0.1, "ratio"
    return 0.25, "ratio"


def parse_modify_intent(text: str, spec: object | None = None) -> ResizeIntent | MaterialIntent | None:
    """微调总入口：先看是不是换材料，再看是不是改腿截面/层板厚度。"""
    material = _material_intent(text)
    if material is not None:
        return material
    return parse_resize_intent(text, spec)


def _material_intent(text: str) -> MaterialIntent | None:
    """必须是「换成/改成/改用 + 材料名」才算换材料，避免「保持原木风」被误判。"""
    if not text:
        return None
    for key, words in MATERIAL_WORDS.items():
        for word in words:
            pos = text.find(word)
            if pos < 0:
                continue
            head = text[max(0, pos - 6) : pos]
            if any(hint in head for hint in _CHANGE_HINTS):
                return MaterialIntent(param="material", material=key, raw=text.strip())
    return None


def parse_resize_intent(text: str, spec: object | None = None) -> ResizeIntent | None:
    """解析修改指令。解析不出方向、或改的不是可调构件，一律返回 None。

    例外：给出绝对目标（「腿改到 50 mm」）时可以不带方向词，
    方向由当前截面与目标值比较得出（auto），绝不由系统默认猜。
    """
    if not text or not text.strip():
        return None
    cleaned = text.strip()
    direction = _direction(cleaned)
    amount, unit = _amount(cleaned)
    if direction is None:
        if unit != "abs":
            return None
        direction = "auto"

    # 置物架没有腿，只有层板/侧板厚度。「框架粗一点」应落到 board_thickness_mm，
    # 不能当成不存在的 leg_section_mm 再让接口报错。
    if isinstance(spec, ShelfSpec):
        if any(w in cleaned for w in ("腿", "脚")):
            return None
        if any(w in cleaned for w in ("桌面", "座面", "桥面", "靠背", "横撑")):
            return None
        return ResizeIntent(
            param="board_thickness_mm",
            direction=direction,
            amount=amount,
            unit=unit,
            raw=cleaned,
        )

    mentions_leg = any(w in cleaned for w in _LEG_WORDS)
    mentions_other = any(w in cleaned for w in _OTHER_PARTS)
    if mentions_other and not mentions_leg:
        return None

    return ResizeIntent(
        param="leg_section_mm",
        direction=direction,
        amount=amount,
        unit=unit,
        raw=cleaned,
    )
