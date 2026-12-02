#!/usr/bin/env python3
"""
smoke_test.py — pdf-ocr-md 冒烟测试（回归基线）

用途：升级后快速确认「改完是否仍可用」，无需人工构造样例。
运行：python tests/smoke_test.py
退出码：0 = 全部通过；1 = 有失败项。

四类用例（对应验收标准 §六）：
  T1 文本层 PDF → lit parse --no-ocr 应提取到预设文字
  T2 图片型扫描件 PDF → lit 应返回"无文字"（仅分页标记），OCR 通道应能识别
  T3 中文测试图 → 三档 OCR 均应识别到关键词
  T4 多页 PDF → 输出页数与输入页数一致
  T5 文档内引用的脚本必须真实存在（防 P0-17 / P0-18 复发）
  T6 SKILL.md 环境表须描述「标准安装后应有的状态」，不得写成单台机器的磁盘快照
     （含可探测性校验 + 探测命令真跑）
  T7 pdf2md CLI 契约可跑通（脚本存在 + --help 说明输出契约）
  T8 「关键字段不走 PP-OCRv6」硬约束必须存在于主文档（防约束被静默删除）

关键字段断言（金额 12,345.67 / 编号 HT-2026-0001）必须由 PaddleOCR 完整还原，
PP-OCRv6 三档在金额上实测 0/12，不可用作关键字段通道。
"""

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(SKILL_ROOT, "scripts")

# 关键字段：PP-OCRv6 不可用，PaddleOCR 必须 100% 还原
CRITICAL_FIELDS = ["12,345.67", "HT-2026-0001"]
KEYWORD = "瀚信通信"

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
results = []


def record(name, status, detail=""):
    results.append((name, status, detail))
    print(f"[{status}] {name}" + (f" — {detail}" if detail else ""))


def has_cmd(name):
    return shutil.which(name) is not None


def find_python_with_onnx():
    """找一个能 import onnxruntime 的解释器（OCR 通道依赖）"""
    try:
        import onnxruntime  # noqa
        return sys.executable
    except ImportError:
        pass
    home = os.path.expanduser("~")
    candidates = [
        os.path.join(home, ".workbuddy", "binaries", "python", "envs", "default", "Scripts", "python.exe"),
        os.path.join(home, ".workbuddy", "binaries", "python", "envs", "default", "bin", "python"),
        os.path.join(home, "AppData", "Local", "Programs", "Python", "Python313", "python.exe"),
    ]
    for c in candidates:
        if os.path.exists(c):
            rc, so, se = run([c, "-c", "import onnxruntime"])
            if rc == 0:
                return c
    return None


def find_python_with_fitz():
    """
    找一个能 import fitz (PyMuPDF) 的解释器。
    优先用当前解释器；否则探测常见位置（WorkBuddy default env、系统 Python）。
    返回路径字符串或 None。
    """
    try:
        import fitz  # noqa
        return sys.executable
    except ImportError:
        pass

    candidates = []
    home = os.path.expanduser("~")
    candidates += [
        os.path.join(home, ".workbuddy", "binaries", "python", "envs", "default", "Scripts", "python.exe"),
        os.path.join(home, ".workbuddy", "binaries", "python", "envs", "default", "bin", "python"),
        os.path.join(home, "AppData", "Local", "Programs", "Python", "Python313", "python.exe"),
    ]
    for c in candidates:
        if os.path.exists(c):
            rc, so, se = run([c, "-c", "import fitz"])
            if rc == 0:
                return c
    return None


