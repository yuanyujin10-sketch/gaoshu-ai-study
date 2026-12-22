"""应考首页的「使用前自检」：账号、AI、资料库和本机组件一次检查完。"""
from __future__ import annotations

import base64
import io
import os
import shutil
import tempfile
from pathlib import Path

from . import bank, config, crops, kb, llm
from .billing import is_active
from .utils import now_iso


class PreflightError(RuntimeError):
    pass


def _item(group: str, key: str, label: str, status: str, detail: str, action: dict | None = None) -> dict:
    return {
        "group": group,
        "id": key,
        "label": label,
        "status": status,
        "detail": detail,
        "action": action,
    }


def _plan_label(user: dict) -> str:
    if user.get("is_admin"):
        return "管理员"
    plan = user.get("plan") or ""
    active = is_active(user)
    if plan == "test":
        return "测试服（完整功能）"
    if plan == "forever":
        return "永久免费"
    if plan == "trial":
        return "试用中" if active else "试用已结束"
    return "套餐有效" if active else "已到期"


def _ai_key_items(user: dict, cfg: dict | None) -> list[dict]:
    items = []
    if not cfg:
        items.append(_item("AI 服务", "api_key", "API Key 已配置", "fail",
                           "还没有配置 API Key；AI 老师、资料分析、模拟卷答疑和 AI 客服在线回答都需要它。",
                           {"label": "去配置", "view": "key"}))
        items.append(_item("AI 服务", "text_model_config", "文本模型", "fail",
                           "未配置文本模型", {"label": "去配置", "view": "key"}))
        items.append(_item("AI 服务", "vision_model_config", "视觉模型", "fail",
                           "未配置视觉模型；图片识别、扫描页兜底会不可用。", {"label": "去配置", "view": "key"}))
    else:
        provider = str(cfg.get("provider") or "自定义")
        base_url = str(cfg.get("base_url") or "")
        detail = f"{provider} · {base_url}（Key 已加密保存）"
        items.append(_item("AI 服务", "api_key", "API Key 已配置", "ok", detail,
                           {"label": "查看", "view": "key"}))
        model = str(cfg.get("model") or "").strip()
        items.append(_item("AI 服务", "text_model_config", "文本模型", "ok" if model else "fail",
                           model or "未填写文本模型", {"label": "去配置", "view": "key"} if not model else None))
        vision = str(cfg.get("vision_model") or "").strip()
        items.append(_item("AI 服务", "vision_model_config", "视觉模型", "ok" if vision else "warn",
                           vision or "未填写视觉模型；图片识别不可用", None if vision else {"label": "去配置", "view": "key"}))
    return items


def _vision_test_image() -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (240, 120), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 72)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    draw.text((70, 18), "42", fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _office_status() -> tuple[str, str]:
    names: list[str] = []
    if os.name == "nt":
        try:
            import winreg

            for progid in (
                "Word.Application",
                "KWPS.Application",
                "PowerPoint.Application",
                "KWPP.Application",
            ):
                try:
                    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, progid):
                        names.append(progid)
                except OSError:
                    pass
        except Exception:  # noqa: BLE001
            pass
    if not names:
        for exe in ("soffice", "libreoffice"):
            path = shutil.which(exe)
            if path:
                names.append(Path(path).name)
                break
    if names:
        detail = "已检测到：" + "、".join(names) + "；旧版 .doc/.ppt 可以自动转换"
        return "ok", detail
    return "warn", "未检测到 Word/WPS/LibreOffice；旧版 .doc/.ppt 需要另存为 .docx/.pptx（不影响 .pdf/.md/.docx/.pptx/图片）"


def _crop_counts() -> tuple[int, int, int]:
    try:
        full = 0
        q = 0
        a = 0
        for p in crops.CROP_DIR.glob("*.png"):
            stem = p.stem
            if stem.endswith("_q"):
                q += 1
            elif stem.endswith("_a"):
                a += 1
            else:
                full += 1
        return full, q, a
    except Exception:  # noqa: BLE001
        return 0, 0, 0


