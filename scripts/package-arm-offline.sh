#!/usr/bin/env bash
# =============================================================================
# package-arm-offline.sh
# -----------------------------------------------------------------------------
# 在 101 (x86 fnOS) 打包机 上, 用 GitHub Actions 产出的 ARM64 node_modules,
# 打包 DeepSeek Harness 的 ARM 离线安装版 fpk。
#
# 用法:
#   bash scripts/package-arm-offline.sh <node_modules-arm64.tar.gz>
#
# 前置:
#   - 本机已安装 fnpack (飞牛官方打包工具)
#   - 本机能访问 GitHub (clone FateLightX/deepseek-harness-fnos)
#
# 流程:
#   1. clone/更新 deepseek-harness-fnos (fpk 源码)
#   2. 解压 ARM64 node_modules 到 app/server/node_modules
#   3. manifest: platform = arm
#   4. fnpack build → dsh-<ver>-arm.fpk
#   5. 按交付规范复制到 /vol1/1000/fnOS App/fpk/dsh/
# =============================================================================
set -euo pipefail

NM_TAR="${1:?用法: package-arm-offline.sh <node_modules-arm64.tar.gz>}"
NM_TAR="$(realpath "${NM_TAR}")"

[ -f "${NM_TAR}" ] || { echo "错误: ${NM_TAR} 不存在" >&2; exit 1; }

# ---- 配置 (可按需修改) ----
REPO_URL="https://github.com/FateLightX/deepseek-harness-fnos.git"
BUILD_ROOT="${HOME}/build"
SRC_DIR="${BUILD_ROOT}/deepseek-harness-fnos"
# 交付目录 (fnOS 应用中心手动安装扫描此目录)
DELIVERY_NEW="/vol1/1000/fnOS App/fpk/dsh"
DELIVERY_OLD="/vol1/1000/fnOS App/old_fpk/dsh"
# 数据卷路径按实际调整: 若 /vol1 不在, 回退到 /vol4
[ -d "/vol1" ] || DELIVERY_NEW="/vol4/1000/fnOS App/fpk/dsh"
[ -d "/vol1" ] || DELIVERY_OLD="/vol4/1000/fnOS App/old_fpk/dsh"

command -v fnpack >/dev/null 2>&1 || { echo "错误: 未找到 fnpack (飞牛打包工具)" >&2; exit 1; }

# fnpack 版本守卫: 1.2.4+ 拒绝预发布版本号 (Invalid version "x.y.z-rc.n"),
# rc/alpha 打包固定用 1.2.1 (与 CI / build-x86-offline.sh 一致)
FPACK_VER="$(fnpack --help 2>&1 | grep -oE 'Version [0-9.]+' | awk '{print $2}')"
if [ -n "${FPACK_VER}" ] && [ "${FPACK_VER}" != "1.2.1" ]; then
  echo "==> fnpack ${FPACK_VER} 对预发布版本号过严, 切换 1.2.1 (临时, 不动系统)"
  mkdir -p /tmp/fnpack121
  curl -fsSL -o /tmp/fnpack121/fnpack "https://static2.fnnas.com/fnpack/fnpack-1.2.1-linux-amd64" \
    && chmod +x /tmp/fnpack121/fnpack \
    && export PATH="/tmp/fnpack121:${PATH}" \
    || { echo "错误: fnpack 1.2.1 下载失败, 预发布版本将无法打包" >&2; exit 1; }
fi

echo "==> ARM node_modules 归档: ${NM_TAR}"
echo "==> 构建目录: ${SRC_DIR}"

# ---- 1. clone / 更新 fpk 源码 ----
mkdir -p "${BUILD_ROOT}"
if [ -d "${SRC_DIR}/.git" ]; then
  echo "==> 更新已有仓库..."
  git -C "${SRC_DIR}" fetch --tags --force
  git -C "${SRC_DIR}" checkout main
  git -C "${SRC_DIR}" pull --ff-only
else
  echo "==> clone 仓库..."
  git clone --depth 1 "${REPO_URL}" "${SRC_DIR}"
fi

cd "${SRC_DIR}"

# 读取版本号 (manifest 里 version=xxx)
VERSION="$(grep -E '^version[[:space:]]*=' manifest | head -1 | sed 's/.*=//;s/[[:space:]]//g')"
echo "==> 版本: ${VERSION}"

# ---- 2. 替换 app/server/node_modules 为 ARM64 版 ----
echo "==> 解压 ARM64 node_modules 到 app/server/ ..."
rm -rf app/server/node_modules
tar -xzf "${NM_TAR}" -C app/server/
[ -f "app/server/node_modules/@deepseek-ai/dsh/lib/bin.js" ] || {
  echo "错误: 解压后缺少 @deepseek-ai/dsh/lib/bin.js, 归档可能不对" >&2; exit 1; }
# 归档已解压就位, 删除以防 fnpack 打进 fpk (48MB 冗余)
rm -f app/server/node_modules-*.tar.gz
echo "==> node_modules 就位:"
ls -d app/server/node_modules/@deepseek-ai/dsh 2>/dev/null

echo "==> 准备内置 ARM64 Node.js 26.15.0 运行时..."
SKIP_NODE_RUNTIME_EXEC=1 bash scripts/prepare-node-runtime.sh arm app/server/runtime
SKIP_RUNTIME_EXEC=1 bash cmd/sync_corepack_runtime.sh app/server
test -x app/server/runtime/bin/node
test -f app/server/runtime/lib/node_modules/corepack/dist/corepack.js

