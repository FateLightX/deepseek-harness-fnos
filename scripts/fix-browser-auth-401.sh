#!/usr/bin/env bash
# =============================================================================
# fix-browser-auth-401.sh — 手动修复桌面打开 401
# "dsh web authentication required; reopen the URL printed by dsh web"
# =============================================================================
# 背景: 上游 0.1.2+ 使用浏览器 token 鉴权, 0.3 又重构为 Connection
# Authentication Provider; fpk 桌面入口是静态 URL 裸 /, 无 cookie 即 401.
# cmd/main 启动时本会自动打此补丁; 本脚本用于:
#   - cmd/main 补丁因环境差异静默失败的环境 (如 /usr/bin/python3 缺失)
#   - 升级/重装后不想重启整个应用, 快速热修
#
# 用法 (在 NAS SSH 里, 二选一):
#   bash fix-browser-auth-401.sh
#   curl -sL https://raw.githubusercontent.com/FateLightX/deepseek-harness-fnos/main/scripts/fix-browser-auth-401.sh | sudo bash
#
# 打完需在 应用中心 重启 dsh (或重启 NAS) 生效.
# =============================================================================
set -uo pipefail

# ---- 定位 node (优先 fpk 内置 runtime) ----
NODE=""
for cand in /var/apps/dsh/target/server/runtime/bin/node /var/apps/dsh/server/runtime/bin/node \
            "$(find /vol*/@appcenter/dsh/server/runtime/bin -maxdepth 1 -name node -type f 2>/dev/null | head -1)" \
            /var/apps/nodejs_v24/target/bin/node \
            "$(find /vol*/@appcenter/nodejs_v24 -maxdepth 3 -name node -type f 2>/dev/null | head -1)" \
            "$(command -v node 2>/dev/null)"; do
    [ -x "$cand" ] && NODE="$cand" && break
done
[ -n "$NODE" ] || { echo "❌ 未找到 node (dsh runtime / nodejs_v24 均不可用)"; exit 1; }
echo "==> node: $NODE"

# ---- 定位 0.3 Authentication Provider / 旧版 client-connection ----
AUTH_LIB=""
CC_LIB=""
for cand in \
    /var/apps/dsh/target/server/node_modules/@deepseek-ai/dsh-host-authentication-token/lib/index.js \
    /var/apps/dsh/server/node_modules/@deepseek-ai/dsh-host-authentication-token/lib/index.js \
    /vol*/@appcenter/dsh/server/node_modules/@deepseek-ai/dsh-host-authentication-token/lib/index.js \
    /vol*/@appcenter/deepseek-harness/server/node_modules/@deepseek-ai/dsh-host-authentication-token/lib/index.js; do
    [ -f "$cand" ] && AUTH_LIB="$cand" && break
done
for cand in \
    /var/apps/dsh/target/server/node_modules/@deepseek-ai/dsh-client-connection/lib/index.js \
    /var/apps/dsh/server/node_modules/@deepseek-ai/dsh-client-connection/lib/index.js \
    /vol*/@appcenter/dsh/server/node_modules/@deepseek-ai/dsh-client-connection/lib/index.js \
    /vol*/@appcenter/deepseek-harness/server/node_modules/@deepseek-ai/dsh-client-connection/lib/index.js; do
    [ -f "$cand" ] && CC_LIB="$cand" && break
done
[ -n "$AUTH_LIB$CC_LIB" ] || { echo "❌ 未找到 dsh 认证模块 — dsh fpk 未安装或布局异常"; exit 1; }
[ -n "$AUTH_LIB" ] && echo "==> 0.3 auth: $AUTH_LIB"
[ -n "$CC_LIB" ] && echo "==> legacy connection: $CC_LIB"

if { [ -n "$AUTH_LIB" ] && grep -q "dsh-fnos: trust fence is the authentication boundary" "$AUTH_LIB"; } \
    || { [ -n "$CC_LIB" ] && grep -q "fnos-fpk: browser token auth off" "$CC_LIB"; }; then
    echo "✅ 补丁已在, 无需重复执行. 若仍 401, 请在 应用中心 重启 dsh 后再试."
    exit 0
fi

# ---- 打补丁 (0.3 Provider + 旧版兼容) ----
"$NODE" - "$AUTH_LIB" "$CC_LIB" <<'NODE_PATCH' || { echo "❌ 补丁写入失败 (权限?) — 试试加 sudo 重新运行"; exit 1; }
const fs = require("fs");
const [authPath, legacyPath] = process.argv.slice(2);
let changed = false;
if (authPath) {
  let s = fs.readFileSync(authPath, "utf8");
  const marker = "dsh-fnos: trust fence is the authentication boundary";
  const re = /ctx\.connection\.authentication\.register\(\{\s*authenticate\(request\)\s*\{/;
  const m = re.exec(s);
  if (!s.includes(marker) && m) {
    const at = m.index + m[0].length;
    s = s.slice(0, at) + `\n\t\treturn ctx.connection.browserPeer; /* ${marker} (0.3+) */` + s.slice(at);
    fs.writeFileSync(authPath, s);
    changed = true;
  }
}
if (legacyPath) {
  let s = fs.readFileSync(legacyPath, "utf8");
  const reps = [
    ["PRIVILEGED_METHODS.has(method) && !isTrustedApiRequest(request, []))",
     "PRIVILEGED_METHODS.has(method) && !isTrustedApiRequest(request, trustedHosts))"],
    ["if (interceptor.options.authority === \"loopback\" && !isTrustedApiRequest(request, []))",
     "if (interceptor.options.authority === \"loopback\" && !isTrustedApiRequest(request, this.trustedHosts))"],
    ["const trustedHosts = options.authority === \"loopback\" ? [] : this.trustedHosts;",
     "const trustedHosts = this.trustedHosts;"],
    ["isAuthenticated(request) {\n\t\tconst authority = requestAuthority(request.headers);",
     "isAuthenticated(request) {\n\t\treturn true; /* fnos-fpk: browser token auth off, host/origin trust fence is the gate */\n\t\tconst authority = requestAuthority(request.headers);"]
  ];
  for (const [o, n] of reps) {
    if (s.includes(o) && !s.includes(n)) { s = s.split(o).join(n); changed = true; }
  }
  if (changed) fs.writeFileSync(legacyPath, s);
}
if (changed) console.log("✅ 补丁已写入");
else { console.log("⚠️ 未命中任何模式 — 上游代码结构可能已变化"); process.exit(2); }
NODE_PATCH

echo ""
echo "============== 完成 =============="
echo "下一步 (必做): 应用中心 → dsh → 重启 (运行中的进程仍带旧代码)"
echo "重启后浏览器打开桌面图标即可, 不再 401."
if [ -n "$AUTH_LIB" ]; then
    echo "验证: grep -c 'dsh-fnos: trust fence is the authentication boundary' '$AUTH_LIB'  → 应输出 1"
else
    echo "验证: grep -c 'fnos-fpk: browser token auth off' '$CC_LIB'  → 应输出 1"
fi
