"""阶段计时与成功率统计。"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass
class Timer:
    stages: dict[str, float] = field(default_factory=dict)
    _t0: float = field(default_factory=time.perf_counter)

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        start = time.perf_counter()
        try:
            yield
        finally:
            self.stages[name] = round((time.perf_counter() - start) * 1000.0, 1)

    def to_dict(self) -> dict[str, float]:
        total = round((time.perf_counter() - self._t0) * 1000.0, 1)
        out = dict(self.stages)
        out["total"] = total
        return out


def success_rate(results: list[dict]) -> dict[str, float]:
    total = max(len(results), 1)
    first = sum(1 for r in results if r.get("success_first_try"))
    within = sum(1 for r in results if r.get("status") == "ok")
    clarify = sum(1 for r in results if r.get("status") == "clarify")
    return {
        "n": float(len(results)),
        "first_try_rate": first / total,
        "within_rounds_rate": within / total,
        "clarify_rate": clarify / total,
    }
