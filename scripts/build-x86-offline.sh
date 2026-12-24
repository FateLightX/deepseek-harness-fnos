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
python3 scripts/test_gateway_base.py
python3 scripts/test_payload.py
for file in cmd/main cmd/*_init cmd/*_callback cmd/*.sh; do
    bash -n "$file"
done
mkdir -p "$work/app/ui" "$work/cmd"
cp -R manifest ICON.PNG ICON_256.PNG config wizard "$work/"
cp -R app/ui/config app/ui/images app/ui/console "$work/app/ui/"
cp cmd/main cmd/*_init cmd/*_callback cmd/runtime_env.sh \
   cmd/dashboard.js cmd/process-tree.js cmd/proxy.py cmd/payload.py cmd/patch_workspace_default.js "$work/cmd/"
chmod +x "$work"/cmd/*
(
    cd "$work"
    "${FNPACK_BIN:-fnpack}" build -d .
)
pkg="dsh-${version}-iframe-x86.fpk"
python3 - "$work/dsh.fpk" "$version" <<'PY'
import json
import sys
import tarfile

with tarfile.open(sys.argv[1], 'r:gz') as archive:
    files = {m.name.removeprefix('./'): m for m in archive}
    for required in ['cmd/main', 'cmd/payload.py', 'cmd/process-tree.js', 'cmd/upgrade_init',
                     'cmd/runtime_env.sh', 'cmd/dashboard.js', 'cmd/proxy.py']:
        assert required in files, required
    values = {}
    for line in archive.extractfile(files['manifest']).read().decode().splitlines():
        if '=' in line:
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip()
    assert values['appname'] == 'dsh' and values['version'] == sys.argv[2]
    assert values['platform'] == 'x86' and values['install_dep_apps'] == 'nodejs_v26:bunjs'
    assert values['micro_app'] == 'true' and not values.get('service_port')
    with tarfile.open(fileobj=archive.extractfile(files['app.tgz']), mode='r:gz') as app:
        contents = {m.name.removeprefix('./'): m for m in app}
        index = app.extractfile(contents['ui/console/index.html']).read()
        assert b'/app/dsh/_console/assets/' in index
        assert any(n.startswith('ui/console/assets/') and n.endswith('.js') for n in contents)
        assert not any(n.startswith('server/') or 'node_modules' in n.split('/') or n.endswith(('/node', '/libatomic.so.1')) for n in contents)
        entries = json.load(app.extractfile(contents['ui/config']))['.url']
        assert list(entries) == [values['desktop_applaunchname']] == ['dsh.Application']
        config = entries['dsh.Application']
        assert config['type'] == 'iframe' and config['microApp'] is True
        assert config['gatewaySocket'] == 'app.sock' and not config.get('port')
        assert config['gatewayPrefix'] == config['url'] == '/app/dsh'
PY
mv "$work/dsh.fpk" "$out/$pkg"
(
    cd "$out"
    shasum -a 256 "$pkg" > "$pkg.sha256"
    shasum -a 256 -c "$pkg.sha256"
)
