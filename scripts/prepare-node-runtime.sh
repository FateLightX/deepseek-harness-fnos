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
    LIBATOMIC_URL="https://deb.debian.org/debian/pool/main/g/gcc-12/libatomic1_12.2.0-14+deb12u1_amd64.deb"
    LIBATOMIC_SHA256="fbd4e154a6b444229ea002cc209df099209c0adc09102e5fd21239a3d2b55e2d"
    LIBATOMIC_PATH="usr/lib/x86_64-linux-gnu/libatomic.so.1.2.0"
    ;;
  arm|arm64|aarch64)
    NODE_ARCH="linux-arm64"
    NODE_SHA256="9e5b85bcf94d014fa1790a3215f9d72974ad5832fa9f9b9459fa01d415fd30af"
    LIBATOMIC_URL="https://deb.debian.org/debian/pool/main/g/gcc-12/libatomic1_12.2.0-14+deb12u1_arm64.deb"
    LIBATOMIC_SHA256="1693aa13ce2b30d061a519fc28b77b9bab8c8e45804ced5969d99821e1bc2159"
    LIBATOMIC_PATH="usr/lib/aarch64-linux-gnu/libatomic.so.1.2.0"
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

echo "==> preparing bundled libatomic.so.1"
if [ -n "${LIBATOMIC_DEB:-}" ]; then
  echo "==> using local libatomic package: ${LIBATOMIC_DEB}"
  cp "${LIBATOMIC_DEB}" "${WORK}/libatomic1.deb"
else
  curl -fsSL --retry 3 --retry-delay 2 -o "${WORK}/libatomic1.deb" "${LIBATOMIC_URL}"
fi
if command -v sha256sum >/dev/null 2>&1; then
  printf '%s  %s\n' "${LIBATOMIC_SHA256}" "${WORK}/libatomic1.deb" | sha256sum -c -
else
  printf '%s  %s\n' "${LIBATOMIC_SHA256}" "${WORK}/libatomic1.deb" | shasum -a 256 -c -
fi
mkdir -p "${WORK}/libatomic"
(
  cd "${WORK}/libatomic"
  ar x "${WORK}/libatomic1.deb"
  tar -xf data.tar.*
)

tar -xJf "${WORK}/${STEM}.tar.xz" -C "${WORK}" \
  "${STEM}/bin/node" \
  "${STEM}/lib/node_modules/npm" \
  "${STEM}/LICENSE"

rm -rf "${DEST}"
mkdir -p "${DEST}/bin" "${DEST}/lib/node_modules"
install -m 755 "${WORK}/${STEM}/bin/node" "${DEST}/bin/node"
cp -a "${WORK}/${STEM}/lib/node_modules/npm" "${DEST}/lib/node_modules/npm"
# 裁剪 npm 帮助文档与 manpage (纯文档, 运行时无需, 减少 fpk 体积与文件数)
rm -rf "${DEST}/lib/node_modules/npm/docs" "${DEST}/lib/node_modules/npm/man" 2>/dev/null || true
install -m 644 "${WORK}/${STEM}/LICENSE" "${DEST}/LICENSE"
install -m 755 "${WORK}/libatomic/${LIBATOMIC_PATH}" "${DEST}/lib/libatomic.so.1"
curl -fsSL --retry 3 -o "${DEST}/LIBATOMIC-LICENSE.txt" \
  "https://metadata.ftp-master.debian.org/changelogs/main/g/gcc-12/gcc-12_12.2.0-14+deb12u1_copyright"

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
LIB_DIR="\$BIN_DIR/../lib"
export LD_LIBRARY_PATH="\$LIB_DIR\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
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
  echo "==> bundled runtime: $("${DEST}/bin/node" --version), npm $("${DEST}/bin/npm" --version), corepack ${CORE_VER}, libatomic $(du -h "${DEST}/lib/libatomic.so.1" | awk '{print $1}')"
fi

echo "==> bundled Node.js runtime ready: ${DEST}"
