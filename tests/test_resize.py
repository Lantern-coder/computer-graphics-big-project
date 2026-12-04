"""约束式微调的回归测试：方向不能反，判据必须落在腿上。

历史 bug：/modify 写死 thin_legs(target_ratio=0.75)，用户说「腿粗一点」
腿却每次 ×0.75 变细（30→22.5→16.875）；同时全局安全系数被座面板主导，
腿无论多细都"通过检查"。这两条现在都由测试锁住。
"""

from __future__ import annotations

import pytest

from structgen.analysis.beam import analyze
from structgen.materials import get_material
from structgen.optimize.constrained import leg_safety, resize_legs, resize_shelf_board, thin_legs
from structgen.optimize.intent import (
    MaterialIntent,
    ResizeIntent,
    parse_modify_intent,
    parse_resize_intent,
)
from structgen.schema import BridgeSpec, ChairSpec, ShelfSpec, TableSpec


def chair(**kwargs) -> ChairSpec:
    base = {
        "load_kg": 80,
        "seat_height_mm": 450,
        "seat_width_mm": 420,
        "seat_depth_mm": 420,
        "seat_thickness_mm": 18,
        "back_height_mm": 0,
        "leg_section_mm": 30,
        "material": "pine",
    }
    base.update(kwargs)
    return ChairSpec(**base)


class TestIntent:
    def test_thicker(self):
        intent = parse_resize_intent("腿粗一点")
        assert intent is not None
        assert intent.direction == "thicker"
        assert intent.unit == "ratio"
        assert intent.amount == pytest.approx(0.25)

    def test_thinner_with_load_constraint(self):
        intent = parse_resize_intent("腿细一点但承重不能降")
        assert intent is not None
        assert intent.direction == "thinner"

    def test_delta_mm(self):
        intent = parse_resize_intent("腿加粗 5 mm")
        assert intent is not None
        assert (intent.direction, intent.unit, intent.amount) == ("thicker", "mm", 5.0)

    def test_percent(self):
        intent = parse_resize_intent("腿加粗 20%")
        assert intent is not None
        assert intent.unit == "ratio"
        assert intent.amount == pytest.approx(0.2)

    def test_absolute_target(self):
        intent = parse_resize_intent("腿改到 50 mm")
        assert intent is not None
        assert intent.unit == "abs"
        assert intent.amount == 50.0
        assert intent.direction == "auto"  # 方向由当前值比较得出，不靠猜

    def test_negation_flips_direction(self):
        intent = parse_resize_intent("腿不要太粗")
        assert intent is not None
        assert intent.direction == "thinner"

    def test_other_part_rejected(self):
        assert parse_resize_intent("把桌面加厚一点") is None

    def test_ambiguous_rejected(self):
        assert parse_resize_intent("调一下") is None
        assert parse_resize_intent("") is None

    def test_shelf_frame_routes_to_board_thickness(self):
        """置物架没有腿；「框架粗一点」必须落到层板/侧板厚度。"""
        spec = ShelfSpec(width_mm=800, depth_mm=300, height_mm=1500, levels=4, load_kg=60)
        intent = parse_resize_intent("框架粗一点，增加安全系数", spec)
        assert isinstance(intent, ResizeIntent)
        assert intent.param == "board_thickness_mm"
        assert intent.direction == "thicker"

    def test_shelf_leg_words_rejected(self):
        spec = ShelfSpec(width_mm=800, depth_mm=300, height_mm=1500, levels=4, load_kg=60)
        assert parse_resize_intent("腿粗一点", spec) is None


class TestMaterialIntent:
    """换材料是改力学参数，必须能被识别出来并走重算路径。"""

    def test_switch_to_aluminum(self):
        intent = parse_modify_intent("换成铝合金")
        assert isinstance(intent, MaterialIntent)
        assert intent.material == "aluminum"

    def test_switch_via_longer_sentence(self):
        intent = parse_modify_intent("这个桌子材料改成树脂吧")
        assert isinstance(intent, MaterialIntent)
        assert intent.material == "pla"

    def test_switch_to_oak(self):
        intent = parse_modify_intent("改用橡木")
        assert isinstance(intent, MaterialIntent)
        assert intent.material == "oak"

    def test_style_phrase_does_not_trigger(self):
        """「保持原木风」是风格描述，不是换材料。"""
        assert parse_modify_intent("保持原木风") is None
        intent = parse_modify_intent("腿粗一点，保持原木风")
        assert isinstance(intent, ResizeIntent)
        assert intent.direction == "thicker"


