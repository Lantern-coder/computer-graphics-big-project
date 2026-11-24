"""体素近似（备选后端）：网格 → 竖向承载柱 → 压应力估计。

只在 beam 后端不可用或需要交叉校验时使用，精度低于梁-板模型。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def voxel_compression(stl_path: Path | str, load_n: float, pitch_mm: float = 8.0) -> dict[str, Any]:
    import trimesh

    mesh = trimesh.load(stl_path, force="mesh")
    vox = mesh.voxelized(pitch=pitch_mm)
    filled = vox.matrix
    nz = filled.sum(axis=2)
    occupied_per_layer = nz.max() if nz.size else 0
    area_mm2 = float(occupied_per_layer) * pitch_mm ** 2
    sigma = load_n / max(area_mm2, 1e-9)
    layers = filled.shape[2]
    return {
        "backend": "voxel",
        "pitch_mm": pitch_mm,
        "voxel_shape": list(filled.shape),
        "layers": int(layers),
        "support_area_mm2": area_mm2,
        "compression_stress_mpa": sigma,
        "note": "体素近似：仅作量级校验，不替代梁-板模型",
    }
