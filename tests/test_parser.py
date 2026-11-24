"""解析测试：JSON 抓取、单位归一、规则兜底、澄清判定。"""

from __future__ import annotations

import pytest

from structgen.llm.parser import (
    ParseError,
    ambiguity_questions,
    extract_json,
    parse_payload,
    rule_based_parse,
)


def test_extract_json_with_fence_and_noise():
    text = '好的，结果如下：\n```json\n{"status": "ok", "spec": {"type": "table"}}\n```\n以上。'
    assert extract_json(text)["status"] == "ok"


def test_extract_json_nested_braces():
    text = '{"status":"ok","spec":{"type":"table","style_tags":["极简"]}}'
    assert extract_json(text)["spec"]["style_tags"] == ["极简"]


def test_extract_json_raises_on_garbage():
    with pytest.raises(ParseError):
        extract_json("抱歉我不知道")


def test_units_meter_inferred_when_value_small():
    result = parse_payload({"type": "table", "span_mm": 1.2, "depth_mm": 0.6, "load_kg": 30})
    assert result.spec.span_mm == 1200
    assert result.spec.depth_mm == 600


def test_rule_parse_table():
    result = rule_based_parse("做一张 1.2 米长、0.6 米深、承重 30 公斤、四条腿、极简风原木餐桌")
    assert result.status == "ok"
    assert result.spec.type == "table"
    assert result.spec.span_mm == pytest.approx(1200.0)
    assert result.spec.depth_mm == pytest.approx(600.0)
    assert result.spec.leg_count == 4


def test_rule_parse_six_legs():
    result = rule_based_parse("做一个 1.8 米长、0.8 米深的六条腿餐桌，承重 60 公斤")
    assert result.spec.leg_count == 6


def test_rule_parse_vague_prompt_asks():
    result = rule_based_parse("帮我做一张桌子")
    assert result.status == "clarify"
    assert result.clarify_questions


def test_rule_parse_no_type_asks_structure():
    result = rule_based_parse("帮我做个能承重的东西")
    assert result.status == "clarify"
    assert "哪一类结构" in result.clarify_questions[0]


def test_rule_parse_contradiction_clarifies():
    result = rule_based_parse("做一张 1.2 米长、三条腿但要极稳的餐桌，承重 30 公斤")
    assert result.status == "clarify"
    assert any("腿" in q for q in result.clarify_questions)


def test_ambiguity_questions_without_size():
    assert ambiguity_questions("做一个书架，四层")
