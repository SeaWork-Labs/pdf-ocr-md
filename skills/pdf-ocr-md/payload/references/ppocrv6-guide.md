# PP-OCRv6 完整指南

> 来源: pdf-ocr-md v3.5.0 SKILL.md F 节 | 更新: 2026-11-18（实测校准：模型体积、目录命名、关键字段边界）

## 概述

PaddleOCR 最新 v6 模型家族（官方 v3.7.0, 2026-06-11），使用 ONNX Runtime + DirectML/CoreML 本地推理。
三档可选：**Tiny (~6MB) / Small (~31MB) / Medium (~133MB)**（实测体积，2026-11-18）。

**新特性（vs v3.3.0 知识库）**：
- 🔥 **统一 50 语言模型**：中文/英文/日文 + 46 种拉丁语言，无需切换模型
- 🔥 **Apple Silicon CoreML 加速**：M 系列芯片自动启用（安装 `onnxruntime-silicon`）
- 🔥 **浏览器端运行**：Tiny 模型通过 ONNX Runtime Web 零依赖运行
- 🔥 **Web 工作台**：FastAPI + 单页 UI，拖拽上传、批量处理、结果导出(CSV/Markdown/Excel)

## ⚠️ 定位边界：PP-OCRv6 不适合关键字段

**实测（12 页扫描件压测，2026-11-18）**：

| 字段 | PP-OCRv6 Tiny | PP-OCRv6 Medium | PaddleOCR v4 |
|------|---------------|------------------|--------------|
| 金额 `12,345.67` | **0/12** | **0/12** | **12/12** |
| 编号 `HT-2026-0001` | 不保证 | 不保证 | ✅ |
| 普通正文 | ✅ | ✅ | ✅ |

**本机独立复现（2026-11-18，中文测试图）**：三档对金额 `12,345.67` 全部输出 `12.345.6/`（千分位变小数点、小数位丢失），编号 `HT-2026-0001` 三档均丢末位 `1` → 与外部机器结论一致。

**失败模式特征**：PP-OCRv6 识别错金额时 **confidence 仍显示 0.95+**（不是低置信度），因此**不能靠置信度筛出错误行**，只能靠通道分流。

**结论**：PP-OCRv6 定位是**快速全文预览**，**不做关键字段通道**。金额、编号、公章、签名必须走 PaddleOCR v4。

## 模型来源

| 来源 | 链接 | 用途 |
|------|------|------|
| **ModelScope（魔搭）** | https://www.modelscope.cn/collections/PaddlePaddle/PP-OCRv6 | **脚本首选**（`download_models.sh` 第 1 顺位）|
| **hf-mirror.com** | HF 镜像 | 脚本第 2 顺位（设 `HF_ENDPOINT=https://hf-mirror.com`）|
| bj.bcebos.com | 百度对象存储 | 镜像备选 |
| PaddleOCR 官方 | https://github.com/PaddlePaddle/PaddleOCR | 模型研发、论文、v3.7.0 API |
| HuggingFace | https://huggingface.co/collections/PaddlePaddle/pp-ocrv6 | 模型下载（国内常不可达）|
| ppocrv6-studio | https://github.com/andyhuo520/ppocrv6-studio | 本地工作台、Web UI、CoreML 加速 |

## 安装

```bash
# 创建虚拟环境并安装
python3 -m venv ~/.venvs/ppocrv6
~/.venvs/ppocrv6/bin/pip install onnxruntime opencv-python-headless numpy Pillow PyMuPDF

# macOS Apple Silicon 用户：替换为标准 onnxruntime
~/.venvs/ppocrv6/bin/pip install onnxruntime-silicon

# 下载模型（镜像优先，内建 魔搭 modelscope → hf-mirror → GitHub 三级回退）
bash scripts/download_models.sh all
# 或只下载指定档位: tiny / small / medium
```

### 模型目录结构（必须严格对应）

```
~/.workbuddy/.venvs/ppocrv6_models/
├── ppocrv6_onnx/              ← tiny（⚠️ 不带 tier 后缀）
│   ├── det/inference.onnx
│   └── rec/inference.onnx
│       ├── inference.yml      ← ✅ 字符字典正确来源（必须存在）
│       └── char_dict.json     ← 兜底
├── ppocrv6_small_onnx/
└── ppocrv6_medium_onnx/
```

> ⚠️ `rec/inference.yml` 缺失会导致字典索引错位 → 乱字符（confidence 虚高）。详见本文末尾「故障排查」。

## CLI 命令

```bash
# Tiny 模型（极速，~6MB，可浏览器运行）
python scripts/pdf_ocr_v6.py input.jpg --tier tiny --device cpu -o output.txt

# Small 模型（均衡，~31MB）
python scripts/pdf_ocr_v6.py input.jpg --tier small --device cpu -o output.txt

# Medium 模型（高精度，~133MB）
python scripts/pdf_ocr_v6.py input.pdf --tier medium --device cpu -o ./output

# 指定最低置信度
python scripts/pdf_ocr_v6.py input.jpg --tier medium --min-conf 0.6 --device cpu -o output.txt
```

> ⚠️ `--device` 默认 **`cpu`**。用 `gpu` 需先装 `onnxruntime-directml`（Intel/AMD）或 `onnxruntime-silicon`（Apple M），否则自动回退 CPU。

## 输出