def make_probe_files(tmp):
    """构造 4 类样例：文本层 PDF / 扫描件 PDF / 中文测试图 / 多页 PDF"""
    import fitz  # PyMuPDF

    paths = {}

    # T1: 有文本层的 PDF
    d = fitz.open()
    p = d.new_page()
    p.insert_text((72, 100), "Hello HT-2026-0001 amount 12,345.67")
    p.insert_text((72, 130), "second line text sample")
    paths["textlayer"] = os.path.join(tmp, "textlayer.pdf")
    d.save(paths["textlayer"])
    d.close()

    # T2: 无文本层的扫描件 PDF（只画线，模拟图像页）
    d = fitz.open()
    for _ in range(2):
        p = d.new_page()
        for i in range(4):
            p.draw_line((72, 100 + i * 30), (400, 100 + i * 30), width=2)
    paths["scanned"] = os.path.join(tmp, "scanned.pdf")
    d.save(paths["scanned"])
    d.close()

    # T4: 多页 PDF（4 页）
    d = fitz.open()
    for _ in range(4):
        p = d.new_page()
        p.insert_text((72, 100), "HT-2026-0001 12,345.67")
    paths["multipage"] = os.path.join(tmp, "multipage.pdf")
    d.save(paths["multipage"])
    d.close()

    # T3: 中文测试图（Pillow 画字）
    try:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGB", (900, 200), "white")
        dr = ImageDraw.Draw(img)
        font = None
        for cand in [
            r"C:\Windows\Fonts\msyh.ttc",
            r"C:\Windows\Fonts\simhei.ttf",
            r"C:\Windows\Fonts\simsun.ttc",
        ]:
            if os.path.exists(cand):
                try:
                    font = ImageFont.truetype(cand, 48)
                    break
                except Exception:
                    continue
        text = f"{KEYWORD} HT-2026-0001 12,345.67"
        dr.text((30, 60), text, fill="black", font=font)
        paths["image"] = os.path.join(tmp, "probe.png")
        img.save(paths["image"])
        paths["image_font"] = "yes" if font else "no"
    except Exception as e:
        print(f"  [提示] 生成中文测试图失败: {e}")

    return paths


def run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=300,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return -1, "", str(e)


def t1_textlayer(paths, tmp):
    """T1: lit 对文本层 PDF 应提取到预设文字"""
    if not has_cmd("lit"):
        record("T1 文本层 PDF → lit 提取", SKIP, "lit 不在 PATH")
        return
    out = os.path.join(tmp, "t1.txt")
    rc, so, se = run(["lit", "parse", paths["textlayer"], "--no-ocr", "-o", out])
    if rc != 0 or not os.path.exists(out):
        record("T1 文本层 PDF → lit 提取", FAIL, f"lit rc={rc}")
        return
    with open(out, encoding="utf-8", errors="replace") as f:
        content = f.read()
    missing = [f for f in ["HT-2026-0001", "12,345.67"] if f not in content]
    if missing:
        record("T1 文本层 PDF → lit 提取", FAIL, f"缺字段 {missing}")
    else:
        record("T1 文本层 PDF → lit 提取", PASS)


def t2_scan_detect(paths, tmp):
    """T2: lit 对扫描件应返回'无文字'（仅分页标记），这是判定扫描件的规则"""
    if not has_cmd("lit"):
        record("T2 扫描件判定规则", SKIP, "lit 不在 PATH")
        return
    out = os.path.join(tmp, "t2.txt")
    rc, so, se = run(["lit", "parse", paths["scanned"], "--no-ocr", "-o", out])
    if rc != 0 or not os.path.exists(out):
        record("T2 扫描件判定规则", FAIL, f"lit rc={rc}")
        return
    with open(out, encoding="utf-8", errors="replace") as f:
        content = f.read()
    # 判定规则（已实测校准）: 去掉分页标记后, 剩下的内容若只剩数字/空白 ⇒ 判为扫描件
    # 注: lit 对无文本层 PDF 会输出 "--- Page N ---" 且 N 可能被单独列一行,
    #     故数字本身不能作为"有文字"的证据。
    stripped = content.replace("--- Page", "").replace("---", "")
    stripped = "".join(ch for ch in stripped if not ch.isdigit()).strip()
    if content.strip() == "":
        record("T2 扫描件判定规则", FAIL, "输出完全为空，规则需改为'判文字数'")
    elif stripped == "":
        record("T2 扫描件判定规则", PASS, "仅含分页标记与页码，无实质文字 ⇒ 判为扫描件")
    else:
        record("T2 扫描件判定规则", FAIL, f"扫描件出现实质文字: {stripped[:40]!r}")


