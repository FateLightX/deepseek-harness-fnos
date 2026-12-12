#!/usr/bin/env bash
# Prepare the Node.js runtime bundled with the offline fpk.
set -euo pipefail

ARCH_IN="${1:?usage: prepare-node-runtime.sh <x86|arm> [destination]}"
DEST="${2:-app/server/runtime}"
NODE_VERSION="26.15.0"

case "${ARCH_IN}" in
  x86|x64)
    NODE_ARCH="linux-x64"
    NODE_SHA256="8cca2e7a67e8e7d21ba7929638b18c5ad1c77a3229c1105b687dd1522b7c3fc6"
    ;;
  arm|arm64|aarch64)
    NODE_ARCH="linux-arm64"
    NODE_SHA256="9e5b85bcf94d014fa1790a3215f9d72974ad5832fa9f9b9459fa01d415fd30af"
    ;;
  *)
    echo "ERROR: unsupported architecture: ${ARCH_IN}" >&2
    exit 1
    ;;
esac

STEM="node-v${NODE_VERSION}-${NODE_ARCH}"
URL="https://nodejs.org/dist/v${NODE_VERSION}/${STEM}.tar.xz"
WORK="$(mktemp -d)"
trap 'rm -rf "${WORK}"' EXIT

echo "==> downloading Node.js v${NODE_VERSION} (${NODE_ARCH})"
if [ -n "${NODE_RUNTIME_TARBALL:-}" ]; then
  echo "==> using local tarball: ${NODE_RUNTIME_TARBALL}"
  cp "${NODE_RUNTIME_TARBALL}" "${WORK}/${STEM}.tar.xz"
else
  curl -fsSL --retry 3 --retry-delay 2 -o "${WORK}/${STEM}.tar.xz" "${URL}"
fi

if command -v sha256sum >/dev/null 2>&1; then
  printf '%s  %s\n' "${NODE_SHA256}" "${WORK}/${STEM}.tar.xz" | sha256sum -c -
else
  printf '%s  %s\n' "${NODE_SHA256}" "${WORK}/${STEM}.tar.xz" | shasum -a 256 -c -
fi

tar -xJf "${WORK}/${STEM}.tar.xz" -C "${WORK}" \
  "${STEM}/bin/node" \
  "${STEM}/lib/node_modules/npm" \
  "${STEM}/LICENSE"

rm -rf "${DEST}"
mkdir -p "${DEST}/bin" "${DEST}/lib/node_modules"
install -m 755 "${WORK}/${STEM}/bin/node" "${DEST}/bin/node"
cp -a "${WORK}/${STEM}/lib/node_modules/npm" "${DEST}/lib/node_modules/npm"
install -m 644 "${WORK}/${STEM}/LICENSE" "${DEST}/LICENSE"

# Node 26 no longer ships Corepack. The app installs corepack@0.36.0 as an npm
# dependency; copy it when already available, otherwise sync it after npm install.
COREPACK_SRC="$(dirname "${DEST}")/node_modules/corepack"
if [ -f "${COREPACK_SRC}/dist/corepack.js" ]; then
  cp -a "${COREPACK_SRC}" "${DEST}/lib/node_modules/corepack"
fi

write_wrapper() {
  local name="$1" script="$2"
  cat > "${DEST}/bin/${name}" <<EOF
#!/bin/sh
set -eu
BIN_DIR=\$(CDPATH= cd -- "\$(dirname -- "\$0")" && pwd)
exec "\$BIN_DIR/node" "\$BIN_DIR/../lib/node_modules/${script}" "\$@"
EOF
  chmod 755 "${DEST}/bin/${name}"
}

write_wrapper npm "npm/bin/npm-cli.js"
write_wrapper npx "npm/bin/npx-cli.js"
write_wrapper corepack "corepack/dist/corepack.js"
printf 'v%s %s\n' "${NODE_VERSION}" "${NODE_ARCH}" > "${DEST}/VERSION"

if [ "${SKIP_NODE_RUNTIME_EXEC:-0}" != "1" ]; then
  CORE_VER="$("${DEST}/bin/corepack" --version 2>/dev/null || echo pending)"
  echo "==> bundled runtime: $("${DEST}/bin/node" --version), npm $("${DEST}/bin/npm" --version), corepack ${CORE_VER}"
fi

echo "==> bundled Node.js runtime ready: ${DEST}"
