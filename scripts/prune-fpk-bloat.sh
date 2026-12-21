#!/usr/bin/env bash
# =============================================================================
# prune-fpk-bloat.sh — 打包前裁剪 node_modules 与内置 npm 的非运行时冗余文件
# -----------------------------------------------------------------------------
# 目标: 缩减 fpk 体积与小文件数量 (加速下载、上传、热更新 tar -zxf 与 chown -RH),
# 同时严格保留所有运行时代码、原生模块、LICENSE 及 @deepseek-ai/* 内部资源文件.
#
# 用法: bash scripts/prune-fpk-bloat.sh [app/server]
# =============================================================================
set -euo pipefail

SERVER_DIR="${1:-app/server}"
[ -d "${SERVER_DIR}" ] || { echo "ERROR: ${SERVER_DIR} not found" >&2; exit 1; }

before_kb="$(du -sk "${SERVER_DIR}" | awk '{print $1}')"
before_files="$(find "${SERVER_DIR}" -type f | wc -l | tr -d ' ')"

# 1. 内置 npm 文档 / manpage (运行时无需)
NPM_DIR="${SERVER_DIR}/runtime/lib/node_modules/npm"
if [ -d "${NPM_DIR}" ]; then
    rm -rf "${NPM_DIR}/docs" "${NPM_DIR}/man" 2>/dev/null || true
fi

# 2. node_modules 裁剪
NM_DIR="${SERVER_DIR}/node_modules"
if [ -d "${NM_DIR}" ]; then
    # 2a) 全局移除 TypeScript 类型声明与 sourcemap (所有包运行时均不加载)
    find "${NM_DIR}" -type f \( \
        -name '*.d.ts' -o -name '*.d.mts' -o -name '*.d.cts' \
        -o -name '*.js.map' -o -name '*.mjs.map' -o -name '*.cjs.map' -o -name '*.css.map' \
    \) -delete 2>/dev/null || true

    # 2b) 仅在第三方依赖中清理标准包文档与测试/示例目录 (跳过 @deepseek-ai/* 避免误删内置提示词/资源)
    # 注意: 不能用 -delete (-delete 隐式开启 -depth 会使 -prune 失效), 统一用 -exec rm
    find "${NM_DIR}" -path "${NM_DIR}/@deepseek-ai" -prune -o -type f \( \
        -iname 'README.md' -o -iname 'README.markdown' -o -iname 'README.txt' \
        -o -iname 'CHANGELOG.md' -o -iname 'HISTORY.md' -o -iname 'CHANGES.md' \
        -o -iname 'CONTRIBUTING.md' -o -iname 'SECURITY.md' -o -iname 'AUTHORS' \
        -o -name '.npmignore' -o -name '.eslintrc*' -o -name '.prettierrc*' -o -name 'tsconfig.json' \
    \) -exec rm -f {} + 2>/dev/null || true

    find "${NM_DIR}" -path "${NM_DIR}/@deepseek-ai" -prune -o -type d \( \
        -name '__tests__' -o -name 'test' -o -name 'tests' \
        -o -name 'example' -o -name 'examples' \
        -o -name 'benchmark' -o -name 'benchmarks' \
    \) -exec rm -rf {} + 2>/dev/null || true
fi

after_kb="$(du -sk "${SERVER_DIR}" | awk '{print $1}')"
after_files="$(find "${SERVER_DIR}" -type f | wc -l | tr -d ' ')"
saved_kb=$((before_kb - after_kb))
saved_files=$((before_files - after_files))
echo "==> prune-fpk-bloat: ${before_kb}KB -> ${after_kb}KB (saved ${saved_kb}KB, -${saved_files} files)"
