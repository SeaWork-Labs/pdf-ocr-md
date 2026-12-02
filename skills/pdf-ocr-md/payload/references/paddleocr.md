# PaddleOCR Chinese Document OCR — Reference

> Scanned Chinese document OCR with PP-OCRv4. ~98% simplified Chinese accuracy.
> Supports traditional Chinese, vertical text, and handwriting.
>
> **v3.5.0 更新**：paddlepaddle 版本锁定 **3.0.0**；渲染改用 PyMuPDF 优先；
> 完整 CLI 见 `references/pdf2md-guide.md` 与 `scripts/pdf2md.py`。

## Environment

- **Venv**: `~/.venvs/paddleocr/`（标准约定路径；**也可自建任意路径**，只要 `python -c "import paddle, paddleocr"` 能通过即可。按下方步骤建）
- **Python**: **3.12 优先**（3.13 需打补丁，见 `references/paddleocr-py313-compat.md`）
- **Dependencies**: paddlepaddle==**3.0.0** + paddleocr==2.7.3 + numpy>=2 + opencv-python-headless + PyMuPDF

> ⚠️ **paddlepaddle 3.3.1 不可用**：与 paddleocr 2.7.3 组合报
> `OneDnnContext does not have the input Filter`。锁定 3.0.0 后正常。

### Installation

```bash
# 推荐：Python 3.12
python3.12 -m venv ~/.venvs/paddleocr
source ~/.venvs/paddleocr/Scripts/activate

pip install paddlepaddle==3.0.0
pip install "numpy>=2" paddleocr==2.7.3
pip uninstall opencv-python -y
pip install opencv-python-headless --no-cache-dir
pip install PyMuPDF
```

> ⚠️ **pip 返回 0 ≠ 装成功**（企业安全守卫会拦截文件写入）。
> 唯一可靠判据：`python -c "import paddle, paddleocr, cv2, fitz; print('OK')"`

## Python 3.13 Compatibility (Important!)

> ⚠️ **PaddleOCR has multiple compatibility issues with Python 3.13**. You MUST fix them manually.

### Issue 1: imghdr Module Removed

**Symptom:**
```
ModuleNotFoundError: No module named 'imghdr'
```

**Cause:** Python 3.13 removed the `imghdr` module (originally used for image type detection).

**Solution:** Create a shim module:

```python
# Save to site-packages/imghdr.py
"""imghdr module shim for Python 3.13+ compatibility"""
def whatfile(f):
    return None

def what(buf, h=None):
    return None
```

### Issue 2: np.sctypes Removed

**Symptom:**
```
AttributeError: module 'numpy' has no attribute 'sctypes'
```

**Cause:** NumPy 2.0 removed `np.sctypes` attribute (used by `imgaug` package).

**Solution:** Edit `site-packages/imgaug/imgaug.py` lines 44-46:

```python
# Original code (BROKEN):
# NP_FLOAT_TYPES = set(np.sctypes["float"])
# NP_INT_TYPES = set(np.sctypes["int"])
# NP_UINT_TYPES = set(np.sctypes["uint"])

# Fixed code:
NP_FLOAT_TYPES = {np.float16, np.float32, np.float64}
NP_INT_TYPES = {np.int8, np.int16, np.int32, np.int64}
NP_UINT_TYPES = {np.uint8, np.uint16, np.uint32, np.uint64}
```

### Issue 3: OpenCV Incompatible with NumPy 2.x

**Symptom:**
```
ImportError: numpy.core.multiarray failed to import
```

**Cause:** `opencv-python` 4.6 was compiled against NumPy 1.x, incompatible with NumPy 2.x ABI.

**Solution:** Use `opencv-python-headless` 4.13.0.92+:

```bash
~/.venvs/paddleocr/bin/pip uninstall opencv-python -y
~/.venvs/paddleocr/bin/pip install opencv-python-headless --no-cache-dir
```

### Issue 4: scikit-image DLL Load Failed (Windows)

**Symptom:**
```
ImportError: DLL load failed while importing _cython_blas
```

**Cause:** Windows security policy blocks unsigned C extension DLLs.

**Solutions:**
- Option A: Use pre-compiled wheel (Recommended)
- Option B: Temporarily disable Windows Defender Real-time Protection
- Option C: Use WSL2 or Linux environment

### Recommended Python 3.13 Installation

> ⚠️ **v3.5.0 建议：优先用 Python 3.12，可完全规避以下全部补丁。**
> 只有当 3.12 不可得时才走这条路。

