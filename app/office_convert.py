"""旧版 Office 文件转换：.doc/.ppt → .docx/.pptx。

优先使用本机已安装的 Microsoft Word / PowerPoint；找不到或失败时尝试 WPS。
转换通过 PowerShell COM 完成，不引入额外 Python 依赖。转换只发生在 data 目录下的临时目录，
函数返回新格式字节，不改动用户原文件。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import config


class ConvertError(RuntimeError):
    pass


_WORD_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$app = $null
try {
  $app = New-Object -ComObject $env:GAOSHU_CONVERT_PROGID
  try { $app.Visible = $false } catch {}
  try { $app.DisplayAlerts = 0 } catch {}
  try { $app.AutomationSecurity = 3 } catch {}
  $doc = $app.Documents.Open($env:GAOSHU_CONVERT_IN, $false, $true)
  try {
    try { $doc.SaveAs2($env:GAOSHU_CONVERT_OUT, 16) }
    catch { $doc.SaveAs($env:GAOSHU_CONVERT_OUT, 16) }
  } finally {
    try { $doc.Close($false) } catch {}
  }
} finally {
  if ($app) { try { $app.Quit() } catch {} }
}
"""

_PPT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$app = $null
try {
  $app = New-Object -ComObject $env:GAOSHU_CONVERT_PROGID
  try { $app.Visible = $false } catch {}
  try { $app.DisplayAlerts = 0 } catch {}
  try { $app.AutomationSecurity = 3 } catch {}
  $pres = $app.Presentations.Open($env:GAOSHU_CONVERT_IN, $true, $false, $true)
  try {
    $pres.SaveAs($env:GAOSHU_CONVERT_OUT, 24)
  } finally {
    try { $pres.Close() } catch {}
  }
} finally {
  if ($app) { try { $app.Quit() } catch {} }
}
"""


def _powershell() -> str:
    found = shutil.which("powershell") or shutil.which("pwsh")
    if found:
        return found
    for p in (
        r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
        r"C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe",
    ):
        if Path(p).exists():
            return p
    raise ConvertError("未找到 PowerShell，无法调用 Word/WPS 转换旧版 Office 文件。")


def _convert_with(progid: str, kind: str, data: bytes, ext: str, out_ext: str) -> bytes:
    script = _WORD_SCRIPT if kind == "word" else _PPT_SCRIPT
    with tempfile.TemporaryDirectory(prefix="gaoshu_convert_", dir=str(config.DATA_DIR)) as tmp:
        src = Path(tmp) / ("input" + ext)
        out = Path(tmp) / ("output" + out_ext)
        src.write_bytes(data)
        env = os.environ.copy()
        env.update(
            {
                "GAOSHU_CONVERT_PROGID": progid,
                "GAOSHU_CONVERT_IN": str(src),
                "GAOSHU_CONVERT_OUT": str(out),
            }
        )
        try:
            proc = subprocess.run(
                [_powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            raise ConvertError(f"{progid} 转换超时")
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            raise ConvertError(detail[-1] if detail else f"{progid} 转换失败")
        if not out.exists() or out.stat().st_size == 0:
            raise ConvertError(f"{progid} 没有生成转换结果")
        return out.read_bytes()


def convert_legacy(data: bytes, ext: str) -> bytes:
    """把 .doc/.ppt 转成新格式；返回 .docx/.pptx 的字节。"""
    if os.name != "nt":
        raise ConvertError("旧版 .doc/.ppt 自动转换只支持 Windows（需要本机安装 Word 或 WPS）。")
    if ext == ".doc":
        attempts = [
            ("Word.Application", "word", ".docx"),
            ("Word.Application.16", "word", ".docx"),
            ("KWPS.Application", "word", ".docx"),
        ]
    elif ext == ".ppt":
        attempts = [
            ("PowerPoint.Application", "ppt", ".pptx"),
            ("KWPP.Application", "ppt", ".pptx"),
        ]
    else:
        raise ConvertError("只支持转换旧版 .doc 和 .ppt")
    errors = []
    for progid, kind, out_ext in attempts:
        try:
            return _convert_with(progid, kind, data, ext, out_ext)
        except ConvertError as e:
            errors.append(f"{progid}: {e}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{progid}: {e}")
    detail = "；".join(errors[-3:])
    raise ConvertError(
        "没能自动转换旧版 Office 文件。请确认本机已安装并首次启动过 Microsoft Word/WPS，"
        "或把文件另存为 .docx/.pptx 后重新上传。"
        + (f"（{detail[:300]}）" if detail else "")
    )
