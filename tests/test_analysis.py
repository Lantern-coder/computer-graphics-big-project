"""力学测试：手算对照、单调性、屈曲。"""

from __future__ import annotations

import pytest

from structgen.analysis.beam import analyze, beam_uniform, column_check, plate_uniform
from structgen.analysis.handcalc import closed_form, fd_deflection, standard_case
from structgen.materials import get_material
from structgen.schema import BridgeSpec, TableSpec


def test_standard_case_within_15_percent():
    case = standard_case()
    assert case["err_fd_vs_closed"] <= 0.15, case
    assert case["err_module_vs_closed"] <= 0.15, case
    assert case["within_15pct"] is True


def test_fd_matches_closed_form_tightly():
    L, b, h, E = 1200.0, 60.0, 120.0, 10000.0
    inertia = b * h ** 3 / 12
    w = 100.0 * 9.81 / L
    closed = closed_form(L, w, E, inertia)
    fd = fd_deflection(L, w, E, inertia, n=200)
    assert abs(fd - closed) / closed < 0.02


def test_plate_deflection_scales_with_thickness_cube():
    thick = plate_uniform(1200, 600, 0.001, 10000, 30)["delta_mm"]
    thin = plate_uniform(1200, 600, 0.001, 10000, 15)["delta_mm"]
    assert thin == pytest.approx(thick * 8, rel=1e-6)


def test_beam_deflection_scales_with_span_fourth_power():
    small = beam_uniform(1000, 1.0, 10000, 1e7, 30)["delta_mm"]
    large = beam_uniform(2000, 1.0, 10000, 1e7, 30)["delta_mm"]
    assert large == pytest.approx(small * 16, rel=1e-6)


def test_column_buckling_safety_drops_with_slender_column():
    stocky = column_check(1000, 300, 60, 10000)["buckling_safety"]
    slender = column_check(1000, 1200, 20, 10000)["buckling_safety"]
    assert slender < stocky


def test_analyze_table_has_components_and_field():
    spec = TableSpec(span_mm=1200, depth_mm=600, load_kg=30)
    res = analyze(spec, get_material("pine"), mass_g=13000)
    assert res["max_deflection_mm"] > 0
    assert res["safety_factor"] > 0
    assert {c["name"] for c in res["components"]} >= {"桌面板"}
    assert len(res["field"]["z"]) > 10


def test_analyze_bridge_reports_allowable():
    res = analyze(BridgeSpec(span_mm=1500, width_mm=300, load_kg=100), get_material("oak"), mass_g=5000)
    assert res["allowable_deflection_mm"] == pytest.approx(6.0)
    assert res["limiting_component"]
