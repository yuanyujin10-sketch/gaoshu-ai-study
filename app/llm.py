"""OpenAI 兼容的 AI 服务调用层（用户自带 API Key）。"""
from __future__ import annotations

import json
import re
from typing import Any

import httpx

from . import security
from .config import PROVIDER_PRESETS
from .db import connect

DEFAULT_TIMEOUT = 90.0


class LLMError(Exception):
    """对用户友好的 AI 调用错误。"""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.message = message
        self.status = status


def _api_root(base_url: str) -> str:
    root = (base_url or "").strip().rstrip("/")
    if not root:
        raise LLMError("API 地址为空，请先在「我的 API Key」中填写。")
    if not root.endswith("/v1"):
        root += "/v1"
    return root


def _headers(key: str) -> dict:
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": "gaoshu-ai-study/1.0",
    }


def _friendly_status(status: int, body: str) -> str:
    if status in (401, 403):
        return "API Key 无效或没有权限，请检查 Key 是否正确。"
    if status == 402:
        return "API 账户余额不足，请先充值。"
    if status == 429:
        return "请求过于频繁或额度已用尽，请稍后再试或检查余额。"
    if status == 404:
        return "API 地址或模型名称不对，请检查「API 地址」和「模型」设置。"
    detail = re.sub(r"\s+", " ", (body or "")[:200])
    return f"AI 服务返回错误（{status}）{('< ' + detail) if detail else ''}"


def get_config_for_user(conn, user_id: int) -> dict | None:
    """读取并解密用户的 API Key 配置；没有配置返回 None。"""
    row = conn.execute("SELECT * FROM api_keys WHERE user_id = ?", (user_id,)).fetchone()
    if not row:
        return None
    key = security.decrypt_secret(row["key_cipher"])
    if not key:
        return None
    vision_model = row["vision_model"] or ""
    # 兼容旧配置：DeepSeek 预设未单独填视觉模型时，默认用同一个 deepseek-flash 模型读图
    if not vision_model and row["provider"] in ("dsh", "deepseek"):
        vision_model = "deepseek-flash"
    return {
        "provider": row["provider"],
        "base_url": row["base_url"],
        "model": row["model"],
        "vision_model": vision_model,
        "key": key,
    }


def get_user_config(user_id: int) -> dict | None:
    with connect() as conn:
        return get_config_for_user(conn, user_id)


def preset(provider: str) -> dict:
    return PROVIDER_PRESETS.get(provider, PROVIDER_PRESETS["custom"])


def validate_config(cfg: dict) -> tuple[bool, str]:
    """调用 /models 检查 Key 是否可用。"""
    try:
        root = _api_root(cfg["base_url"])
    except LLMError as e:
        return False, e.message
    url = root + "/models"
    try:
        r = httpx.get(url, headers=_headers(cfg["key"]), timeout=20.0)
    except httpx.TimeoutException:
        return False, "连接 AI 服务超时，请检查网络或 API 地址。"
    except httpx.HTTPError as e:
        return False, f"无法连接 AI 服务：{e}"
    if r.status_code == 200:
        return True, "API Key 验证通过"
    if r.status_code in (404, 405):
        # 某些兼容网关不实现 /models，视为无法验证，但不阻断保存
        return True, "服务可达（该地址不支持 /models 校验，将在实际调用时验证）"
    return False, _friendly_status(r.status_code, r.text)


def call_chat(
    cfg: dict,
    messages: list[dict],
    *,
    model: str | None = None,
    temperature: float = 0.2,
    timeout: float = DEFAULT_TIMEOUT,
    max_tokens: int | None = None,
    response_format: dict | None = None,
) -> str:
    """调用 /chat/completions，返回助手文本。"""
    model_name = model or cfg.get("model") or ""
    if not model_name:
        raise LLMError("未填写模型名称，请先在「我的 API Key」中配置。")
    url = _api_root(cfg["base_url"]) + "/chat/completions"
    payload: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if response_format:
        payload["response_format"] = response_format
    try:
        r = httpx.post(url, headers=_headers(cfg["key"]), json=payload, timeout=timeout)
        # 有些 OpenAI 兼容网关不支 response_format；失败时去掉它再试一次
        if response_format and r.status_code in (400, 422):
            payload.pop("response_format", None)
            r = httpx.post(url, headers=_headers(cfg["key"]), json=payload, timeout=timeout)
    except httpx.TimeoutException:
        raise LLMError("AI 服务响应超时（可能是网络或模型较慢），请稍后再试。")
    except httpx.HTTPError as e:
        raise LLMError(f"无法连接 AI 服务：{e}")
    if r.status_code != 200:
        raise LLMError(_friendly_status(r.status_code, r.text), status=r.status_code)
    try:
        data = r.json()
        return (data["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMError("AI 服务返回了无法解析的内容，请检查 API 地址是否为 OpenAI 兼容接口。")


def call_vision(
    cfg: dict,
    image_data_url: str,
    prompt: str,
    *,
    system: str = "",
    model: str | None = None,
    timeout: float = 120.0,
) -> str:
    """调用支持视觉的模型（OpenAI 兼容 image_url 格式）。"""
    model_name = model or cfg.get("vision_model") or cfg.get("model") or ""
    if not model_name:
        raise LLMError("未配置视觉模型，请在「我的 API Key」里填写支持识图的模型名称。")
    content: list[dict] = [{"type": "text", "text": prompt}]
    content.append({"type": "image_url", "image_url": {"url": image_data_url}})
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": content})
    url = _api_root(cfg["base_url"]) + "/chat/completions"
    payload = {"model": model_name, "messages": messages, "temperature": 0.1, "stream": False}
    try:
        r = httpx.post(url, headers=_headers(cfg["key"]), json=payload, timeout=timeout)
    except httpx.TimeoutException:
        raise LLMError("AI 识图超时，请稍后再试。")
    except httpx.HTTPError as e:
        raise LLMError(f"无法连接 AI 服务：{e}")
    if r.status_code != 200:
        raise LLMError(_friendly_status(r.status_code, r.text), status=r.status_code)
    try:
        data = r.json()
        return (data["choices"][0]["message"]["content"] or "").strip()
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMError("AI 服务返回了无法解析的内容。")


def parse_json_block(text: str) -> dict | None:
    """从模型回复里提取 JSON 对象（允许 ```json 围栏、前后有解释文字）。"""
    if not text:
        return None
    t = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", t, re.DOTALL)
    candidates = []
    if fence:
        candidates.append(fence.group(1))
    start, end = t.find("{"), t.rfind("}")
    if start != -1 and end > start:
        candidates.append(t[start : end + 1])
    candidates.append(t)
    for c in candidates:
        try:
            obj = json.loads(c)
            if isinstance(obj, dict):
                return obj
        except (ValueError, TypeError):
            continue
    # 最后一个兜底：从每个 { 开始用 raw_decode 找完整 JSON（处理花括号/字符串/围栏）
    decoder = json.JSONDecoder()
    for i, ch in enumerate(t):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(t[i:])
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict):
            return obj
    return None