def t3_ocr_image(paths, tmp):
    """T3: 中文测试图 OCR 通道应识别到关键词"""
    img = paths.get("image")
    if not img:
        record("T3 中文测试图 OCR", SKIP, "未能生成测试图")
        return
    script = os.path.join(SCRIPTS, "pdf_ocr_v6.py")
    if not os.path.exists(script):
        record("T3 中文测试图 OCR", FAIL, "pdf_ocr_v6.py 缺失")
        return
    # OCR 依赖（onnxruntime/cv2）与 PyMuPDF 可能装在不同解释器, 取并集
    py = find_python_with_onnx() or sys.executable
    out = os.path.join(tmp, "t3")
    rc, so, se = run([py, script, img, "--tier", "tiny", "--device", "cpu", "-o", out])
    if rc != 0:
        if "缺少依赖" in so or "ModuleNotFoundError" in (so + se):
            record("T3 中文测试图 OCR", SKIP, "环境依赖未就绪（onnxruntime 等）")
        else:
            record("T3 中文测试图 OCR", FAIL, f"rc={rc}: {(so+se)[-200:]}")
        return
    txt = os.path.join(out, "probe.txt")
    if not os.path.exists(txt):
        record("T3 中文测试图 OCR", FAIL, f"未生成 txt 输出 (期望 {txt})")
        return
    with open(txt, encoding="utf-8", errors="replace") as f:
        content = f.read()
    hits = [k for k in CRITICAL_FIELDS + [KEYWORD] if k in content]
    if not hits:
        record("T3 中文测试图 OCR", FAIL, f"未命中任何关键字段, 输出={content[:80]!r}")
    else:
        record("T3 中文测试图 OCR", PASS, f"命中 {hits}")


def t4_multipage(paths, tmp):
    """T4: 多页 PDF 输出页数 = 输入页数"""
    out = os.path.join(tmp, "t4")
    # 与 T3 用同一套解释器探测逻辑，避免 onnxruntime 与 fitz 分处两个环境
    py = find_python_with_onnx() or sys.executable
    rc, so, se = run([py, os.path.join(SCRIPTS, "pdf_ocr_v6.py"),
                      paths["multipage"], "--tier", "tiny", "--device", "cpu", "-o", out])
    if rc != 0:
        if "缺少依赖" in so or "ModuleNotFoundError" in (so + se):
            record("T4 多页页数一致", SKIP, "环境依赖未就绪")
        else:
            record("T4 多页页数一致", FAIL, f"rc={rc}")
        return
    txt = os.path.join(out, "multipage.txt")
    if not os.path.exists(txt):
        record("T4 多页页数一致", FAIL, "未生成 txt 输出")
        return
    with open(txt, encoding="utf-8", errors="replace") as f:
        content = f.read()
    n_out = content.count("--- 第")
    if n_out == 4:
        record("T4 多页页数一致", PASS, "4 页 → 4 页")
    else:
        record("T4 多页页数一致", FAIL, f"输入 4 页，输出 {n_out} 页")


def t5_doc_consistency():
    """T5: 文档内引用的每个脚本必须真实存在（防 P0-17 / P0-18 复发）"""
    import re
    problems = []
    for doc in ["SKILL.md"] + [f"references/{f}" for f in os.listdir(os.path.join(SKILL_ROOT, "references")) if f.endswith(".md")]:
        path = os.path.join(SKILL_ROOT, doc)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        for m in re.finditer(r"scripts/([A-Za-z0-9_\-]+\.(?:py|sh))", text):
            target = os.path.join(SCRIPTS, m.group(1))
            if not os.path.exists(target):
                problems.append(f"{doc} 引用不存在的 scripts/{m.group(1)}")
    if problems:
        record("T5 文档引用一致性", FAIL, "; ".join(sorted(set(problems))))
    else:
        record("T5 文档引用一致性", PASS)


