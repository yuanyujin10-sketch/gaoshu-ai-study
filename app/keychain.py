"""macOS Keychain 读取/写入。

只在 macOS 上启用；Windows 仍使用 DPAPI。这里通过系统自带的 `security`
命令行访问登录钥匙串，不引入额外 Python 依赖，也不把密钥写入日志。

注意：`security add-generic-password -w` 会把秘密作为命令行参数传给该进程，
同机同用户理论上可在极短时间内从进程列表中看到。项目不记录、不打印该参数，
钥匙串中的条目本身仍由 macOS 访问控制保护。
"""
from __future__ import annotations

import os
import subprocess
import sys

SERVICE = os.environ.get("GAOSHU_KEYCHAIN_SERVICE", "com.gaoshu.ai-study")
SECURITY = "/usr/bin/security"


class KeychainError(OSError):
    pass


def available() -> bool:
    return sys.platform == "darwin" and os.path.exists(SECURITY)


def enabled() -> bool:
    return os.environ.get("GAOSHU_KEYCHAIN", "").strip().lower() in ("1", "true", "yes", "on")


def _security(args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [SECURITY, *args],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise KeychainError(f"无法访问 macOS Keychain：{exc}") from exc


def _error_detail(proc: subprocess.CompletedProcess[str]) -> str:
    text = (proc.stderr or proc.stdout or "").strip()
    lines = [line for line in text.splitlines() if line.strip()]
    return ("：" + lines[-1][:200]) if lines else ""


def get_password(account: str) -> str:
    proc = _security(["find-generic-password", "-s", SERVICE, "-a", account, "-w"])
    # security 的退出码 44 表示条目不存在。
    if proc.returncode == 44:
        return ""
    if proc.returncode != 0:
        raise KeychainError("读取 Keychain 失败" + _error_detail(proc))
    return proc.stdout.rstrip("\r\n")


def set_password(account: str, value: str) -> None:
    proc = _security(
        ["add-generic-password", "-U", "-s", SERVICE, "-a", account, "-w", value]
    )
    if proc.returncode != 0:
        raise KeychainError("写入 Keychain 失败" + _error_detail(proc))


def delete_password(account: str) -> None:
    proc = _security(["delete-generic-password", "-s", SERVICE, "-a", account])
    if proc.returncode not in (0, 44):
        raise KeychainError("删除 Keychain 条目失败" + _error_detail(proc))
