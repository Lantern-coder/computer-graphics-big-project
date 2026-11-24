"""渲染：GLB 预览（three.js 用）与离线三视角出图（报告用）。"""

from __future__ import annotations

from pathlib import Path


def stl_to_glb(stl: Path | str, glb: Path | str) -> str:
    import trimesh

    mesh = trimesh.load(str(stl), force="mesh")
    out = Path(glb)
    out.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(out)
    return str(out)


def offline_views(stl: Path | str, png: Path | str, title: str = "模型三视角") -> str:
    """用 matplotlib 3D 出三视角图（不依赖 OpenGL，服务器/CI 也能跑）。"""
    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt
    import numpy as np
    import trimesh
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    mesh = trimesh.load(str(stl), force="mesh")
    vertices = np.asarray(mesh.vertices, dtype=float)
    faces = np.asarray(mesh.faces)
    center = vertices.mean(axis=0)
    span = float(np.max(vertices.max(axis=0) - vertices.min(axis=0)))
    polys = vertices[faces]

    views = [("前视", 0, -90), ("侧视", 0, 0), ("俯视", 89, -90)]
    fig = plt.figure(figsize=(10.8, 3.8), dpi=120)
    for i, (label, elev, azim) in enumerate(views, start=1):
        ax = fig.add_subplot(1, 3, i, projection="3d")
        coll = Poly3DCollection(polys, facecolor="#c9b28b", edgecolor="#4a4033", linewidths=0.3, alpha=0.95)
        ax.add_collection3d(coll)
        ax.set_xlim(center[0] - span / 2, center[0] + span / 2)
        ax.set_ylim(center[1] - span / 2, center[1] + span / 2)
        ax.set_zlim(max(center[2] - span / 2, 0), center[2] + span / 2)
        ax.view_init(elev=elev, azim=azim)
        ax.set_axis_off()
        ax.set_title(label, fontsize=9)
    fig.suptitle(title, fontsize=11)
    fig.tight_layout()
    out = Path(png)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    plt.close(fig)
    return str(out)
