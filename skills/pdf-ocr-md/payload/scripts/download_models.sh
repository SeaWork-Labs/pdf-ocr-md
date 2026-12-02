#!/usr/bin/env bash
# download_models.sh — PP-OCRv6 ONNX 模型下载（国内镜像优先）
#
# 用法:
#   bash scripts/download_models.sh all         # 下载三档
#   bash scripts/download_models.sh tiny        # 只下 tiny
#   bash scripts/download_models.sh small medium
#   bash scripts/download_models.sh --check     # 只校验已有模型完整性（不下载）
#
# 目标目录（与 pdf_ocr_v6.py 的 MODELS_BASE 一致）:
#   ~/.workbuddy/.venvs/ppocrv6_models/
#     ├── ppocrv6_onnx/          <- tiny（目录名不带 tier 后缀，见下）
#     ├── ppocrv6_small_onnx/
#     └── ppocrv6_medium_onnx/
#
# 镜像优先级: modelscope > hf-mirror > GitHub（国内常不可达）
# 已知: GitHub / huggingface.co 在国内常不可达，故默认不优先使用。

set -u

MODELS_BASE="${PPOCRv6_MODELS_BASE:-$HOME/.workbuddy/.venvs/ppocrv6_models}"
RELEASE_BASE="https://github.com/andyhuo520/ppocrv6-studio/releases/download"

# tier → 目录名（tiny 不带 tier 后缀，是模型包的历史命名，勿改）
declare -A TIER_DIR=(
  [tiny]="ppocrv6_onnx"
  [small]="ppocrv6_small_onnx"
  [medium]="ppocrv6_medium_onnx"
)

# 校验模型目录是否完整（det/rec 各需 inference.onnx，rec 需字典）
check_one() {
  local tier="$1"
  local dir="${TIER_DIR[$tier]}"
  local dest="$MODELS_BASE/$dir"
  local missing=()

  [ -f "$dest/det/inference.onnx" ] || missing+=("det/inference.onnx")
  [ -f "$dest/rec/inference.onnx" ] || missing+=("rec/inference.onnx")
  [ -f "$dest/rec/inference.yml" ] || [ -f "$dest/inference.yml" ] \
    || missing+=("rec/inference.yml (字符字典)")

  if [ ${#missing[@]} -eq 0 ]; then
    local sz
    sz=$(du -sh "$dest" 2>/dev/null | cut -f1)
    echo "[完整] $tier  $dir  (${sz:-?})"
    return 0
  fi
  echo "[缺失] $tier  $dir  缺: ${missing[*]}"
  return 1
}

download_one() {
  local tier="$1"
  local dir="${TIER_DIR[$tier]}"
  local dest="$MODELS_BASE/$dir"

  if [ -f "$dest/det/inference.onnx" ] && [ -f "$dest/rec/inference.onnx" ]; then
    echo "[跳过] $tier 已存在: $dest"
    return 0
  fi

  echo "[下载] $tier -> $dest"
  mkdir -p "$dest"

  local ok=0
  # 1) 魔搭社区（国内可达，无需额外工具时优先尝试）
  if command -v modelscope >/dev/null 2>&1; then
    echo "  尝试 modelscope.cn ..."
    if modelscope download --model andyhuo520/ppocrv6-studio --local_dir "$dest" >/dev/null 2>&1; then
      ok=1
    fi
  fi

  # 2) hf-mirror（huggingface 镜像，需 huggingface-cli）
  if [ "$ok" -eq 0 ] && command -v huggingface-cli >/dev/null 2>&1; then
    echo "  尝试 hf-mirror.com ..."
    if HF_ENDPOINT=https://hf-mirror.com huggingface-cli download \
         andyhuo520/ppocrv6-studio --local-dir "$dest" >/dev/null 2>&1; then
      ok=1
    fi
  fi

  # 3) GitHub Releases（国内可能不可达，失败则继续下一个源）
  if [ "$ok" -eq 0 ]; then
    echo "  尝试 GitHub Releases ..."
    for f in det.onnx rec.onnx inference.yml char_dict.json; do
      curl -fsSL --retry 2 --connect-timeout 15 \
        "$RELEASE_BASE/$tier/$f" -o "$dest/$f" 2>/dev/null || true
    done
    if [ -f "$dest/det.onnx" ]; then
      mkdir -p "$dest/det" "$dest/rec"
      mv "$dest/det.onnx" "$dest/det/inference.onnx" 2>/dev/null || true
      mv "$dest/rec.onnx" "$dest/rec/inference.onnx" 2>/dev/null || true
      mv "$dest/inference.yml" "$dest/rec/inference.yml" 2>/dev/null || true
      mv "$dest/char_dict.json" "$dest/rec/char_dict.json" 2>/dev/null || true
      ok=1
    fi
  fi

  if [ "$ok" -eq 1 ] && [ -f "$dest/det/inference.onnx" ]; then
    echo "[完成] $tier"
    return 0
  fi

  echo "[失败] $tier — 手动下载指引:"
  echo "    首选:   https://www.modelscope.cn/  (pip install modelscope)"
  echo "    镜像:   https://hf-mirror.com/  (HF_ENDPOINT=https://hf-mirror.com)"
  echo "    兜底:   $RELEASE_BASE/$tier/  (GitHub，国内可能不可达)"
  echo "    解压后确保目录结构: $dest/{det,rec}/inference.onnx + rec/inference.yml"
  return 1
}

# ── 参数解析 ────────────────────────────────────────────────
CHECK_ONLY=0
if [ "${1:-}" = "--check" ]; then
  CHECK_ONLY=1
  shift
fi

targets=("$@")
if [ ${#targets[@]} -eq 0 ] || [ "${targets[0]:-}" = "all" ]; then
  targets=(tiny small medium)
fi

if [ "$CHECK_ONLY" -eq 1 ]; then
  echo "模型目录: $MODELS_BASE"
  fail=0
  for t in "${targets[@]}"; do
    if [ -z "${TIER_DIR[$t]:-}" ]; then
      echo "[跳过] 未知档位: $t（可选 tiny/small/medium/all）"
      continue
    fi
    check_one "$t" || fail=1
  done
  exit $fail
fi

fail=0
for t in "${targets[@]}"; do
  if [ -z "${TIER_DIR[$t]:-}" ]; then
    echo "[跳过] 未知档位: $t（可选 tiny/small/medium/all）"
    continue
  fi
  download_one "$t" || fail=1
done

echo
echo "模型目录: $MODELS_BASE"
ls -1 "$MODELS_BASE" 2>/dev/null | sed 's/^/  - /'
exit $fail
