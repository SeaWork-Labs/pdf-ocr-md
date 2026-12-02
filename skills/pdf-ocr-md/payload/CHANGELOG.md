# Changelog

## [3.5.1] - 2026-11-18
> 修复外部机器下载 v3.5.0 后反馈的两类文档缺陷：环境表把单台机器状态写成通用事实；CHANGELOG 回退顺序自相矛盾。

### Fixed
- **环境表把单机磁盘快照写成通用事实** — SKILL.md 环境段原写「`~/.venvs/liteparse/`、`~/.venvs/ppocrv6/` 不存在」，那是复核者当时那台机器的临时状态，却被表述为通用事实，新使用者会误以为这些环境本不该存在。现改为描述「标准安装后应有的状态」：新增「探测命令」列（每个工具行都给可执行的定位方法）、显式声明「venv 路径不是唯一解，判断标准是能不能 import / 能不能跑」；删除 `lit` 的机器专属绝对路径、`~/.venvs/paddleocr/` 空壳断言与「机器硬件」单行列
- **T6 判据永远不会失败** — 原判据为「路径不存在 + 已标 ⚠️ → PASS」，等于只要作者一直标 ⚠️，无论文档写得多离谱都算通过。重写为 5 条独立检查：R1 单机断言禁令（含否定式说明句豁免）｜R2 机器专属绝对路径禁令｜R3 工具表须有探测列且每行填了可执行命令｜R4 出现约定路径须同段声明「不是唯一解 / 可自建」｜R5 探测命令格式完整且语法正确（真跑一遍验语法）
- **CHANGELOG 回退顺序自相矛盾** — Fixed 段写「hf-mirror → GitHub → modelscope」、Added 段写「modelscope → hf-mirror → GitHub」。以脚本实际顺序为准，**全文统一为 modelscope → hf-mirror → GitHub**，涉及 `CHANGELOG.md`、`references/ppocrv6-guide.md`（2 处）、`references/network-and-troubleshooting.md`、`scripts/pdf_ocr_v6.py` 的错误提示

### Changed
- `references/paddleocr.md` — venv 说明从「本机该目录为空壳」改为「标准约定路径，也可自建任意路径，判据是 import 能否通过」

### Verification
- `python tests/smoke_test.py` → **8 PASS / 0 FAIL / 0 SKIP**
- **T6 负向鉴别力验证 5 项全部命中**（真拿篡改后的 SKILL.md 跑判据）：N1 写回单机断言 → R1 FAIL｜N2 写入机器专属绝对路径 → R2 FAIL｜N3 删掉「不是唯一解」整句 → R4 FAIL｜N4 探测命令改成语法错误 → R5 FAIL｜N5 删掉工具表「工具」表头 → R3 FAIL；篡改后还原复测基线仍 PASS
- 修复过程中发现并修正了 3 处**判据自身缺陷**（非文档缺陷）：R3 曾把「系统依赖」表误当工具表导致基线误报 FAIL；R5 曾把反引号包裹的正常写法误判为格式破坏；R4 曾被工具格里「或自建同名 venv」凑数蒙混通过——三处均经负向用例复测确认已具备鉴别力

---

## [3.5.0] - 2026-11-18
> 合并外部机器的完整可用性验证报告（19 项问题清单：P0×3 / P1×12 / P2×4），把「文档与实现不一致」类缺陷一次性收敛。