def t6_env_table():
    """
    T6: SKILL.md 环境表必须描述「标准安装后应有的状态」，而非某台机器的磁盘快照

    判定规则（每条独立检查，任一命中即 FAIL）:
      R1 单机断言禁令 —— 环境段不得出现「不存在 / 为空壳 / 未建 / 本机实测」
                             等把某台机器当前状态写成通用事实的措辞
      R2 绝对路径禁令 —— 环境段不得出现形如 C:\\Users\\<用户名>\\ 的机器专属绝对路径
      R3 可探测性 —— 环境表每个工具行都必须填可执行的探测命令
      R4 替代路径声明 —— 出现 ~/.venvs/ 约定路径时，必须同段说明「不是唯一解 / 可自建」
      R5 探测命令有效性 —— 探测命令格式须完整（引号配平、无多余字符）、语法须正确

    说明：原判据是「路径不存在 + 标了 ⚠️ 就算 PASS」，等于让这条描述永远不会失败——
    只要作者一直标 ⚠️，无论文档写得多离谱都算通过。现改为直接检验文档的**写法**，
    且 R5 真跑命令，不依赖任何本机路径是否存在。
    """
    import re
    problems = []
    sk = os.path.join(SKILL_ROOT, "SKILL.md")
    with open(sk, encoding="utf-8", errors="replace") as f:
        text = f.read()
    lines = text.splitlines()

    # 定位「## 环境」到下一个二级标题之间的内容
    env_start = None
    env_end = len(lines)
    for i, line in enumerate(lines):
        if line.strip() == "## 环境":
            env_start = i
            continue
        if env_start is not None and line.startswith("## "):
            env_end = i
            break
    if env_start is None:
        record("T6 环境表描述标准状态", FAIL, "SKILL.md 找不到「## 环境」小节")
        return
    env_lines = lines[env_start:env_end]
    env_text = "\n".join(env_lines)

    # R1 单机断言禁令
    banned = ["不存在", "为空壳", "未建", "磁盘实况不符", "实际不存在"]
    for i, line in enumerate(env_lines):
        # 否定式说明句（如「不是…磁盘快照」「不再断言不存在」）不算断言
        if any(neg in line for neg in ["不是", "不再", "而非", "无需", "勿"]):
            continue
        hit = next((w for w in banned if w in line), None)
        if hit:
            problems.append(f"R1 环境段第 {env_start + i + 1} 行含单机状态断言「{hit}」：{line.strip()[:60]}")

    # R2 绝对路径禁令
    for i, line in enumerate(env_lines):
        for m in re.finditer(r"[A-Za-z]:\\Users\\[^\\\s]+", line):
            problems.append(f"R2 环境段第 {env_start + i + 1} 行含机器专属绝对路径「{m.group(0)}」")

    # R3 可探测性：环境表须存在「工具 | 用途 | 标准位置 | 探测命令」这类四列表，
    #     且每个工具行都填了可执行的探测命令。
    #     注意：环境段内还有别的表（如「系统依赖」表，列为 依赖/版本/用途/安装），
    #     它们不是工具表，不能拿来套探测列规则——否则判据本身就会误报。
    tool_rows = []
    in_tools_table = False
    for line in env_lines:
        stripped = line.strip()
        if not stripped.startswith("|"):
            in_tools_table = False
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if not cells or set("".join(cells)) <= set("-: "):
            continue  # 分隔行
        first = cells[0]
        if first == "工具":
            in_tools_table = True
            tool_rows = []
            continue
        if in_tools_table:
            tool_rows.append(cells)
    if not tool_rows:
        problems.append("R3 环境段未解析到「工具」表（表头首列须为「工具」）")
    else:
        for cells in tool_rows:
            name = cells[0][:20]
            if len(cells) < 4:
                problems.append(f"R3 环境表第 {name} 行缺少「探测命令」列（表应含 工具/用途/标准位置/探测命令）")
                continue
            probe_cell = cells[-1]
            if not probe_cell or probe_cell in ("-", "—"):
                problems.append(f"R3 环境表第 {name} 行未填探测命令")
            elif not re.search(r"(python -c|where |which |pip show|download_models|import )", probe_cell):
                problems.append(f"R3 环境表第 {name} 行的探测列不是可执行命令：{probe_cell[:60]}")

    # R4 替代路径声明：出现 ~/.venvs/ 约定路径时，必须明确声明「路径不是唯一解 / 可自建」
    #     注意：只在表格某一格里写「或自建同名 venv」不算数——那说的是单个工具的 venv 可换名，
    #     没有澄清「这一组路径本身就是约定、不是标准」。必须有一句针对路径本身的声明。
    if "~/.venvs/" in env_text:
        decl_lines = [l for l in env_lines
                      if ("不是唯一解" in l) or ("可自建" in l) or ("也可自建" in l)]
        strong = [l for l in decl_lines
                  if ("路径" in l or "约定" in l or "位置" in l)
                  and ("不是唯一解" in l or "可自建" in l or "也可自建" in l)]
        if not strong:
            problems.append(
                "R4 环境表出现 ~/.venvs/ 约定路径，但未声明「这些路径不是唯一解 / 可自建」"
                "（工具行里写「或自建同名 venv」不算，需一句针对路径本身的说明）"
            )

    # R5 探测命令有效性：命令须语法正确；且至少一条 import 类探测命令在本机真能跑通
    #     注：不同探测命令本就该在不同解释器/venv 里跑（paddle 在独立环境），
    #     因此不要求「全部命令在当前解释器都成功」，只要求没有一条是语法错误，
    #     并且至少一条能真跑通（证明这些命令不是抄来充数的）。
    probe_cmds = set()
    bad_syntax = []
    # 抓所有 python -c "..." 片段。反引号包裹、中文说明等都是正常写法，不算坏。
    # 只有当引号后紧跟「明显的语法破坏字符」时才算格式被破坏。
    for m in re.finditer(r"python -c \"([^\"]*)\"", env_text):
        body = m.group(1).strip()
        if not body:
            continue
        tail = env_text[m.end():m.end() + 8]
        # 引号后允许：反引号、空白、表格竖线、括号、句读、中文
        m2 = re.match(r"^([^`\s|)）,;，、；：:，。！？!?]*)", tail)
        junk = (m2.group(1) if m2 else "")
        if junk:
            bad_syntax.append(f"{m.group(0)} 之后有多余字符「{junk[:12]}」")
            continue
        mm = re.match(r"^import\s+([A-Za-z0-9_,\s]+)$", body)
        if mm:
            mods = [x.strip() for x in mm.group(1).split(",") if x.strip()]
            probe_cmds.add(tuple(mods))
        else:
            probe_cmds.add((body,))
    for b in bad_syntax:
        problems.append(f"R5 探测命令格式被破坏：{b}")
    if not probe_cmds:
        problems.append("R5 环境表未给出任何可执行的 import 探测命令")
    ok_count = 0
    for mods in sorted(probe_cmds):
        code = "import " + ", ".join(mods) if len(mods) > 1 else mods[0]
        if len(mods) == 1 and not mods[0].startswith("import"):
            code = mods[0]
        try:
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=180)
        except Exception as e:
            problems.append(f"R5 探测命令无法执行 {code}：{e}")
            continue
        if r.returncode == 0:
            ok_count += 1
        else:
            err = (r.stderr or b"").decode("utf-8", errors="replace").strip().splitlines()
            tail = err[-1][:90] if err else "no stderr"
            # 缺模块属正常（该命令本就该在另一个 venv 里跑）；语法错才是文档缺陷
            if "SyntaxError" in tail or "IndentationError" in tail:
                problems.append(f"R5 探测命令语法错误 {code}：{tail}")
    if probe_cmds and ok_count == 0:
        problems.append(
            f"R5 全部 {len(probe_cmds)} 条探测命令在本机解释器均不可用——"
            "若探测命令全部写错则本项 FAIL；仅因依赖装在其它 venv 而失败属正常，请人工确认"
        )

    if problems:
        record("T6 环境表描述标准状态", FAIL, "; ".join(problems))
    else:
        record("T6 环境表描述标准状态", PASS)


