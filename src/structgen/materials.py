"""材料库：从 configs/materials.yaml 读取，带内置兜底。"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from structgen import CONFIG_DIR


@dataclass(frozen=True)
class Material:
    key: str
    label: str
    E_mpa: float
    sigma_allow_mpa: float
    rho_g_cm3: float
    printable: bool = False

    @property
    def rho_g_mm3(self) -> float:
        return self.rho_g_cm3 / 1000.0


_FALLBACK: dict[str, Material] = {
    "pine": Material("pine", "松木/原木", 1.0e4, 8.0, 0.50),
    "oak": Material("oak", "硬木/橡木", 1.5e4, 12.0, 0.70),
    "pla": Material("pla", "PLA 打印树脂", 2.5e3, 25.0, 1.24, True),
    "aluminum": Material("aluminum", "铝合金", 7.0e4, 90.0, 2.70),
}


@lru_cache(maxsize=1)
def _table() -> dict[str, Material]:
    table = dict(_FALLBACK)
    path = CONFIG_DIR / "materials.yaml"
    if not path.exists():
        return table
    try:
        import yaml

        with path.open("r", encoding="utf-8") as fh:
            data = (yaml.safe_load(fh) or {}).get("materials", {})
        for key, row in data.items():
            table[key] = Material(
                key=key,
                label=row.get("label", key),
                E_mpa=float(row["E_mpa"]),
                sigma_allow_mpa=float(row["sigma_allow_mpa"]),
                rho_g_cm3=float(row["rho_g_cm3"]),
                printable=bool(row.get("printable", False)),
            )
    except Exception:  # 配置坏了不影响主流程
        return dict(_FALLBACK)
    return table


def get_material(key: str) -> Material:
    return _table().get(key, _FALLBACK["pine"])


def all_materials() -> dict[str, Material]:
    return dict(_table())