### Fixed
- **Windows 中文路径读图失败（本机新发现）** — `cv2.imread` 对非 ASCII 路径**静默返回 None**，表现为「文件明明存在却报无法读取图片」。`pdf_ocr_v6.py` 与 `pdf_preprocess.py` 改用 `numpy.fromfile + cv2.imdecode` 回退；本机实测修复前 3 档全失败、修复后 3 档全通过
- **P0-17 路径与目录命名不一致** — SKILL.md 环境表更正为模型实际目录 `~/.workbuddy/.venvs/ppocrv6_models/`；补注 tiny 档目录名不带 tier（`ppocrv6_onnx`）的真实规则
- **P0-18 引用不存在的文件** — 新增 `scripts/download_models.sh`（modelscope → hf-mirror → GitHub 三级回退），文档引用不再悬空
- **P0-5 无安装后自检** — SKILL.md 增加「安装后自检」代码块（依赖 import + 命令入口 + 三档模型各跑一次最小推理），并注明「pip 返回 0 ≠ 装成功」
- **P1-1 扫描件判定规则不明** — 明确判定法：剔除 `--- Page N ---` 与纯数字行后仍无实质文字 ⇒ 判为扫描件（`lit` 对扫描件并非返回严格空串）
- **P1-2 关键字段无触发条件** — 升级为硬约束表：金额/编号/公章/签名 → 必须 PaddleOCR v4；附 12 页压测实测证据（PP-OCRv6 tiny/medium 金额 0/12，PaddleOCR 12/12）
- **P1-3 快速选择命令缺 `--device`** — 所有示例补 `--device cpu`；`--device` 默认值由 `gpu` 改为 `cpu`（无 DirectML 时静默回退易误判）
- **P1-6 无模型/渲染器预检** — `pdf_ocr_v6.py` 启动阶段即检测模型文件与渲染后端，缺失时给出镜像优先的下载指引
- **P1-7 `-o` 输出路径语义歧义** — 确立契约：以 `.txt`/`.json` 结尾且单图 ⇒ 输出文件；否则 ⇒ 输出目录；多页输入强制按目录处理并打印提示
- **P1-8 `pdf2md` 命令交付缺件** — 新增 `scripts/pdf2md.py`（PaddleOCR v4 → 结构化 Markdown + JSON CLI）
- **P1-10 依赖缺失报错粒度过粗** — 由合并单条改为逐个检测、逐个报缺，并注明 `pdf2image` 另需系统 poppler
- **P1-11 版本兼容错误未进 Troubleshooting** — 新增 `OneDnnContext does not have the input Filter` 与 numpy ABI 冲突两条实测错误
- **P1-13 / P1-14 国内网络与无 poppler 环境** — PDF 渲染改为 PyMuPDF 优先（纯 PyPI、免 poppler）、pdf2image 回退；模型源改为镜像优先
- **P1-16 无自带回归用例** — 新增 `tests/smoke_test.py`（6 项用例：文本层提取 / 扫描件判定 / 中文测试图 OCR / 多页页数一致 / 文档引用一致性 / 环境表与磁盘一致）
- **P2-4 三档选择无阈值** — 增加「档位选择阈值」表（何时必须升 medium、何时必须改走 PaddleOCR）
- **P2-9 输出 JSON 结构未定义** — SKILL.md 增加输出结构小节（`pages[].results[].text/confidence/box` 字段含义 + 置信度陷阱说明）
- **P2-12 模型下载无降级** — `download_models.sh` 内建三级回退
- **P2-15 未给解释器建议** — 明确 PaddleOCR 优先 Python 3.12
- **P2-19 性能与体积数据缺适用条件** — 模型体积按实测校准（tiny 6.3MB / small 31MB / medium 133MB，合计 ~170MB）；性能表标注实测/估；「首次运行自动下载 ~17MB」的错误表述删除

### Added
- `scripts/download_models.sh` — 模型下载脚本，三级回退（modelscope → hf-mirror → GitHub）+ 目录映射；新增 `--check` 模式只校验已有模型完整性不下载
- `scripts/pdf2md.py` — PaddleOCR v4 关键字段通道 CLI（PDF/图片/批量、Markdown+JSON、置信度输出）
- `tests/smoke_test.py` — 8 项回归用例，含负向鉴别力验证（T5/T6/T7/T8）
- `references/network-and-troubleshooting.md` — 网络探测 / 模型下载 / 依赖检测 / Python 版本 / 渲染后端 / 报错速查 / 干净机安装流程
- `references/pdf2md-guide.md` — pdf2md 安装、用法、输出结构、性能、故障排查、双通道选型

### Changed
- `references/ppocrv6-guide.md` 整文件重写 — 补定位边界、实测体积、目录结构、输出路径规则、JSON 结构、镜像源与国内网络排障
- `scripts/pdf_preprocess.py` — PDF 渲染改为 PyMuPDF 优先 / pdf2image 回退，失败时逐条给修复命令
- `references/paddleocr.md` / `references/pdf-preprocessing.md` — 同步 PyMuPDF 优先与 paddlepaddle 3.0.0 版本锁定
- `references/full-guide.md` — 加「v3.5.0 差异对照表」，标明该文件为历史归档、勿照抄命令
- SKILL.md — 版本号 3.4.0 → 3.5.0；新增「已知限制」小节；环境表区分「逻辑入口名」与「脚本路径」；新增档位选择阈值表、输出结构定义小节

