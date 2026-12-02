# pdf2md — PaddleOCR v4 关键字段通道指南

> 适用版本：pdf-ocr-md v3.5.1
> 定位：**关键字段通道**（金额 / 编号 / 公章 / 签名 / 正式引用）
> 与 `pdf_ocr_v6.py`（PP-OCRv6）的分工见文末「两条通道怎么选」。

---

## 一、为什么需要独立通道

12 页扫描件压测（2026-11-18，本机实测）：

| 引擎 | 金额 `12,345.67` 还原率 | 页数完整 | 备注 |
|------|------------------------|---------|------|
| PP-OCRv6 Tiny | **0/12** | 12/12 | 快速预览可用 |
| PP-OCRv6 Small | 未测（推定同样不可靠） | — | — |
| PP-OCRv6 Medium | **0/12** | 12/12 | 精度最高但金额仍失败 |
| **PaddleOCR v4** | **12/12** | 12/12 | 关键字段唯一可靠通道 |

**结论**：PP-OCRv6 的价值是速度与「正文可读」，**不是**关键字段精度。
凡是合同金额、单号、合同号、公章、签名，必须走 PaddleOCR v4。

---

## 二、环境搭建（重点：用 Python 3.12）

### 为什么优先 3.12

Python 3.13 移除了 `imghdr`、NumPy 2.0 移除了 `np.sctypes`，PaddleOCR 2.7.3 依赖链仍引用它们，
需手工打补丁（见 `references/paddleocr-py313-compat.md`）。**直接用 3.12 可完全规避**。

### 安装步骤（Windows，Git Bash 示例）

```bash
# ① 建环境（用 3.12，不是 3.13）
python3.12 -m venv ~/.venvs/paddleocr
source ~/.venvs/paddleocr/Scripts/activate

# ② 装依赖
#    paddlepaddle 必须锁 3.0.0 —— 3.3.1 与 paddleocr 2.7.3 报：
#    OneDnnContext does not have the input Filter
pip install paddlepaddle==3.0.0
pip install "numpy>=2" paddleocr==2.7.3

# ③ 换掉 opencv-python（numpy2 ABI 冲突）
pip uninstall opencv-python -y
pip install opencv-python-headless --no-cache-dir

# ④ PDF 渲染（纯 PyPI，免 poppler）
pip install PyMuPDF
```

> ⚠️ **pip 返回 0 ≠ 装成功**。企业环境安全守卫会拦截 pip 的文件写入，退出码 0 但 `import` 必然失败。
> 唯一可靠判据是下面这行：

```bash
python -c "import paddle, paddleocr, cv2, fitz; print('paddle OK', paddle.__version__)"
```

---

## 三、使用方式

### 直接调用脚本（无需安装 wrapper）

```bash
# PDF → Markdown + JSON
python scripts/pdf2md.py input.pdf -o ./output

# 单图 → Markdown + JSON
python scripts/pdf2md.py page_001.png -o ./output

# 批量（多份输入）
python scripts/pdf2md.py *.pdf -o ./out --batch

# 带逐行置信度（审校场景）
python scripts/pdf2md.py input.pdf -o ./output --with-confidence

# 提速（关闭方向分类，倒置页面慎用）
python scripts/pdf2md.py input.pdf -o ./output --no-angle-cls

# 高 DPI（小字号/密集表格）
python scripts/pdf2md.py input.pdf -o ./output --dpi 400
```

### 装成全局命令（可选）

```bash
# Windows Git Bash
cat > ~/.local/bin/pdf2md << 'EOF'
#!/usr/bin/env bash
exec "~/.venvs/paddleocr/Scripts/python.exe" "$(dirname "$0")/../../.workbuddy/skills/pdf-ocr-md/scripts/pdf2md.py" "$@"
EOF
chmod +x ~/.local/bin/pdf2md
```

---

## 四、输出

`<输出目录>/` 下固定生成两个文件：

| 文件 | 内容 |
|------|------|
| `<basename>.md` | 结构化 Markdown，`## 第 N 页` 分节，页内按阅读顺序逐行输出 |
| `<basename>.json` | 结构化结果，字段见下 |

### JSON 结构

```json
{
  "engine": "paddleocr-v4",
  "model": "PP-OCRv4",
  "source": "input.pdf",
  "dpi": 300,
  "pages": [
    {
      "page": 1,
      "results": [
        {
          "text": "合同金额：12,345.67 元",
          "confidence": 0.9812,
          "box": [[120.0, 340.0], [880.0, 341.0], [879.0, 372.0], [121.0, 370.0]]
        }
      ]
    }
  ]
}
```

| 字段 | 含义 |
|------|------|
| `engine` | 固定 `paddleocr-v4`（便于与 PP-OCRv6 结果合并比对） |
| `pages[].page` | 页码，从 1 开始 |
| `pages[].results[].text` | 识别文本 |
| `pages[].results[].confidence` | 置信度 0~1 |
| `pages[].results[].box` | 四点包围盒（像素），用于定位复核 |

---

## 五、性能

| 项 | 实测值 |
|----|--------|
| 单页 | ~1.7s |
| 12 页 PDF | ~20s |
| 内存峰值 | 300MB - 1GB |

> ⚠️ 本机内存日常可用仅约 3GB，**OCR 引擎不要并行跑**。

---

## 六、故障排查

| 现象 | 原因 | 修复 |
|------|------|------|
| `OneDnnContext does not have the input Filter` | paddlepaddle 版本过高 | `pip install paddlepaddle==3.0.0` |
| `numpy.core.multiarray failed to import` | opencv-python 与 numpy2 ABI 冲突 | `pip uninstall opencv-python -y && pip install opencv-python-headless` |
| `ModuleNotFoundError: imghdr` | Python 3.13 移除该模块 | 改用 Python 3.12，或打 shim（见 py313-compat 文档） |
| `DLL load failed while importing _cython_blas` | Windows 安全策略拦截无签名 DLL | 用预编译 wheel；或换 Linux/WSL2 |
| `poppler not found` | pdf2image 缺二进制 | 改用 PyMuPDF（脚本已默认优先） |
| pip 退出 0 但 import 失败 | 安全守卫拦截写入 | 以 import + 最小推理为准 |
| 识别结果整体乱码 | 字符字典错位 | 仅影响 PP-OCRv6；用 `pdf_ocr_v6.py` 的字典诊断输出定位 |
| 倒置页面识别失败 | 方向分类被关 | 去掉 `--no-angle-cls` |

---

## 七、两条通道怎么选

| 场景 | 通道 | 命令 |
|------|------|------|
| 快速通读、找某段内容 | PP-OCRv6 tiny/small | `python scripts/pdf_ocr_v6.py input.pdf --tier small --device cpu -o ./out` |
| 常规文档正式存档 | PP-OCRv6 medium | `python scripts/pdf_ocr_v6.py input.pdf --tier medium --device cpu -o ./out` |
| **金额 / 编号 / 公章 / 签名** | **PaddleOCR v4** | `python scripts/pdf2md.py input.pdf -o ./out` |
| 手机拍照、弯曲页面 | 先预处理再 OCR | `python scripts/pdf_preprocess.py input.pdf -o ./pre --all` |
| 需要表格/版面结构 | 结构化解析 | `python scripts/pdf_parse_structured.py input.pdf -o ./out`（依赖 docling，非必选） |

**推荐双通道流程**：先用 PP-OCRv6 快速通读定位疑点页 → 对关键页用 `pdf2md.py` 精读复核。
这样既快又不漏关键字段。
