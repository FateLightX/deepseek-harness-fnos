#!/usr/bin/env bash
# 仅 Linux x86_64 可制作 fnOS 运行包。
set -euo pipefail
cd "$(dirname "$0")/.."
[ "$(uname -sm)" = 'Linux x86_64' ] || { echo '需要 Linux x86_64 构建环境' >&2; exit 1; }
node -e 'if (process.arch !== "x64" || !process.versions.node.startsWith("26.")) process.exit(1)'
export REVISION="${REVISION:-1}"
[[ "$REVISION" =~ ^[1-9][0-9]*$ ]] || exit 1
out="${OUTPUT_DIR:-$PWD/dist-payload}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
work="$(mktemp -d)"
trap 'python3 -c "import shutil, sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
server="$work/server"
mkdir "$server"
cp app/server/package.json app/server/package-lock.json "$server/"
npm --prefix "$server" ci --registry=https://registry.npmjs.org/ --no-audit --no-fund
node cmd/patch_runtime_compat.js "$server"
scope="$server/node_modules/@deepseek-ai"
index="$scope/dsh-web-frontend/dist/index.html"
python3 scripts/inject_crypto_polyfill.py "$index"
python3 cmd/patch_settings_memory.py "$scope"
grep -Fq 'crypto.randomUUID' "$index"
grep -Fq 'dsh-fnos: settings host-mode patch' "$scope/dsh-client-ui-settings/lib/client.js"
bash scripts/prune-fpk-bloat.sh "$server"
# npm 的 .bin 仅在构建时使用，保留 Corepack 自带的实体脚本。
find "$server/node_modules" -type l -path '*/.bin/*' -delete
if [ -n "$(find "$server" -type l -print -quit)" ]; then
    echo '运行包包含未处理的符号链接' >&2
    exit 1
fi
chmod +x "$server"/node_modules/corepack/shims/{corepack,pnpm,pnpx,yarn,yarnpkg}
version="$(python3 cmd/payload.py pack "$work")"
node --check "$scope/dsh/lib/bin.js"
node "$server/node_modules/corepack/dist/corepack.js" --version
(
    cd "$server"
    node -e 'require("node-pty"); require("koffi"); require("sharp")'
)
name="dsh-payload-${version}-x86.tar.gz"
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --hard-dereference \
    -cf - -C "$work" payload.json server | gzip -n > "$out/$name"
(
    cd "$out"
    sha256sum "$name" > "$name.sha256"
    sha256sum -c "$name.sha256"
)
python3 - "$out/$name" "$work" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, 'cmd')
import payload
archive, root = map(Path, sys.argv[1:])
assert 0 < archive.stat().st_size <= payload.MAX_DOWNLOAD
check = root / 'check'
check.mkdir()
payload.extract(archive, check)
info = payload.read_json(root / 'payload.json')
payload.verify(check, info['dsh_version'], info['revision'])
PY