```bash
# Environment
python3 -m venv ~/.venvs/paddleocr
source ~/.venvs/paddleocr/bin/activate

# Install (use PaddlePaddle 3.0.0 which supports NumPy 2.x)
pip install paddlepaddle==3.0.0
pip install "numpy>=2" paddleocr==2.7.3
pip uninstall opencv-python -y
pip install opencv-python-headless --no-cache-dir

# Create imghdr shim
cat > ~/.venvs/paddleocr/lib/python3.13/site-packages/imghdr.py << 'EOF'
def whatfile(f):
    return None
def what(buf, h=None):
    return None
EOF

# Patch np.sctypes issue
# Manually edit ~/.venvs/paddleocr/lib/python3.13/site-packages/imgaug/imgaug.py
```

---

## CLI: OCR a Single Image

> v3.5.0 已把这一步封装为 **`scripts/pdf2md.py`**，优先直接用它：
> `python scripts/pdf2md.py page.png -o ./output`
> 完整用法见 `references/pdf2md-guide.md`。

以下为底层等价写法（用于理解原理或自定义流程）：

```bash
~/.venvs/paddleocr/bin/python -c "
from paddleocr import PaddleOCR
ocr = PaddleOCR(lang='ch')  # auto-downloads models on first run
result = ocr.ocr('image.png')
for line_info in result[0]:
    text = line_info[1][0]
    conf = line_info[1][1]
    print(f'{conf:.2f} {text}')
"
```

## Workflow: Scanned PDF → Structured Markdown

### Step 1: Split pages

Preferred (PyMuPDF, 纯 PyPI, 免 poppler — v3.5.0 改为首选):
```bash
pip install PyMuPDF
python -c "
import fitz
doc = fitz.open('input.pdf')
m = fitz.Matrix(300/72, 300/72)
for i, page in enumerate(doc):
    page.get_pixmap(matrix=m).save(f'page_{i+1:03d}.png')
"
```

Alternative (pdf2image, 需系统 poppler):
```bash
pip install pdf2image
python -c "
from pdf2image import convert_from_path
images = convert_from_path('input.pdf', dpi=300)
for i, img in enumerate(images):
    img.save(f'page_{i+1:03d}.png')
"
```

### Step 2: OCR each page

```python
from paddleocr import PaddleOCR
import os

ocr = PaddleOCR(lang='ch', use_angle_cls=True, use_gpu=False)
output_pages = {}

png_files = sorted([f for f in os.listdir('./pages') if f.endswith('.png')],
                   key=lambda x: int(''.join(filter(str.isdigit, x)) or 0))

for png in png_files:
    result = ocr.ocr(f'./pages/{png}')
    page_num = ''.join(filter(str.isdigit, png))
    lines = []
    for line_info in result[0]:
        text = line_info[1][0]
        conf = line_info[1][1]
        if conf > 0.6:
            lines.append(text)
    output_pages[page_num] = lines
```

### Step 3: Assemble Markdown

```markdown
# OCR Result — filename
> Engine: PaddleOCR PP-OCRv4 (Simplified Chinese)
> Pages: 17 | Date: YYYY-MM-DD

---

## Page 1

Body text...

---

## Page 2

Body text...
```

## Accuracy

| Engine | Simplified Chinese | Traditional Chinese | Seals/Signatures | Vertical Text |
|--------|-------------------|-------------------|------------------|---------------|
| Tesseract chi_sim | ~80% | ~60% | ❌ garbled | ❌ not supported |
| **PaddleOCR PP-OCRv4** | **~98%** | **~95%** | **✅ mostly correct** | **✅ supported** |
| **PaddleOCR + 预处理** | **~98%+** | **~96%** | **✅** | **✅** |

> 预处理（倾斜校正/文档展平）对手机拍照、弯曲文档提升 1~5%。
> 详见 SKILL.md D 节 `scripts/pdf_preprocess.py`。

## Troubleshooting

### Poor character accuracy?
- Increase DPI: minimum 300, recommended 400-600
- Lower confidence threshold: `if conf > 0.3` to retain more candidates
- Verify critical pages (signatures, amounts) with `vision_analyze`

### Poor table recognition?
PaddleOCR's table recognition (`lang='ch'` + `use_angle_cls=True`) is moderate. For dense tables, combine with the main `pdf-ocr-md` docling+PaddleOCR pipeline.

### GPU acceleration
```bash
~/.venvs/paddleocr/bin/pip install paddlepaddle-gpu==3.0.0
```
Set `use_gpu=True` when creating PaddleOCR.

> ⚠️ GPU 版 paddlepaddle 与 CPU 版**互斥**，切换前先卸载另一个：
> `pip uninstall paddlepaddle -y` 后再装对应版本。

### 依赖未装成功的识别方法

```bash
python -c "import paddle, paddleocr, cv2, fitz; print('paddle OK', paddle.__version__)"
```

若报 `OneDnnContext does not have the input Filter` → paddlepaddle 版本过高，降级 3.0.0。
若报 `numpy.core.multiarray failed to import` → opencv-python 与 numpy2 ABI 冲突，换 headless 版。
若报 `ModuleNotFoundError: imghdr` → Python 3.13 缺该模块，改用 3.12 或打 shim。
