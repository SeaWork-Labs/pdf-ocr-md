# 国内网络适配与故障排查

> 面向中文用户 / 国内网络环境的 pdf-ocr-md 使用指南
> 依据：2026-11-18 本机实测（Windows，GitHub/huggingface 不可达场景）+ 2026-11-18 外部机器验证反馈

---

## 一、网络可达性基线（实测）

不同机器、不同运营商差异很大。**安装前先探测，不要假设**：

```bash
for h in github.com huggingface.co hf-mirror.com bj.bcebos.com pypi.org pypi.tuna.tsinghua.edu.cn; do
  printf "%-32s " "$h"
  curl -s -o /dev/null -w "%{http_code}" --max-time 6 "https://$h" || echo -n "FAIL"
  echo
done
```

**本机（2026-11-18）实测结果**：

| 域名 | 状态 | 用途 |
|------|------|------|
| `pypi.org` | ✅ 200 | pip 装包 |
| `pypi.tuna.tsinghua.edu.cn` | ✅ 302（跳转正常）| pip 清华镜像 |
| `hf-mirror.com` | ✅ 200 | HuggingFace 镜像（脚本第 2 顺位）|
| `github.com` | ✅ 200 | 模型备选源 / winget poppler |
| `huggingface.co` | ❌ **不可达** | HF 官方，须走镜像 |
| `bj.bcebos.com` | ⚠️ 403 | 百度对象存储（根路径 403 属正常，真实文件路径可达）|

> ⚠️ **外部验证机器上 GitHub 与 huggingface 均不可达**，与本机不同 → 文档不能默认 GitHub 可直连。

---

## 二、模型下载：镜像优先

### 2.1 首选方案（推荐）

```bash
# 设置 HF 镜像后用 huggingface-cli 拉取
export HF_ENDPOINT=https://hf-mirror.com
pip install -U huggingface_hub
huggingface-cli download andyhuo520/ppocrv6-studio --local-dir ~/.workbuddy/.venvs/ppocrv6_models/ppocrv6_small_onnx
```

### 2.2 一键脚本（魔搭 → 镜像 → GitHub 三级回退）

```bash
bash scripts/download_models.sh all         # 三档
bash scripts/download_models.sh tiny        # 单档
bash scripts/download_models.sh --check all # 只校验已有模型完整性，不下载
```

脚本内建回退顺序：**modelscope.cn → hf-mirror.com → GitHub Releases**，任一成功即停。
`--check` 模式会逐档输出完整性判据（`det/inference.onnx`、`rec/inference.onnx`、`rec/inference.yml`）与体积。

### 2.3 目录结构要求（`pdf_ocr_v6.py` 强依赖）

```
~/.workbuddy/.venvs/ppocrv6_models/
├── ppocrv6_onnx/              ← tiny（注意：不带 tier 后缀）
│   ├── det/inference.onnx
│   └── rec/inference.onnx
│       ├── inference.yml      ← 字符字典正确来源
│       └── char_dict.json     ← 兜底（可能与模型类别数不匹配）
├── ppocrv6_small_onnx/
└── ppocrv6_medium_onnx/
```

> ⚠️ **`rec/inference.yml` 必须存在**。缺失时脚本会回退到 `char_dict.json`，而后者有 18385 项、tiny 模型只有 6906 类 → **索引错位 → 输出乱字符**（confidence 仍显示 1.0 的假象）。

---

## 三、依赖缺失：逐个报告，不合并

`pdf_ocr_v6.py` 现在会逐个检测并分别提示：

```
[ERROR] 缺少依赖: onnxruntime
        安装命令: pip install onnxruntime Pillow pdf2image
        注: pdf2image 还需系统 poppler; 无 poppler 时可用 PyMuPDF 代替
```

### ⚠️ pip 返回 0 ≠ 装成功

**实测现象**：企业环境的安全守卫会拦截 pip 的文件写入，`pip install` **退出码 0**，但 `import` 必然失败：

```
$ pip install paddleocr
Successfully installed ...        # ← 骗人的
$ python -c "import paddleocr"
ModuleNotFoundError: No module named 'paddleocr'
```

**唯一可靠的判据**是 import 成功 + 最小推理跑通：

```bash
python -c "import cv2, numpy, onnxruntime, fitz; print('deps OK')"
python -c "import paddle, paddleocr; print('paddle OK')"
python scripts/pdf_ocr_v6.py --tier tiny --device cpu -i probe.png
```

---

## 四、Python 版本选择

| 版本 | PaddleOCR | PP-OCRv6 | 建议 |
|------|-----------|----------|------|
| **3.12** | ✅ 无坑 | ✅ | **首选** |
| 3.11 | ✅ 无坑 | ✅ | 可用 |
| 3.13 | ⚠️ 需打补丁 | ✅ | 见下 |

### 3.13 的坑（若必须用）

