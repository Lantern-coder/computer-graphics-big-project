"""LLM 客户端：任何 OpenAI 协议的服务都能接（DeepSeek / 通义 / Moonshot / OpenAI）。"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass


class LLMError(RuntimeError):
    pass


@dataclass
class LLMConfig:
    base_url: str
    api_key: str
    model: str
    timeout: float = 60.0
    temperature: float = 0.0

    @classmethod
    def from_env(cls) -> LLMConfig | None:
        base = os.environ.get("LLM_BASE_URL", "").strip().rstrip("/")
        key = os.environ.get("LLM_API_KEY", "").strip()
        model = os.environ.get("LLM_MODEL", "").strip()
        if not (base and key and model):
            return None
        return cls(
            base_url=base,
            api_key=key,
            model=model,
            timeout=float(os.environ.get("LLM_TIMEOUT", "60")),
        )


class LLMClient:
    """最小实现：不依赖 openai SDK，避免版本冲突。"""

    def __init__(self, config: LLMConfig):
        self.config = config

    def chat_json(self, system: str, user: str, attempts: int = 2) -> str:
        import httpx

        payload = {
            "model": self.config.model,
            "temperature": self.config.temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        last: Exception | None = None
        for i in range(attempts):
            try:
                resp = httpx.post(
                    f"{self.config.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=self.config.timeout,
                )
                if resp.status_code >= 400:
                    raise LLMError(f"HTTP {resp.status_code}: {resp.text[:300]}")
                body = resp.json()
                return body["choices"][0]["message"]["content"]
            except Exception as exc:  # noqa: BLE001
                last = exc
                if i + 1 < attempts:
                    time.sleep(1.5 * (i + 1))
        raise LLMError(f"LLM 调用失败：{last}")


def dumps_schema(schema: dict) -> str:
    return json.dumps(schema, ensure_ascii=False)