```
output/
├── input.txt      ← 纯文本（每页分段）
└── input.json     ← 完整结果（含置信度、文本框坐标）
```

### 输出路径规则

| `-o` 取值 | 输入 | 行为 |
|-----------|------|------|
| `out.txt` / `out.json` | 单图 | 输出**文件**（`out.txt` + `out.json`）|
| 任意值（含 `out.txt`）| **多页 PDF** | 按**目录**处理，产物在 `out.txt/out.txt` + `out.txt/out.json`，并打印提示 |
| 不传 | 任意 | 当前目录 `<basename>_ocr.txt` + `<basename>_ocr.json` |

### JSON 结构

```json
{
  "engine": "PP-OCRv6 medium",
  "model_size": "133 MB",
  "pages": [
    {
      "page": 1,
      "results": [
        { "text": "文本内容", "confidence": 0.96, "box": [[x1,y1],[x2,y2],[x3,y3],[x4,y4]] }
      ]
    }
  ]
}
```

- `box`：文本框四角坐标（原图像素）
- `confidence`：识别置信度。**⚠️ 高置信度 ≠ 正确**（字典错位时恒为 1.0）

## 模型档位对比

| 档位 | 目录 | 实测体积 | 适用场景 |
|------|------|---------|---------|
| Tiny | `ppocrv6_onnx` | 6.3 MB | 快速预览、浏览器端运行、批量处理 |
| Small | `ppocrv6_small_onnx` | 31 MB | 日常使用，性能均衡 |
| Medium | `ppocrv6_medium_onnx` | 133 MB | 正文高精度（**非关键字段**）|

## 性能参考

| 平台 | Tiny | Small | Medium |
|------|------|-------|--------|
| **本机实测（16 核 CPU，12 页扫描件）** | **~6s** | — | **~12s** |
| Apple M4 (CoreML) | ~3s | ~8s | ~15s |
| Intel CPU (OpenVINO, 5.2x) | ~6s | ~15s | ~30s |
| Intel CPU (标准) | ~8s | ~15s | ~30s |
| 浏览器 (WASM) | ~12s | — | — |

> 官方数据：medium 模型在 A100 GPU 上仅需 0.13 秒。
> **本机数据为实测，其余为官方/经验值。**

## 文档类型建议

| 文档类型 | 推荐档位 | 理由 |
|---------|---------|------|
| 平整扫描件 | Tiny 或 Small | 速度优先 |
| 手机拍照件 | Small | 平衡速度与准确率 |
| 复杂文档/小字 | **Medium** | 精度优先 |
| 点阵字体/轮胎压印 | **Medium** | 边缘场景需最高精度 |
| 多语言文档 | Medium | 统一 50 语言模型需要 medium 档位 |
| 批量处理 | Tiny | 优先速度 |
| **含金额/编号/签章** | **不走本通道** | **改用 PaddleOCR v4（见 §定位边界）** |

## Web 工作台（新增）

ppocrv6-studio 提供 FastAPI Web 工作台，适合交互式 OCR：

```bash
# 启动 Web 工作台（端口 8765）
python webapp/server.py
```

功能：拖拽上传、批量处理、剪贴板粘贴、历史记录网格、结果导出(CSV/Markdown/Excel)、模型档位切换、CoreML 开关。

## 浏览器 Demo（新增）

Tiny 模型可完全在浏览器内运行，无需服务器：

- `ppocrv6_browser.html` — 通过 ONNX Runtime Web 加载，零依赖

## 迁移说明

> PP-OCRv6 是比 PP-OCRv4 更轻量、效果更好的新一代模型。
> 默认 GPU 加速（DirectML / CoreML），CPU 5-6x 提速。无 GPU 时自动回退 CPU。
> 官方 v3.7.0 (2026-06-11) 发布，旧版 PaddleOCR（PP-OCRv4）管线保留为备选。
> 准确率参考：OmniDocBench 文本块编辑距离 Medium 0.425 / Small 0.443 / Tiny 0.446（越低越好）。

## 故障排查

### 输出乱字符（2026-08-05 已修复，2026-11-18 补强）

**症状**：OCR "成功"但输出乱字符（如"愿菜昵倩携壺斕"），confidence 却全 1.0

**根因**：`pdf_ocr_v6.py` 字典加载优先级错误——优先用 `char_dict.json`，但它与下载的 ONNX 模型类别数不匹配：
- tiny: 模型 6906 类 / char_dict.json 18385 项 → 索引错位
- small/medium: 模型 18710 类 / char_dict.json 18385 项 → 索引错位
- 正确来源：`inference.yml` 的 `character_dict`（tiny 6904+2 / small·medium 18708+2 = 精确匹配模型类别数）

**修复**：字典加载优先级改为 inference.yml 优先，char_dict.json 兜底；并补上 `self.char_dict = None` 初始化（否则 inference.yml 缺失时会 AttributeError 崩溃）。

**教训**：模型 confidence 高 ≠ 识别正确——"模型加载成功 + 高置信度"可能仍是错误输出（字典错位时就是虚信息）。

**验证**：《臣服实验》封面 F1 从 0.00 → 0.60，命中字段 grounding 100%。

### 国内网络不可达（2026-11-18 新增）

`huggingface.co` / `github.com` 常不可达 → 用 `bash scripts/download_models.sh all`（内建 魔搭 modelscope → hf-mirror → GitHub 三级回退）。详见 `references/network-and-troubleshooting.md`。