### Not included (显式声明，避免继续引用不存在的命令)
- `ocr6` / `prep` / `pdf2md` 三个全局 wrapper **不随包分发**——技能包提供的是 `scripts/*.py`，用 `python scripts/<名>.py` 调用即可；若要全局命令，参照 `references/pdf2md-guide.md` 自行建软链
- `scripts/pdf_parse_structured.py` 依赖 docling，部分环境装不上（pypdfium2 DLL 被 Windows 安全策略拦截）→ 标记为**非必选链路**，不作为默认推荐

### Verification
- `py_compile` 通过（4 个脚本）
- `bash -n scripts/download_models.sh` 通过
- `python tests/smoke_test.py` → **8 PASS / 0 FAIL / 0 SKIP**
- 负向用例验证 4 项：注入不存在的脚本引用 → T5 FAIL；移除 ⚠️ 标注并改为不存在路径 → T6 FAIL；删除 `pdf2md.py` → T7 FAIL；均能真实检出，证明检查器具备鉴别力、非空断言
- 三档模型 CPU 模式实测：`download_models.sh --check all` 三档完整（6.3M / 31M / 133M）；tiny/small/medium 均成功输出，置信度 0.96~0.97
- **本机复现关键字段失败**：PP-OCRv6 三档对金额 `12,345.67` 全部输出 `12.345.6/`（0/3），编号 `HT-2026-0001` 三档均丢末位 → 与外部机器结论一致，硬约束成立
- **中文路径读图修复前后对比**：修复前 3 档均报「无法读取图片」，修复后 3 档全部通过

---

## [3.4.2] - 2026-09-14
### Changed
- 环境表实测校准 —— `~/.venvs/liteparse`、`~/.venvs/ppocrv6` 实际不存在，加 ⚠️ 标注与自检指引

## [3.4.1] - 2026-08-05
### Fixed
- PP-OCRv6 字典错位 bug（乱字符 → 正确识别）
- 补齐 poppler / ImageMagick 依赖说明

## [3.4.0] - 2026-07-30
### Changed
- **SKILL.md 分层精简** — 从 578 行缩减至 82 行（-83%），对标 OpenAI 上下文压缩策略
- 详细教程按主题拆分为 6 个独立 references 文件（按需加载）：LiteParse / PaddleOCR Python 3.13 / 预处理 / 结构化解析 / PP-OCRv6 / 完整备份
- 保留 SKILL.md 核心：快速选择命令 + 工作流 + 性能速查 + 注意事项
- 新增预处理关键词标注（deskew/orient/unwarp）

### Added
- **ppocrv6-guide.md 更新** — 新增官方 v3.7.0 50 语言统一模型、Apple Silicon CoreML 加速、浏览器端运行、Web 工作台、OpenVINO 加速数据

## [3.3.0] - 2026-06-26
### Added
- **GPU 加速** — DirectML 后端支持 Intel/AMD/NVIDIA GPU，默认 GPU 推理
  - `--device cpu|gpu` 参数，默认 gpu
  - Intel Arc B390 提速 6-9x（Tiny 10.5ms, Small 18.7ms, Medium 48.6ms）
  - 需 `onnxruntime-directml` 替代 `onnxruntime`

### Fixed
- **det 后处理修复** — 4D 输出 squeeze + ImageNet 归一化
- **rec 后处理修复** — char_dict 使用 list 索引（非 dict 查找）+ CTC 解码
- **Small/Medium 字符字典** — 自动从 inference.yml 解析 character_dict

### Changed
- SKILL.md F 节标题更新为"GPU 加速"
- 迁移说明更新，提及 DirectML 提速数据
- `pdf_ocr_v6.py` 新增字符字典诊断输出

---

## [3.2.0] - 2026-06-21
### Added
- **新增 F 节：PP-OCRv6 三档模型 OCR** — 基于 ONNX Runtime，无需 PaddlePaddle 框架
  - Tiny (1.5 MB)：极速，可浏览器端运行
  - Small (7.7 MB)：性能均衡
  - Medium (34.5 MB)：精度最高
  - CLI 工具: `scripts/pdf_ocr_v6.py` (支持 --tier 切换)
- 脚本: `scripts/pdf_ocr_v6.py` — PP-OCRv6 ONNX Runtime 推理 CLI
- 性能参照表新增 PP-OCRv6 三档数据
- 准确率表新增 OmniDocBench 评测数据