| 报错 | 根因 | 修法 |
|------|------|------|
| `ModuleNotFoundError: No module named 'imghdr'` | 3.13 移除 imghdr | 建 shim（见 `references/paddleocr.md`）|
| `AttributeError: module 'numpy' has no attribute 'sctypes'` | NumPy 2.0 移除 np.sctypes | 改 `imgaug/imgaug.py` 44-46 行 |
| `ImportError: numpy.core.multiarray failed to import` | opencv 4.6 是 NumPy 1.x ABI | 换 `opencv-python-headless` 4.13+ |
| `ImportError: DLL load failed` | Windows 拦截未签名 DLL | 换预编译 wheel / 临时关 Defender / 用 WSL2 |

> 💡 **更省事的做法**：直接用 Python 3.12 建 venv，上述四个坑全部规避。

---

## 五、PDF 渲染：PyMuPDF 优先

`pdf_ocr_v6.py` 的渲染后端顺序：

```
PyMuPDF (pip install PyMuPDF)   ← 首选，纯 PyPI，不依赖 poppler
   ↓ 不可用时
pdf2image (pip install pdf2image) ← 回退，另需系统 poppler
```

**为什么改优先级**：winget 装 poppler 会从 GitHub 下载，国内常失败；PyMuPDF 走 PyPI（清华镜像也覆盖），一次装成功率高得多。

### poppler 装不上时的替代

```bash
# 方案 A：PyMuPDF（推荐，脚本已内置）
pip install PyMuPDF

# 方案 B：改用本机已有 poppler（若已装）
export PATH="$PATH:/c/Users/<user>/AppData/Local/Microsoft/WinGet/Packages/.../poppler-25.07.0/Library/bin"
```

---

## 六、报错速查

| 报错 | 根因 | 修法 |
|------|------|------|
| `OneDnnContext does not have the input Filter` | paddlepaddle 3.3.1 与 paddleocr 2.7.3 不兼容 | **锁定 `paddlepaddle==3.0.0`**（实测 3.3.1 报错、3.0.0 正常）|
| `numpy.core.multiarray failed to import` | opencv 与 NumPy 2.x ABI 冲突 | `pip uninstall opencv-python && pip install opencv-python-headless` |
| `No module named 'imghdr'` | Python 3.13 | 建 shim，或改用 3.12 |
| `has no attribute 'sctypes'` | NumPy 2.0 | 改 imgaug.py，或改用 3.12 + numpy<2 |
| `DLL load failed` | Windows 安全策略 | 预编译 wheel / 关 Defender / WSL2 |
| `模型文件未找到` | 模型未下载或路径错 | `bash scripts/download_models.sh all` |
| **输出乱字符但 confidence=1.0** | **字典索引错位** | **确认 `rec/inference.yml` 存在**（见 §2.3）|
| `pip 成功但 import 失败` | 安全守卫拦截 pip 写入 | 以 import 结果为准（见 §3）|
| 多页 `-o result.txt` 找不到产物 | `-o` 被当目录 | 产物在 `result.txt/result.txt`，见 `--help` |
| **「无法读取图片」但文件确实存在** | **Windows 中文路径下 `cv2.imread` 静默返回 None** | **v3.5.0 已内置 `numpy.fromfile + cv2.imdecode` 回退**；若仍失败，把文件移到纯 ASCII 路径 |

---

## 七、安装全流程（干净机器）

```bash
# ── 通道 1：文本层 PDF ──
pip install liteparse          # 提供 lit 命令
lit --version                  # 自检

# ── 通道 2：PP-OCRv6（快速正文） ──
pip install onnxruntime opencv-python-headless numpy Pillow PyMuPDF
bash scripts/download_models.sh all
python scripts/pdf_ocr_v6.py --tier tiny --device cpu -i probe.png

# ── 通道 3：PaddleOCR v4（关键字段） ──
python3.12 -m venv ~/.venvs/paddleocr
~/.venvs/paddleocr/bin/pip install paddlepaddle==3.0.0 "numpy<2" paddleocr==2.7.3
~/.venvs/paddleocr/bin/pip uninstall opencv-python -y
~/.venvs/paddleocr/bin/pip install opencv-python-headless --no-cache-dir
~/.venvs/paddleocr/bin/python -c "from paddleocr import PaddleOCR; print('OK')"

# ── 回归 ──
python tests/smoke_test.py
```

---

## 八、边界情况速查

| 场景 | 表现 | 处理 |
|------|------|------|
| 默认 Python 是 3.13 | PaddleOCR 一堆兼容错 | 换 3.12 建 venv |
| GitHub 不可达 | 模型下载失败 | hf-mirror / modelscope |
| winget 装 poppler 失败 | poppler 缺失 | 改 PyMuPDF |
| `lit` 输出有分页标记 | 误判成"有文本层" | 剔除标记与页码后再判 |
| 内存吃紧（可用 ~3GB）| 多引擎并发 OOM | OCR 任务串行，每引擎峰值 300MB-1GB |
| **文件路径含中文** | **报"无法读取图片"** | **v3.5.0 已修（imdecode 回退）；仍失败则移到 ASCII 路径** |
| **PP-OCRv6 金额识别成 `12.345.6/`** | **千分位/小数点丢失** | **属模型固有限制，不是 bug；关键字段改走 `scripts/pdf2md.py`** |