def run_preflight(user: dict, deep: bool = False) -> dict:
    items: list[dict] = []
    items.append(_item("账号与权限", "account", "登录账号", "ok",
                       f"{user.get('username', '')}（{_plan_label(user)}）"))
    items.append(_item("账号与权限", "access", "当前使用权限", "ok" if is_active(user) else "fail",
                       "当前可以正常使用全部已开放功能" if is_active(user) else "试用已结束；请付款或完成反馈/分享任务解锁",
                       None if is_active(user) else {"label": "去收费与邀请", "view": "billing"}))

    cfg = None
    try:
        cfg = llm.get_user_config(user["id"])
    except Exception as e:  # noqa: BLE001
        items.append(_item("AI 服务", "api_key", "API Key 已配置", "fail", f"读取 API 配置失败：{e}"))
    items.extend(_ai_key_items(user, cfg))

    # 实际调用测试：不点「一键检测全部」时只显示待检测，避免每次打开首页都消耗额度
    if not deep:
        items.append(_item("AI 服务", "text_api", "文本模型实测", "skip",
                           "点击「一键检测全部」后真实调用一次文本模型"))
        items.append(_item("AI 服务", "vision_api", "视觉模型实测", "skip",
                           "点击「一键检测全部」后真实调用一次视觉模型"))
    else:
        if not cfg:
            items.append(_item("AI 服务", "text_api", "文本模型实测", "skip", "未配置 API Key，跳过实测"))
            items.append(_item("AI 服务", "vision_api", "视觉模型实测", "skip", "未配置 API Key，跳过实测"))
        else:
            try:
                answer = llm.call_chat(
                    cfg,
                    [{"role": "user", "content": "请只回复 OK"}],
                    max_tokens=64,
                    timeout=25.0,
                )
                text = (answer or "").strip()
                items.append(_item("AI 服务", "text_api", "文本模型实测", "ok" if text else "fail",
                                   "返回：" + (text[:60] if text else "空内容")))
            except llm.LLMError as e:
                items.append(_item("AI 服务", "text_api", "文本模型实测", "fail", e.message))
            except Exception as e:  # noqa: BLE001
                items.append(_item("AI 服务", "text_api", "文本模型实测", "fail", f"调用失败：{e}"))
            vision = str(cfg.get("vision_model") or "").strip()
            if not vision:
                items.append(_item("AI 服务", "vision_api", "视觉模型实测", "fail", "未配置视觉模型"))
            else:
                try:
                    image_bytes = _vision_test_image()
                    data_url = "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
                    answer = llm.call_vision(
                        cfg,
                        data_url,
                        "图片里的数字是什么？请只回答数字。",
                        system="你是图片识别测试助手，只回答你看到的数字。",
                        model=vision,
                        timeout=35.0,
                    )
                    got = "42" in (answer or "")
                    items.append(_item("AI 服务", "vision_api", "视觉模型实测", "ok" if got else "fail",
                                       ("返回：" + (answer or "").strip()[:60]) if got else
                                       ("模型没有读出测试图里的 42，返回：" + (answer or "").strip()[:80])))
                except llm.LLMError as e:
                    items.append(_item("AI 服务", "vision_api", "视觉模型实测", "fail", e.message))
                except Exception as e:  # noqa: BLE001
                    items.append(_item("AI 服务", "vision_api", "视觉模型实测", "fail", f"调用失败：{e}"))

    # 学习资料
    try:
        k = kb.load_kb()
        ks = k.get("stats") or {}
        ok = int(ks.get("chapters") or 0) > 0 and int(ks.get("sections") or 0) > 0
        items.append(_item("学习资料", "kb", "知识库（AI炼化）", "ok" if ok else "fail",
                           f"{ks.get('chapters', 0)} 章 · {ks.get('sections', 0)} 节 · {ks.get('lectures', 0)} 讲 · {ks.get('lecture_topics', 0)} 个速成课要点"))
    except Exception as e:  # noqa: BLE001
        items.append(_item("学习资料", "kb", "知识库（AI炼化）", "fail", f"知识库加载失败：{e}"))
    try:
        b = bank.load_bank()
        bs = b.get("stats") or {}
        total = int(bs.get("total_cards") or 0)
        items.append(_item("学习资料", "bank", "题库 / 题卡", "ok" if total > 0 else "fail",
                           f"{total} 张题卡（教材例题 {bs.get('textbook_examples', 0)} + 课后习题 {bs.get('exercises', 0)}）"))
    except Exception as e:  # noqa: BLE001
        items.append(_item("学习资料", "bank", "题库 / 题卡", "fail", f"题库加载失败：{e}"))
    full, q, a = _crop_counts()
    crop_status = "ok" if full >= 500 and q >= 500 else ("warn" if full > 0 or q > 0 else "fail")
    items.append(_item("学习资料", "crops", "单题截图", crop_status,
                       f"完整题卡图 {full} 张 · 题目拆分图 {q} 张 · 答案解析图 {a} 张（缺少时可在电脑上运行 tools/build_crops.py 重建）"))
    try:
        pages = bank.source_page_count("textbook_example")
        textbook = bank._find_pdf("textbook_example")
        if textbook:
            items.append(_item("学习资料", "textbook_pdf", "教材 PDF", "ok" if pages else "fail",
                               f"已找到：{textbook.name}（{pages} 页）"))
        elif pages:
            items.append(_item("学习资料", "textbook_pdf", "教材页图", "ok",
                               f"已内置 {pages} 页预渲染教材页，可直接阅读"))
        else:
            items.append(_item("学习资料", "textbook_pdf", "教材 PDF", "fail", "没有找到教材 PDF，课本页无法阅读"))
    except Exception as e:  # noqa: BLE001
        items.append(_item("学习资料", "textbook_pdf", "教材 PDF", "fail", f"检测失败：{e}"))

    # 本机组件
    try:
        import pypdf  # noqa: F401
        import docx  # noqa: F401
        import pptx  # noqa: F401

        items.append(_item("本机组件", "extractors", "资料解析组件", "ok", "PDF / Word / PPT 文本解析组件可用"))
    except Exception as e:  # noqa: BLE001
        items.append(_item("本机组件", "extractors", "资料解析组件", "fail", f"缺少依赖：{e}（请运行 update.cmd）"))

    ocr_available = False
    ocr_name = "RapidOCR"
    try:
        from . import mobile_native

        if mobile_native.native_available():
            ocr_available = True
            ocr_name = "Android ML Kit OCR"
    except Exception:  # noqa: BLE001
        pass
    if not ocr_available:
        try:
            import rapidocr_onnxruntime  # noqa: F401

            ocr_available = True
        except Exception:  # noqa: BLE001
            pass
    if ocr_available:
        if deep:
            try:
                from PIL import Image

                from .extract import _ocr_pil

                with Image.open(io.BytesIO(_vision_test_image())) as img:
                    text = _ocr_pil(img)
                got = "42" in (text or "")
                items.append(_item("本机组件", "ocr", "本地 OCR", "ok" if got else "fail",
                                   "识别测试图：" + (text or "").strip()[:50] if got else f"{ocr_name} 没有读出测试图里的 42"))
            except Exception as e:  # noqa: BLE001
                items.append(_item("本机组件", "ocr", "本地 OCR", "fail", f"OCR 测试失败：{e}"))
        else:
            items.append(_item("本机组件", "ocr", "本地 OCR", "ok",
                               f"{ocr_name} 可用；点击「一键检测全部」可真实识别一张测试图"))
    else:
        items.append(_item("本机组件", "ocr", "本地 OCR", "fail", "本地 OCR 未安装；扫描版 PDF/图片无法本地识别"))

    pdf_ok = False
    try:
        import pymupdf  # noqa: F401
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 50), "test", fontname="helv", fontsize=10)
        pdf_bytes = doc.tobytes()
        doc.close()
        pdf_ok = pdf_bytes.startswith(b"%PDF")
        pdf_detail = "PyMuPDF 可用，模拟卷 PDF 可以生成"
    except Exception:  # noqa: BLE001
        try:
            from PIL import Image
            from .mock_exam import _jpegs_to_pdf

            test_buf = io.BytesIO()
            Image.new("RGB", (2, 2), "white").save(test_buf, format="JPEG")
            pdf_bytes = _jpegs_to_pdf([(test_buf.getvalue(), 2, 2)])
            pdf_ok = pdf_bytes.startswith(b"%PDF")
            pdf_detail = "Android 使用 Pillow 图片 PDF 降级生成"
        except Exception as e:  # noqa: BLE001
            pdf_detail = f"PDF 生成组件不可用：{e}"
    items.append(_item("本机组件", "pdf_generation", "模拟卷 PDF 生成", "ok" if pdf_ok else "fail", pdf_detail))

    office_status, office_detail = _office_status()
    items.append(_item("本机组件", "office_conversion", "旧版 Office 转换", office_status, office_detail))

    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=str(config.DATA_DIR), prefix="preflight_", delete=True) as f:
            f.write(b"ok")
            f.flush()
        items.append(_item("数据与存储", "data_dir", "数据目录可写", "ok", f"数据目录：{config.DATA_DIR}"))
    except Exception as e:  # noqa: BLE001
        items.append(_item("数据与存储", "data_dir", "数据目录可写", "fail", f"数据目录不可写：{e}"))

    counts = {"ok": 0, "warn": 0, "fail": 0, "skip": 0}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    return {
        "ok": counts["fail"] == 0,
        "deep": bool(deep),
        "checked_at": now_iso(),
        "summary": counts,
        "items": items,
    }