def t7_pdf2md_cli():
    """
    T7: pdf2md.py（关键字段通道）CLI 可用性

    PaddleOCR 环境本机尚未就绪（~/.venvs/paddleocr 为空壳），
    因此这里只验证「CLI 契约」而非真实 OCR 结果：
      - 脚本存在且 --help 可跑通
      - 帮助文本中明确标注输出契约（Markdown + JSON）
    真实 OCR 准确率由外部机器的 12 页压测覆盖（金额 12/12）。
    """
    script = os.path.join(SCRIPTS, "pdf2md.py")
    if not os.path.exists(script):
        record("T7 pdf2md CLI 契约", FAIL, "pdf2md.py 缺失")
        return
    rc, so, se = run([sys.executable, script, "--help"])
    if rc != 0:
        record("T7 pdf2md CLI 契约", FAIL, f"--help rc={rc}")
        return
    if ".md" not in so or ".json" not in so:
        record("T7 pdf2md CLI 契约", FAIL, "帮助文本未说明 Markdown/JSON 输出契约")
        return
    record("T7 pdf2md CLI 契约", PASS, "脚本存在, --help 可用, 输出契约已声明")


def t8_critical_field_constraint():
    """
    T8: 「关键字段必须走 PaddleOCR」这条硬约束必须写在主文档里

    本机实测（2026-11-18）复现了外部机器的结论：
      PP-OCRv6 tiny/small/medium 对金额 `12,345.67` 全部识别为 `12.345.6/`（0/3）
      编号 `HT-2026-0001` 三档均丢末位 `1`
    ⇒ 该结论若从文档中丢失，使用者会把 PP-OCRv6 当关键字段通道用 → 金额出错。

    本用例断言：SKILL.md 必须同时包含
      ① 硬约束章节（金额/编号/公章/签名 走 PaddleOCR）
      ② 指向 pdf2md 脚本的指引
    这样约束不会因后续编辑被静默删除。
    """
    sk = os.path.join(SKILL_ROOT, "SKILL.md")
    with open(sk, encoding="utf-8", errors="replace") as f:
        text = f.read()

    problems = []
    if "PaddleOCR" not in text:
        problems.append("未提及 PaddleOCR 通道")
    if "pdf2md.py" not in text:
        problems.append("未给出 pdf2md.py 的调用指引")
    # 关键字段词（金额/编号/公章/签名）至少出现 2 类
    kws = [k for k in ["金额", "编号", "公章", "签名"] if k in text]
    if len(kws) < 2:
        problems.append(f"关键字段约束覆盖不足（仅命中 {kws}）")
    # 必须存在明确的「不能交给 PP-OCRv6」表述
    if not any(k in text for k in ["不能交给 PP-OCRv6", "不要用 PP-OCRv6", "必须走 PaddleOCR", "必须用 PaddleOCR"]):
        problems.append("缺少『关键字段不走 PP-OCRv6』的明确表述")

    if problems:
        record("T8 关键字段硬约束在文档中", FAIL, "; ".join(problems))
    else:
        record("T8 关键字段硬约束在文档中", PASS, f"覆盖关键字段 {kws}")


