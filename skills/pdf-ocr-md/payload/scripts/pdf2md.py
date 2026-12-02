#!/usr/bin/env python3
"""
pdf2md.py — PaddleOCR v4 扫描件 → 结构化 Markdown CLI

定位：
  PP-OCRv6 (`pdf_ocr_v6.py`) 是**快速全文预览**通道, 不适合关键字段。
  本脚本走 **PaddleOCR v4 (PP-OCRv4)**, 用于关键字段通道:
  金额 / 编号 / 公章 / 签名 / 正式引用场景。

实测依据（12 页压测, 2026-11-18）：
  金额 `12,345.67` 还原率 — PP-OCRv6 tiny 0/12, medium 0/12; PaddleOCR v4 12/12。

依赖：
  - Python **3.12 优先**（3.13 需按 references/paddleocr-py313-compat.md 打补丁）
  - paddlepaddle==3.0.0（**不要 3.3.1**，会报 OneDnnContext does not have the input Filter）
  - paddleocr==2.7.3
  - opencv-python-headless（**不要 opencv-python**，numpy2 ABI 冲突）
  - PyMuPDF（PDF 渲染，免 poppler）

安装：
  python3.12 -m venv ~/.venvs/paddleocr
  ~/.venvs/paddleocr/bin/pip install paddlepaddle==3.0.0 "numpy>=2" paddleocr==2.7.3
  ~/.venvs/paddleocr/bin/pip uninstall opencv-python -y
  ~/.venvs/paddleocr/bin/pip install opencv-python-headless PyMuPDF

用法：
  # PDF → Markdown
  python scripts/pdf2md.py input.pdf -o ./output

  # 单图 → Markdown
  python scripts/pdf2md.py page_001.png -o ./output

  # 多份输入（批量）
  python scripts/pdf2md.py *.pdf -o ./out --batch

  # 同时导出逐行置信度（审校用）
  python scripts/pdf2md.py input.pdf -o ./output --with-confidence

输出：
  <out>/<basename>.md      结构化 Markdown
  <out>/<basename>.json    结构化结果（text / confidence / box）
"""

import argparse
import json
import os
import sys
import traceback
from pathlib import Path


# ── 依赖检测（逐个，报缺哪个）──────────────────────────────

def check_deps():
    missing = []
    try:
        import cv2  # noqa: F401
    except ImportError:
        missing.append("opencv-python-headless")
    try:
        import numpy  # noqa: F401
    except ImportError:
        missing.append("numpy")
    try:
        import paddle  # noqa: F401
    except ImportError:
        missing.append("paddlepaddle==3.0.0")
    try:
        import paddleocr  # noqa: F401
    except ImportError:
        missing.append("paddleocr==2.7.3")
    try:
        import fitz  # noqa: F401
    except ImportError:
        missing.append("PyMuPDF")

    if missing:
        print("[ERROR] 缺少依赖: " + ", ".join(missing))
        print("        安装命令: pip install " + " ".join(missing))
        print("        注: 请使用 Python 3.12；paddlepaddle 锁 3.0.0（3.3.1 会报 OneDnnContext 错误）")
        sys.exit(1)

    try:
        import paddle
        ver = getattr(paddle, "__version__", "unknown")
        if ver.startswith("3.3") or ver.startswith("3.2"):
            print(f"[WARN] paddlepaddle {ver} 与 paddleocr 2.7.3 存在 OneDnnContext 兼容问题，"
                  f"建议降级到 3.0.0: pip install paddlepaddle==3.0.0")
    except Exception:
        pass


# ── PDF 渲染（PyMuPDF 优先, pdf2image 回退）─────────────────

def render_pdf(pdf_path, dpi=300):
    """PDF → PIL Image 列表"""
    try:
        import fitz
        from PIL import Image
        import io

        doc = fitz.open(pdf_path)
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        images = []
        for page in doc:
            pix = page.get_pixmap(matrix=matrix)
            images.append(Image.open(io.BytesIO(pix.tobytes("png"))))
        doc.close()
        return images
    except ImportError:
        pass
    except Exception as exc:
        print(f"[WARN] PyMuPDF 渲染失败 ({exc}), 回退 pdf2image")

    try:
        from pdf2image import convert_from_path
    except ImportError:
        print("[ERROR] PDF 渲染后端不可用: pip install PyMuPDF")
        sys.exit(1)
    try:
        return convert_from_path(pdf_path, dpi=dpi)
    except Exception as exc:
        print(f"[ERROR] pdf2image 渲染失败: {exc}（需安装 poppler）")
        sys.exit(1)


def load_images(path, dpi=300):
    """输入路径 → PIL Image 列表（PDF 多页 / 单图）"""
    from PIL import Image

    suffix = Path(path).suffix.lower()
    if suffix == ".pdf":
        return render_pdf(path, dpi=dpi)
    return [Image.open(path)]


