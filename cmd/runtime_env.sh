#!/bin/bash
# fnOS 的 TRIM_APPDEST 可能是应用根目录，也可能直接指向安装卷。
APP_NAME="${TRIM_APPNAME:-dsh}"
APP_DIR="${TRIM_APPDEST:-/var/apps/$APP_NAME}"
if [ -n "${TRIM_PKGVAR:-}" ]; then
    DATA_DIR="$TRIM_PKGVAR"
elif [[ "$APP_DIR" == /vol*/@appcenter/* ]]; then
    DATA_DIR="${APP_DIR%%/@appcenter/*}/@appdata/$APP_NAME"
else
    DATA_DIR="$APP_DIR/var"
fi

dsh_setup_node() {
    NODE_BIN="${FNOS_NODEJS_V26_BIN:-/var/apps/nodejs_v26/target/bin/node}"
    NODE_BIN_DIR="$(dirname "$NODE_BIN")"
    local lib="$(dirname "$NODE_BIN_DIR")/lib"
    export PATH="$NODE_BIN_DIR:$PATH"
    export LD_LIBRARY_PATH="$lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    if [ ! -x "$NODE_BIN" ] || ! "$NODE_BIN" -e '
        const [major, minor, patch] = process.versions.node.split(".").map(Number);
        const valid = major === 26 && (minor > 13 || (minor === 13 && patch >= 1));
        process.exit(valid && process.arch === "x64" ? 0 : 1);
    '; then
        echo '请在 fnOS 安装或更新 nodejs_v26（x64，最低 26.13.1）' >&2
        return 1
    fi
    export NODE_BIN
}

dsh_payload() {
    local script="$(dirname "${BASH_SOURCE[0]}")/payload.py"
    if [ "$(id -u)" = 0 ]; then
        runuser -u "$APP_NAME" -- env TRIM_APPDEST="$APP_DIR" TRIM_PKGVAR="$DATA_DIR" \
            NODE_BIN="$NODE_BIN" LD_LIBRARY_PATH="$LD_LIBRARY_PATH" PATH="$PATH" python3 "$script" "$@"
    else
        TRIM_APPDEST="$APP_DIR" TRIM_PKGVAR="$DATA_DIR" python3 "$script" "$@"
    fi
}