echo "==> 应用本地补丁 (runtime compat + crypto polyfill + settings memory->host)..."
node cmd/patch_runtime_compat.js app/server
INDEX="app/server/node_modules/@deepseek-ai/dsh-web-frontend/dist/index.html"
test -f "${INDEX}" || { echo "错误: ${INDEX} 不存在" >&2; exit 1; }
python3 scripts/inject_crypto_polyfill.py "${INDEX}"
grep -q "crypto.randomUUID" "${INDEX}" || { echo "错误: polyfill 注入失败" >&2; exit 1; }
python3 cmd/patch_settings_memory.py app/server/node_modules/@deepseek-ai
node scripts/verify-inline-js.js cmd/dashboard.js

echo "==> 裁剪非运行时冗余文件 + 移除 node_modules symlink (fnpack 不支持 symlink)..."
bash scripts/prune-fpk-bloat.sh app/server
find app/server/node_modules -type l -delete 2>/dev/null || true
chmod -R a+rX app/server/node_modules/ 2>/dev/null || true

# ---- 3. manifest: platform = arm ----
echo "==> manifest platform → arm ..."
if grep -qE '^platform[[:space:]]*=' manifest; then
  sed -i 's/^platform[[:space:]]*=.*/platform               = arm/' manifest
else
  echo "platform               = arm" >> manifest
fi
grep -E '^(platform|appname|version)[[:space:]]*=' manifest

# ---- 4. fnpack build (url 版 + iframe 版两个变体) ----
# 命名规范: dsh-<ver>[-iframe]-arm.fpk
#   - url 版    → dsh-<ver>-arm.fpk
#   - iframe 版 → dsh-<ver>-iframe-arm.fpk
build_variant() {
  local variant="$1"   # "" 或 "iframe"
  local type_val="$2"  # "url" 或 "iframe"
  local suffix="$3"    # "" 或 "-iframe"

  # 切换 app/ui/config 的 type
  sed -i "s/\"type\": \"[a-z]*\"/\"type\": \"${type_val}\"/" app/ui/config
  echo "==> app/ui/config type = ${type_val}"

  rm -f dsh.fpk
  fnpack build -d .
  [ -f "dsh.fpk" ] || { echo "错误: fnpack build 未产出 dsh.fpk (${variant})" >&2; exit 1; }

  local fpk="dsh-${VERSION}${suffix}-arm.fpk"
  mv dsh.fpk "${fpk}"
  echo "==> 打包完成: ${SRC_DIR}/${fpk}"
  ls -lh "${fpk}"
  FPK="${fpk}"
}

# 备份原始 config
cp app/ui/config "${WORKSPACE_BAK:-/tmp/dsh-ui-config.bak}"

# 先打 url 版
build_variant "url" "url" ""

# 再打 iframe 版
build_variant "iframe" "iframe" "-iframe"

# 还原原始 config
cp "${WORKSPACE_BAK:-/tmp/dsh-ui-config.bak}" app/ui/config

# ---- 5. 打包伴生桌面应用 (dsh-dashboard.fpk) ----
mkdir -p "${DELIVERY_NEW}" "${DELIVERY_OLD}"
if [ -d "${SRC_DIR}/dashboard-app" ]; then
  echo "==> 打包伴生应用 dsh-dashboard.fpk ..."
  cd "${SRC_DIR}/dashboard-app"
  chmod +x cmd/* 2>/dev/null || true
  rm -f dsh-dashboard*.fpk
  fnpack build -d .
  if [ -f "dsh-dashboard.fpk" ]; then
    DASH_VER="$(grep -E '^version[[:space:]]*=' manifest | head -1 | sed 's/.*=//;s/[[:space:]]//g')"
    mv dsh-dashboard.fpk "dsh-dashboard-v${DASH_VER}.fpk"
    echo "==> 伴生应用打包完成: dsh-dashboard-v${DASH_VER}.fpk"
    cp "dsh-dashboard-v${DASH_VER}.fpk" "${DELIVERY_NEW}/" && chmod 644 "${DELIVERY_NEW}/dsh-dashboard-v${DASH_VER}.fpk"
  else
    echo "警告: dashboard-app fnpack build 未生成 fpk, 跳过交付" >&2
  fi
  cd "${SRC_DIR}"
fi

# ---- 6. 复制到交付目录 (chmod 644) ----
echo "==> 交付到 ${DELIVERY_NEW} ..."
mkdir -p "${DELIVERY_NEW}" "${DELIVERY_OLD}"
# 移走旧 ARM fpk 到历史
if compgen -G "${DELIVERY_NEW}/dsh-*-arm.fpk" >/dev/null 2>&1; then
  mv "${DELIVERY_NEW}"/dsh-*-arm.fpk "${DELIVERY_OLD}/" 2>/dev/null || true
fi
# 复制本批两个变体
for f in dsh-${VERSION}-arm.fpk dsh-${VERSION}-iframe-arm.fpk; do
  [ -f "$f" ] || { echo "警告: $f 不存在, 跳过交付" >&2; continue; }
  cp "$f" "${DELIVERY_NEW}/"
  chmod 644 "${DELIVERY_NEW}/${f}"
done

echo ""
echo "==============================================================="
echo "✅ ARM 离线安装包已生成并交付:"
echo "   ${DELIVERY_NEW}/dsh-${VERSION}-arm.fpk         (url 版)"
echo "   ${DELIVERY_NEW}/dsh-${VERSION}-iframe-arm.fpk  (iframe 版)"
if compgen -G "${DELIVERY_NEW}/dsh-dashboard-*.fpk" >/dev/null 2>&1; then
  echo "   ${DELIVERY_NEW}/dsh-dashboard-v*.fpk     (伴生桌面管理面板应用)"
fi
echo ""
echo "   部署到 ARM fnOS 设备: 应用中心 → 手动安装 → 选对应架构 fpk"
echo "   说明: 内置 ARM64 node_modules (glibc≤2.28 兼容), 免联网"
echo "==============================================================="
