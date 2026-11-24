"""受限执行器：把模板生成的 CadQuery 代码放到子进程里跑。

约束（对应需求 P0-2 的"受限沙箱"）：
    1. 独立子进程，工作目录隔离在 runs/<id>/
    2. 硬超时（默认 45 s），超时即杀
    3. 环境变量白名单，不透传密钥
    4. 入口只有 run_model.py 一个文件，代码由模板生成、不含用户输入
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

_ALLOWED_ENV = (
    "PATH",
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "TEMP",
    "TMP",
    "USERPROFILE",
    "LOCALAPPDATA",
    "APPDATA",
    "NUMBER_OF_PROCESSORS",
    "OMP_NUM_THREADS",
)


def _sandbox_env() -> dict[str, str]:
    env = {k: os.environ[k] for k in _ALLOWED_ENV if k in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["OMP_NUM_THREADS"] = env.get("OMP_NUM_THREADS", "2")
    return env


def run_model_code(code: str, workdir: Path | str, timeout_s: float = 45.0) -> dict[str, Any]:
    work = Path(workdir).resolve()
    work.mkdir(parents=True, exist_ok=True)
    entry = work / "run_model.py"
    entry.write_text(code, encoding="utf-8")
    result_path = work / "result.json"
    if result_path.exists():
        result_path.unlink()

    t0 = time.perf_counter()
    out: dict[str, Any] = {"ok": False, "payload": {}, "stdout": "", "stderr": "", "error": None, "elapsed_s": 0.0}
    try:
        proc = subprocess.run(  # noqa: S603 —— 参数固定，无 shell
            [sys.executable, "-E", "-X", "utf8", str(entry)],
            cwd=str(work),
            env=_sandbox_env(),
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        out["stdout"] = proc.stdout or ""
        out["stderr"] = proc.stderr or ""
        if proc.returncode != 0:
            out["error"] = f"退出码 {proc.returncode}"
        elif result_path.exists():
            out["payload"] = json.loads(result_path.read_text(encoding="utf-8"))
            out["ok"] = bool(out["payload"].get("ok"))
        else:
            out["error"] = "未产出 result.json"
    except subprocess.TimeoutExpired:
        out["error"] = f"执行超时（>{timeout_s:.0f}s）"
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"执行异常：{exc}"
    out["elapsed_s"] = time.perf_counter() - t0
    return out
