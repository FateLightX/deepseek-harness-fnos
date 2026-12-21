#!/usr/bin/env bash
# Copy the packaged corepack dependency into the bundled Node.js runtime.
set -euo pipefail

ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)/app/server}"
SERVER_DIR=""
for cand in "${ROOT}" "${ROOT}/server" "${ROOT}/target/server"; do
    if [ -f "${cand}/node_modules/corepack/dist/corepack.js" ] \
        && [ -f "${cand}/runtime/bin/node" ]; then
        SERVER_DIR="${cand}"
        break
    fi
done

[ -n "${SERVER_DIR}" ] || {
    echo "ERROR: server/runtime or node_modules/corepack not found under ${ROOT}" >&2
    exit 1
}

SRC="${SERVER_DIR}/node_modules/corepack"
RUNTIME="${SERVER_DIR}/runtime"
DEST="${RUNTIME}/lib/node_modules/corepack"
mkdir -p "${RUNTIME}/bin" "${RUNTIME}/lib/node_modules"

if [ -f "${DEST}/dist/corepack.js" ] && cmp -s "${SRC}/package.json" "${DEST}/package.json" \
    && [ -x "${RUNTIME}/bin/npm" ] && [ -x "${RUNTIME}/bin/npx" ] && [ -x "${RUNTIME}/bin/corepack" ]; then
    echo "corepack runtime: already synced"
    exit 0
fi

if [ -f "${DEST}/dist/corepack.js" ] && cmp -s "${SRC}/package.json" "${DEST}/package.json"; then
    echo "corepack runtime: wrappers refreshed"
else
    rm -rf "${DEST}"
    cp -a "${SRC}" "${DEST}"
    echo "corepack runtime: synced"
fi

write_wrapper() {
    local name="$1" script="$2"
    cat > "${RUNTIME}/bin/${name}" <<EOF
#!/bin/sh
set -eu
BIN_DIR=\$(CDPATH= cd -- "\$(dirname -- "\$0")" && pwd)
LIB_DIR="\$BIN_DIR/../lib"
export LD_LIBRARY_PATH="\$LIB_DIR\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
exec "\$BIN_DIR/node" "\$BIN_DIR/../lib/node_modules/${script}" "\$@"
EOF
    chmod 755 "${RUNTIME}/bin/${name}"
}

write_wrapper npm "npm/bin/npm-cli.js"
write_wrapper npx "npm/bin/npx-cli.js"
write_wrapper corepack "corepack/dist/corepack.js"

if [ "${SKIP_RUNTIME_EXEC:-0}" != "1" ]; then
    echo "corepack version: $("${RUNTIME}/bin/corepack" --version)"
fi
