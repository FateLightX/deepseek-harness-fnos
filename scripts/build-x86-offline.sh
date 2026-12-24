#!/usr/bin/env bash
# 在独立目录组装控制台 FPK，避免本机的依赖和构建缓存混入应用。
set -euo pipefail
cd "$(dirname "$0")/.."
version="$(cat VERSION)"
test "$(sed -n 's/^version[[:space:]]*=[[:space:]]*//p' manifest)" = "$version"
grep -Eq '^install_dep_apps[[:space:]]*=[[:space:]]*nodejs_v26:bunjs$' manifest
grep -Eq '^platform[[:space:]]*=[[:space:]]*x86$' manifest
out="${OUTPUT_DIR:-$PWD/dist-fpk}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
work="$(mktemp -d)"
trap 'python3 -c "import shutil, sys; shutil.rmtree(sys.argv[1])" "$work"' EXIT
npm --prefix design-preview ci --no-audit --no-fund
npm --prefix design-preview run build
node --check cmd/dashboard.js
node --check cmd/process-tree.js
node scripts/verify-inline-js.js cmd/dashboard.js
python3 scripts/test_gateway_base.py
python3 scripts/test_payload.py
for file in cmd/main cmd/*_init cmd/*_callback cmd/*.sh; do
    bash -n "$file"
done
mkdir -p "$work/app/ui" "$work/cmd"
cp -R manifest ICON.PNG ICON_256.PNG config wizard "$work/"
cp -R app/ui/config app/ui/images app/ui/console "$work/app/ui/"
cp cmd/main cmd/*_init cmd/*_callback cmd/runtime_env.sh cmd/migrate-current-payload.sh \
   cmd/dashboard.js cmd/process-tree.js cmd/proxy.py cmd/payload.py cmd/patch_workspace_default.js "$work/cmd/"
chmod +x "$work"/cmd/*
for variant in iframe url; do
    suffix=''
    if [ "$variant" = iframe ]; then suffix='-iframe'; fi
    python3 - "$work/app/ui/config" "$variant" <<'PY'
import json, sys
from pathlib import Path
file = Path(sys.argv[1])
config = json.loads(file.read_text())
entry = config['.url']['dsh.Application']
assert entry['gatewayPrefix'] == '/app/dsh' and entry['url'] == '/app/dsh/console/'
entry['type'] = sys.argv[2]
file.write_text(json.dumps(config, indent=2, ensure_ascii=False) + '\n')
PY
    (
        cd "$work"
        "${FNPACK_BIN:-fnpack}" build -d .
    )
    pkg="dsh-${version}${suffix}-x86.fpk"
    python3 - "$work/dsh.fpk" "$variant" <<'PY'
import json, tarfile, sys
with tarfile.open(sys.argv[1], 'r:gz') as archive:
    files = {m.name.removeprefix('./'):m for m in archive}
    for required in ['cmd/main', 'cmd/payload.py', 'cmd/process-tree.js', 'cmd/upgrade_init', 'cmd/runtime_env.sh']:
        assert required in files, required
    assert b'nodejs_v26:bunjs' in archive.extractfile(files['manifest']).read()
    with tarfile.open(fileobj=archive.extractfile(files['app.tgz']), mode='r:gz') as app:
        contents = {m.name.removeprefix('./'):m for m in app}
        assert 'ui/console/index.html' in contents
        assert any(n.startswith('ui/console/assets/') and n.endswith('.js') for n in contents)
        assert not any(n.startswith('server/') or 'node_modules' in n.split('/') or n.endswith(('/node','/libatomic.so.1')) for n in contents)
        config = json.load(app.extractfile(contents['ui/config']))['.url']['dsh.Application']
        assert config['type'] == sys.argv[2] and config['url'] == '/app/dsh/console/'
PY
    mv "$work/dsh.fpk" "$out/$pkg"
    (cd "$out" && shasum -a 256 "$pkg" > "$pkg.sha256")
done
