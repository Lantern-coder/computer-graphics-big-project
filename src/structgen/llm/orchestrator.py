"""编排：LLM 解析 + 报错回灌修复 + 无 key 时的规则兜底。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from structgen import load_config
from structgen.llm.client import LLMClient, LLMConfig, LLMError
from structgen.llm.parser import (
    ParseError,
    ambiguity_questions,
    extract_json,
    parse_payload,
    rule_based_parse,
)
from structgen.schema import ParseResult, schema_for_llm

PROMPT_DIR = Path(__file__).parent / "prompts"


def load_prompt(name: str) -> str:
    path = PROMPT_DIR / f"{name}.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


@dataclass
class Interpretation:
    result: ParseResult
    mode: str = "rules"          # rules | llm
    attempt: int = 1
    error: str | None = None
    raw: str = ""

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "attempt": self.attempt,
            "error": self.error,
            "status": self.result.status,
            "clarify_questions": self.result.clarify_questions,
            "reject_reason": self.result.reject_reason,
            "assumptions": self.result.assumptions,
        }


class Interpreter:
    """一句话 → ParseResult。第一次解析与后续修复走同一个入口。"""

    def __init__(self, client: LLMClient | None = None):
        self.client = client
        self.max_rounds = int(load_config().get("llm", {}).get("max_repair_rounds", 3))

    @classmethod
    def from_env(cls) -> Interpreter:
        cfg = LLMConfig.from_env()
        return cls(LLMClient(cfg) if cfg else None)

    @property
    def mode(self) -> str:
        return "llm" if self.client else "rules"

    def interpret(
        self,
        prompt: str,
        errors: list[str] | None = None,
        previous: dict | None = None,
        attempt: int = 1,
    ) -> Interpretation:
        notes: list[str] = []
        if self.client is None:
            result = rule_based_parse(prompt)
            if errors:
                notes.append("规则模式不修复错误，需接入 LLM 才能闭环重试")
            result.assumptions.extend(notes)
            return Interpretation(result=result, mode="rules", attempt=attempt)

        try:
            if errors:
                user = self._repair_user(prompt, errors, previous)
                system = load_prompt("repair")
            else:
                user = self._parse_user(prompt)
                system = load_prompt("parse")
            raw = self.client.chat_json(system, user)
            result = parse_payload(extract_json(raw))
            return Interpretation(result=result, mode="llm", attempt=attempt, raw=raw)
        except (LLMError, ParseError, ValueError, KeyError) as exc:
            fallback = rule_based_parse(prompt)
            fallback.assumptions.append(f"LLM 失败（{type(exc).__name__}: {str(exc)[:160]}），已回落到规则解析")
            return Interpretation(result=fallback, mode="rules", attempt=attempt, error=str(exc)[:300])

    def _parse_user(self, prompt: str) -> str:
        return (
            f"用户的一句话：\n{prompt}\n\n"
            f"可用参数 JSON Schema（单位毫米）：\n{json.dumps(schema_for_llm(), ensure_ascii=False)}\n\n"
            "只输出 JSON 对象，不要解释。"
        )

    def _repair_user(self, prompt: str, errors: list[str], previous: dict | None) -> str:
        prev = json.dumps(previous or {}, ensure_ascii=False)
        errs = "\n".join(f"- {e}" for e in errors)
        return (
            f"原始需求：{prompt}\n\n上一次解析出的参数：{prev}\n\n"
            f"校验失败原因：\n{errs}\n\n"
            "请修正参数，只输出 JSON 对象。不要改变用户明确要求的尺寸与载荷。"
        )


def hint_questions(prompt: str) -> list[str]:
    return ambiguity_questions(prompt)