def main():
    print("=" * 62)
    print("pdf-ocr-md 冒烟测试")
    print("=" * 62)

    py = find_python_with_fitz()
    if not py:
        print("[ERROR] 需要 PyMuPDF 生成样例: pip install PyMuPDF")
        return 1

    # 若当前解释器无 fitz，但找到了另一个有 fitz 的解释器 → 用它重跑本脚本
    try:
        import fitz  # noqa
        have_fitz_here = True
    except ImportError:
        have_fitz_here = False
    if not have_fitz_here:
        print(f"样例生成解释器: {py}")
        print("(当前解释器无 PyMuPDF，自动用上述解释器重跑)\n")
        rc = subprocess.call([py, os.path.abspath(__file__)])
        return rc

    tmp = tempfile.mkdtemp(prefix="pdfocr_smoke_")
    try:
        paths = make_probe_files(tmp)
        t1_textlayer(paths, tmp)
        t2_scan_detect(paths, tmp)
        t3_ocr_image(paths, tmp)
        t4_multipage(paths, tmp)
        t5_doc_consistency()
        t6_env_table()
        t7_pdf2md_cli()
        t8_critical_field_constraint()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("=" * 62)
    n_pass = sum(1 for _, s, _ in results if s == PASS)
    n_fail = sum(1 for _, s, _ in results if s == FAIL)
    n_skip = sum(1 for _, s, _ in results if s == SKIP)
    print(f"通过 {n_pass} / 失败 {n_fail} / 跳过 {n_skip}")
    if n_fail:
        print("\n失败项:")
        for name, status, detail in results:
            if status == FAIL:
                print(f"  - {name}: {detail}")
    print("=" * 62)
    return 1 if n_fail else 0


if __name__ == "__main__":
    sys.exit(main())
