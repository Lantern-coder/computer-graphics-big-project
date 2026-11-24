"""云图导出：位移/应力场 → PNG（报告与界面共用）。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np


def save_field_png(field: dict[str, Any], path: Path | str, title: str = "最大挠度分布") -> str:
    import matplotlib

    matplotlib.use("Agg")
    matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"]
    matplotlib.rcParams["axes.unicode_minus"] = False
    import matplotlib.pyplot as plt

    x = np.asarray(field["x_mm"], dtype=float)
    y = np.asarray(field["y_mm"], dtype=float)
    z = np.asarray(field["z"], dtype=float)

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(7.2, 4.0), dpi=120)
    im = ax.imshow(
        z,
        origin="lower",
        aspect="auto",
        extent=[x.min(), x.max(), y.min(), y.max()],
        cmap="turbo",
    )
    ax.set_title(f"{title}（{field.get('quantity', 'deflection')} / {field.get('unit', 'mm')}）")
    ax.set_xlabel("x / mm")
    ax.set_ylabel("y / mm")
    cbar = fig.colorbar(im, ax=ax)
    cbar.set_label("mm" if field.get("unit") == "mm" else "MPa")
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)
    return str(out)


def summarize(field: dict[str, Any]) -> dict[str, float]:
    z = np.asarray(field["z"], dtype=float)
    return {"max": float(z.max()), "min": float(z.min()), "mean": float(z.mean())}