class TestResize:
    def test_thicker_grows(self):
        plan = resize_legs(chair(), "thicker", 0.25)
        assert plan["ok"] and plan["changed"]
        assert plan["to_mm"] == pytest.approx(37.5, abs=0.2)
        assert plan["safety_at_best"] >= plan["safety_before"]

    def test_two_thicker_steps_never_shrink(self):
        """核心回归：连续说两次「腿粗一点」，必须一次比一次粗。"""
        first = resize_legs(chair(), "thicker", 0.25)
        second = resize_legs(ChairSpec(**first["spec"]), "thicker", 0.25)
        assert 30 < first["to_mm"] < second["to_mm"]

    def test_thinner_shrinks_but_keeps_safety(self):
        plan = resize_legs(chair(), "thinner", 0.25)
        assert plan["changed"]
        assert plan["to_mm"] == pytest.approx(22.5, abs=0.2)
        assert plan["safety_at_best"] >= plan["target_safety"]

    def test_thinner_stops_at_safety_floor(self):
        spec = chair()
        last = None
        for _ in range(12):
            last = resize_legs(spec, "thinner", 0.25)
            assert last["safety_at_best"] >= last["target_safety"]
            if not last["changed"]:
                break
            spec = ChairSpec(**last["spec"])
        assert last is not None and not last["changed"]
        assert spec.leg_section_mm >= 8.0

    def test_thicker_is_clamped_by_geometry(self):
        table = TableSpec(span_mm=400, depth_mm=250, leg_section_mm=40, load_kg=30)
        plan = resize_legs(table, "thicker", 1.0)
        assert plan["to_mm"] <= 70.1
        assert plan["clamped"] is True
        assert "限制" in plan["cap_reason"]

    def test_structure_without_legs_rejected(self):
        plan = resize_legs(BridgeSpec(), "thicker", 0.25)
        assert plan["ok"] is False
        assert "腿" in plan["reason"]

    def test_global_safety_is_insensitive_to_legs(self):
        """截图里的现象：腿 30→16.875 mm，全局安全系数纹丝不动（仍是 2.3 量级）。

        因为座面板主导了全局应力。用全局安全系数做搜索判据，会一路放行到目标值，
        所以判据必须换成腿自身的安全系数。
        """
        material = get_material("pine")
        fat, thin = chair(leg_section_mm=30), chair(leg_section_mm=16.875)
        o_fat = analyze(fat, material)["safety_factor"]
        o_thin = analyze(thin, material)["safety_factor"]
        l_fat = leg_safety(fat, material, fat.leg_section_mm)["safety"]
        l_thin = leg_safety(thin, material, thin.leg_section_mm)["safety"]
        assert abs(o_thin - o_fat) / o_fat < 0.01  # 全局几乎不动
        assert l_thin < l_fat * 0.5  # 腿的安全系数已经腰斩

    def test_thin_legs_wrapper_keeps_old_semantics(self):
        plan = thin_legs(chair(), target_ratio=0.75)
        assert plan["direction"] == "thinner"
        assert plan["to_mm"] == pytest.approx(22.5, abs=0.2)

    def test_shelf_thicker_reaches_safety_target(self):
        """18 mm 时整架安全系数 1.33 不达标；加粗应找到 ≥2.0 的最小厚度。"""
        spec = ShelfSpec(width_mm=800, depth_mm=300, height_mm=1500, levels=4, load_kg=60)
        plan = resize_shelf_board(spec, "thicker", 0.25, "ratio")
        assert plan["ok"] and plan["changed"]
        assert plan["param"] == "board_thickness_mm"
        assert plan["from_mm"] == 18.0
        assert plan["to_mm"] >= 20.0
        assert plan["safety_at_best"] >= 2.0
        assert plan["safety_at_best"] > plan["safety_before"]

    def test_shelf_thinner_refuses_when_below_target(self):
        spec = ShelfSpec(width_mm=800, depth_mm=300, height_mm=1500, levels=4, load_kg=60)
        plan = resize_shelf_board(spec, "thinner", 0.25, "ratio")
        assert plan["ok"] is False or plan["changed"] is False
        assert "不能再减薄" in plan["note"]