# ── OCR 引擎 ────────────────────────────────────────────────

def build_engine(use_angle_cls=True):
    from paddleocr import PaddleOCR

    kwargs = dict(lang="ch", use_angle_cls=use_angle_cls, show_log=False)
    try:
        return PaddleOCR(**kwargs)
    except TypeError:
        kwargs.pop("show_log", None)
        return PaddleOCR(**kwargs)


def ocr_image(engine, image):
    """单图 OCR → [{text, confidence, box}, ...]"""
    result = engine.ocr(image)
    if not result:
        return []
    # paddleocr 2.x 返回 [[ [box, (text, conf)], ... ]]
    page = result[0]
    if not page:
        return []
    items = []
    for line in page:
        try:
            box, (text, conf) = line[0], line[1]
            items.append({
                "text": text,
                "confidence": round(float(conf), 4),
                "box": [[round(float(x), 1), round(float(y), 1)] for x, y in box],
            })
        except (IndexError, TypeError, ValueError):
            continue
    return items


# ── Markdown 组装 ───────────────────────────────────────────

def to_markdown(pages, source_name, with_confidence=False):
    lines = [
        f"# {Path(source_name).stem} — OCR 识别结果",
        "",
        "> 引擎: PaddleOCR PP-OCRv4 (简体中文)",
        f"> 页数: {len(pages)}",
        "> 用途: 关键字段通道（金额 / 编号 / 公章 / 签名）",
        "",
        "---",
        "",
    ]
    for idx, items in enumerate(pages, start=1):
        lines.append(f"## 第 {idx} 页")
        lines.append("")
        if not items:
            lines.append("> （本页未识别到文字）")
            lines.append("")
            continue
        for it in items:
            if with_confidence:
                lines.append(f"{it['text']}  <!-- conf={it['confidence']:.2f} -->")
            else:
                lines.append(it["text"])
        lines.append("")
    return "\n".join(lines)


# ── 主流程 ──────────────────────────────────────────────────

def process_one(path, args):
    images = load_images(path, dpi=args.dpi)
    engine = build_engine(use_angle_cls=not args.no_angle_cls)

    pages = []
    for i, img in enumerate(images, start=1):
        items = ocr_image(engine, img)
        pages.append(items)
        if not args.quiet:
            print(f"  第 {i}/{len(images)} 页: {len(items)} 个文本块")

    stem = Path(path).stem
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)

    md_path = out_dir / f"{stem}.md"
    md_path.write_text(
        to_markdown(pages, path, with_confidence=args.with_confidence),
        encoding="utf-8")

    json_path = out_dir / f"{stem}.json"
    json_path.write_text(json.dumps({
        "engine": "paddleocr-v4",
        "model": "PP-OCRv4",
        "source": str(path),
        "dpi": args.dpi,
        "pages": [{"page": i + 1, "results": items}
                  for i, items in enumerate(pages)],
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    if not args.quiet:
        print(f"[OK] {md_path}")
        print(f"[OK] {json_path}")
    return md_path, json_path


def main():
    parser = argparse.ArgumentParser(
        description="PaddleOCR v4 扫描件 → 结构化 Markdown（关键字段通道）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s input.pdf -o ./output
  %(prog)s page_001.png -o ./output
  %(prog)s a.pdf b.pdf -o ./out --batch
  %(prog)s input.pdf -o ./output --with-confidence

说明:
  - 输出目录固定生成 <basename>.md 与 <basename>.json 两个文件
  - 本脚本定位为「关键字段」通道；快速全文预览请用 scripts/pdf_ocr_v6.py
        """
    )
    parser.add_argument("inputs", nargs="+", help="输入 PDF 或图片（可多个）")
    parser.add_argument("-o", "--output", default="./pdf2md_out", help="输出目录")
    parser.add_argument("--dpi", type=int, default=300, help="PDF 渲染 DPI（默认 300）")
    parser.add_argument("--batch", action="store_true", help="批量模式：逐个处理所有输入")
    parser.add_argument("--with-confidence", action="store_true",
                        help="Markdown 中附带逐行置信度（审校用）")
    parser.add_argument("--no-angle-cls", action="store_true",
                        help="关闭方向分类模型（提速约 20%%，倒置页面慎用）")
    parser.add_argument("--quiet", action="store_true", help="静默模式")
    args = parser.parse_args()

    check_deps()

    if len(args.inputs) == 1 and not args.batch:
        process_one(args.inputs[0], args)
    else:
        for p in args.inputs:
            if not args.quiet:
                print(f"[处理] {p}")
            try:
                process_one(p, args)
            except Exception:
                print(f"[ERROR] {p} 处理失败:\n{traceback.format_exc()}")


if __name__ == "__main__":
    main()
