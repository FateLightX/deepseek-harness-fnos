# dsh 自托管 Node.js 26

> dsh 使用 fpk 内置的官方 Node.js 26.15.0；不再依赖 fnOS `nodejs_v24`，manifest 只保留 `bunjs`。

---

## 1. 背景

上游 `@deepseek-ai/dsh@0.3.0-rc.3` 要求 Node.js `^24.22.3 || >=26.13.1`。fnOS 自带的 `nodejs_v24` 当前为 24.15.0，不满足要求。

本应用因此完整内置：

- 官方 Node.js `26.15.0`
- npm `11.21.3` / npx
- `corepack@0.36.0`
- Debian `libatomic.so.1`

`manifest` 不再声明 `nodejs_v24`，只声明：

```ini
install_dep_apps = bunjs
```

---

## 2. 内置运行时

```text
/var/apps/dsh/target/server/runtime/
├── bin/node
├── bin/npm
├── bin/npx
├── bin/corepack
├── lib/libatomic.so.1
├── lib/node_modules/npm
└── lib/node_modules/corepack
```

脚本 `scripts/prepare-node-runtime.sh` 负责下载并校验 Node 26 与 libatomic；`cmd/sync_corepack_runtime.sh` 负责同步 corepack 并重建 npm / npx / corepack wrapper。

`cmd/main` 启动时自动：

```bash
export PATH="/var/apps/dsh/target/server/runtime/bin:$PATH"
export LD_LIBRARY_PATH="/var/apps/dsh/target/server/runtime/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
```

Agent 子进程会继承这组环境变量。

---

## 3. dsh 启动

```bash
HOME="${HOME_DIR}" \
DSH_HOME="${HOME_DIR}" \
nohup "${DSH_BIN}" ${DSH_ARGS:-} web \
  --port "${DSH_PORT}" \
  --no-open \
  --trusted-host ${TRUSTED_HOST_VALUES} \
  >> "${DSH_LOG}" 2>&1 &
```

`DSH_BIN` 优先使用内置 Node 26 + 精确版本的 `@deepseek-ai/dsh/lib/bin.js`，避免宿主机旧版 dsh 抢占。

---

## 4. 在线安装兜底

离线包缺失时，在线 `npm install` 也只使用内置 runtime：

```bash
NODE_DIR="${APP_DIR}/target/server/runtime/bin"
[ -x "${NODE_DIR}/node" ] || NODE_DIR="${APP_DIR}/server/runtime/bin"
export PATH="${NODE_DIR}:${PATH}"
export LD_LIBRARY_PATH="$(dirname "${NODE_DIR}")/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

export npm_config_jobs=1
export NODE_OPTIONS="--max-old-space-size=512"
mkdir -p "${DATA_DIR}/.npm"
export HOME="${DATA_DIR}"

cd "${APP_DIR}/server"
npm install @deepseek-ai/dsh@0.3.0-rc.3
```

如果内置 runtime 缺失，安装会失败，不会悄悄回退到 Node 24。

---

## 5. 数据区持久化

```bash
export COREPACK_HOME="${DSH_HOME}/.corepack"
export npm_config_prefix="${DSH_HOME}/.npm-global"
export npm_config_cache="${DSH_HOME}/.npm"
export HOME="${DSH_HOME}"
```

---

## 6. 验证

```bash
node -v          # v26.15.0
npm -v           # 11.21.3
corepack -v      # 0.36.0
ldd "$(command -v node)" | grep libatomic
```

预期 `libatomic.so.1` 指向 `/var/apps/dsh/target/server/runtime/lib/libatomic.so.1`。

---

## 7. 涉及文件

| 文件 | 说明 |
|------|------|
| `cmd/main` | 选择内置 Node 26、设置 PATH / LD_LIBRARY_PATH |
| `cmd/install_callback` | 在线安装只使用内置 runtime |
| `cmd/upgrade_callback` | 升级在线兜底只使用内置 runtime |
| `scripts/prepare-node-runtime.sh` | 下载并校验 Node 26、libatomic |
| `cmd/sync_corepack_runtime.sh` | 同步 corepack 并重建 wrappers |
| `manifest` | `install_dep_apps = bunjs` |

---

## 8. 常见问题

- **`libatomic.so.1` not found**：确认 runtime/lib 中存在该文件，且启动环境设置了 `LD_LIBRARY_PATH`。
- **`pnpm: command not found`**：确认 corepack 已同步、shims 目录已加入 PATH，并重启 dsh。
- **`bun: command not found`**：确认 fnOS `bunjs` 已安装，且 `/var/apps/bunjs/target/bin/bun` 存在。
