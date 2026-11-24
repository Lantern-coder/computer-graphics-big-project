"""参数契约测试：范围、冲突、人话描述、JSON Schema。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from structgen.schema import (
    BridgeSpec,
    ChairSpec,
    ParseResult,
    TableSpec,
    conflicts,
    describe,
    finalize,
    format_validation_error,
    schema_for_llm,
    utilization,
    validate_payload,
)


def test_valid_table_defaults():
    spec = validate_payload({"type": "table", "span_mm": 1200, "depth_mm": 600})
    assert isinstance(spec, TableSpec)
    assert spec.leg_count == 4
    assert spec.material.value == "pine"


def test_three_legged_table_must_clarify():
    spec = TableSpec(span_mm=1200, depth_mm=600, leg_count=3, style_tags=["极稳"])
    issues = conflicts(spec)
    fields = {i.field for i in issues}
    assert "leg_count" in fields
    assert any(i.level == "clarify" for i in issues)


def test_bridge_pier_count_conflict():
    spec = BridgeSpec(span_mm=1500, pier_count=3)
    issues = conflicts(spec)
    assert any(i.field == "pier_count" for i in issues)


def test_overload_utilization_triggers_clarify():
    spec = TableSpec(span_mm=1200, depth_mm=600, top_thickness_mm=10, load_kg=500)
    u, comp = utilization(spec)
    assert u > 1.0
    assert comp in {"桌面板", "桌腿"}
    assert any(i.field == "load_kg" for i in conflicts(spec))


def test_finalize_marks_clarify():
    spec = TableSpec(span_mm=1200, depth_mm=600, leg_count=3)
    result = finalize(ParseResult(), spec)
    assert result.status == "clarify"
    assert result.clarify_questions


def test_describe_contains_key_numbers():
    text = describe(ChairSpec(seat_height_mm=450))
    assert "450" in text and "椅" in text


def test_schema_is_serializable():
    schema = schema_for_llm()
    assert schema["discriminator"]["propertyName"] == "type"
    assert "oneOf" in schema or "anyOf" in schema


def test_bad_payload_reports_structured_error():
    with pytest.raises(ValidationError) as exc:
        validate_payload({"type": "table", "span_mm": "not-a-number", "depth_mm": 600})
    errors = format_validation_error(exc.value)
    assert errors[0]["path"].startswith("table")
    assert errors[0]["expected"]