### Changed
- 快速选择流程更新：扫描件优先推荐 PP-OCRv6
- 工作流总览加入模型档位选择步骤
- 版本号 3.1.0 → 3.2.0
- description 更新提及 PP-OCRv6 三档模型

---

## [3.1.0] - 2026-06-14
### Changed
- **Description 重写为意图路由型** — 按 Anthropic Skill 方法论，从功能介绍型改为"当用户需要...时使用"格式
- **移除常识性内容（~2.4KB）** — 保留 Gotchas（Python 3.13 兼容性等），移除模型已知的代码示例、JSON 示例、安装命令
- **OpenDataLoader 节大幅精简** — 从 30 行压缩到 3 行，详情迁至 references
- 版本号 3.0.0 → 3.1.0

### Removed
- PaddleOCR 基础 Python 代码示例（模型已知 API）
- LiteParse 安装命令（pip install 是常识）
- D 节 Python import 示例
- E 节 JSON 结构示例

---

## [3.0.0] - 2026-06-13
### Added
- **新增 D 节：文档预处理** — OpenCV 驱动的扫描件增强管线
  - 倾斜校正 (deskew)：Hough 变换检测文本角度, 自动旋转
  - 方向校正 (orient)：文本投影分析, 自动旋转倒置/侧向页面
  - 文档展平 (unwarp)：透视变换校正弯曲/变形的文档照片
  - CLI 工具: `scripts/pdf_preprocess.py` (支持 PDF + 单图)
  - 预览模式: `--preview` 显示原图 vs 处理对比
- **新增 E 节：结构化文档解析** — docling 版面分析 + 结构化输出
  - 标题层级识别、段落/列表/表格结构化输出
  - 表格提取为 Markdown 表格 + JSON 网格
  - CLI 工具: `scripts/pdf_parse_structured.py`
  - 输出: 结构化 Markdown + 含 bbox 坐标的 JSON
- **scripts/ 目录** — 独立的 Python 工具脚本, 可 CLI 调用或作为模块导入
- 性能参照表新增预处理和结构化解析行
- 准确率表新增"预处理后"行 (~98%+)

### Changed
- 工作流更新: 扫描件建议走 `prep` → `pdf2md` / `structured_parse`
- 版本号 2.2.0 → 3.0.0
- description 更新提及预处理和结构化解析

---

## [2.2.0] - 2026-06-05
### Added
- Python 3.13 兼容性说明（imghdr、np.sctypes、OpenCV）
- Windows 平台注意事项（编码、文件路径、DLL 加载）
- 最佳实践章节（分阶段验证、独立虚拟环境、预检查依赖）

### Changed
- 更新 B 节（PaddleOCR）添加 Python 3.13 兼容性注意事项
- 更新 references/paddleocr.md 添加 Python 3.13 兼容性章节
- 版本号 2.1.0 → 2.2.0

---

## [2.1.0] - 2026-06-03
### Added
- LiteParse（Rust）快速通道，文本层 PDF 解析从 ~300ms 降至 ~0.9ms/页
- 新增 `lit parse input.pdf --no-ocr` CLI 命令
- PaddleOCR 中文扫描件保留为默认 OCR 引擎（~97%+）
- LiteParse 截图输出功能（`lit screenshot`）
- 快速选择流程：先试 LiteParse --no-ocr，空结果退到 pdf2md

### Changed
- 工作流由 OpenDataLoader 优先改为 LiteParse 优先
- 性能参照表扩充为 5 行（含 LiteParse / Tesseract / PaddleOCR 对比）
- description 更新提及 LiteParse 和 Office 格式支持

### Removed
- OpenDataLoader 不再作为默认建议（保留为备选，需 Java 11）

## [1.1.0] - 2026-05-14
### Changed
- 正式更名为 `pdf-ocr-md`（原 `pdf2md` 在 SkillHub/ClawHub 已被占用）
- SKILL.md 内 name、标题同步更新

## [1.0.0] - 2026-05-14
### Added
- 初始版本
- 文本层 PDF：OpenDataLoader 直读（~0.015s/页）
- 扫描件：docling 版面分析 + PaddleOCR PP-OCRv4（中文 ~97%+）
- CLI 封装（~/.local/bin/pdf2md）
- 模型自动下载（hf-mirror / modelscope，国内畅通）
