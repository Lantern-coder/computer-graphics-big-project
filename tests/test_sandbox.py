"""沙箱与校验测试：超时、进程隔离、校验项齐全。"""

from __future__ import annotations

from structgen.sandbox.runner import run_model_code


def test_sandbox_captures_syntax_error(tmp_path):
    res = run_model_code("this is not python", tmp_path, timeout_s=15)
    assert res["ok"] is False
    assert res["error"]


def test_sandbox_timeout(tmp_path):
    res = run_model_code("import time\ntime.sleep(30)\n", tmp_path, timeout_s=2)
    assert res["ok"] is False
    assert "超时" in (res["error"] or "")


def test_sandbox_env_has_no_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "sk-should-not-leak")
    code = 'import os, json\nwith open("result.json","w") as f:\n    json.dump({"ok": True, "leak": os.environ.get("LLM_API_KEY")}, f)\n'
    res = run_model_code(code, tmp_path, timeout_s=15)
    assert res["ok"] is True
    assert res["payload"]["leak"] is None
