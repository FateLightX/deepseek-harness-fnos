# dsh-fnos 测试日志

## 1.0.8 (2027-01-01)

> 修复网关 POST RPC 复用已关闭 Keep-Alive 连接导致的偶发 502，递增 FPK 版本确保覆盖升级。

### 本机验证

| 检查项 | 结果 |
|--------|------|
| 网关回归 | ✅ 真实 Node 26 默认 Keep-Alive 空闲关闭后 POST `/api/session/prompt` 返回 200；SSE、管理员校验、停机回退回归通过 |
| 运行包测试 | ✅ `scripts/test_payload.py` 9 项通过 |
| 前端构建 | ✅ 控制台 Vite 构建通过 |
| 静态检查 | ✅ Python 编译、Node 语法和 shell 语法检查通过 |

## 1.0.7 (2026-12-30)

> 本地网关修复重发布，FPK 版本从 1.0.6 递增到 1.0.7，避免 fnOS 跳过同版本包。

### 本机验证

| 检查项 | 结果 |
|--------|------|
| 网关回归 | ✅ SSE 首条事件、空闲后续事件、下游断开释放、管理员 403、停机控制台回退均通过 |
| 运行包测试 | ✅ `scripts/test_payload.py` 9 项通过 |
| 前端构建 | ✅ Vite 控制台构建通过 |
| FPK 打包 | ✅ `dsh-1.0.7-iframe-x86.fpk` 已生成并通过 SHA-256 校验 |

> 记录开发/测试迭代的历史更新详情。正式功能点聚合见 `CHANGELOG.md`。

## 0.3.0-rc.4.1 (2026-12-21)

> 上游 `@deepseek-ai/dsh` 仍为 `0.3.0-rc.4`；本地修复重发布（构建段 +1）。包含 `/app/dsh` 白屏修复、代理/面板性能安全加固与仅 x86 打包。

### 本机验证

| 检查项 | 结果 |
|--------|------|
| `<base>` 修复 | ✅ `_rewrite_html()` 将上游 `<base href="./">` 替换为 `<base href="/app/dsh/">`，不再保留裸斜杠相对解析 |
| fetch/XHR 垫片 | ✅ `/plugins/` 与 `/api/` 绝对根路径均补 `/app/dsh` 前缀 |
| 网关回归 | ✅ 本地 Unix socket 模拟 `/app/dsh`：HTML 200、`<base href="/app/dsh/">`、`/app/dsh/assets/...` / `/app/dsh/plugins/...` / `/app/dsh/api/...` 均 200，错误根路径 `/app/...` 404 |
| 脚本静态检查 | ✅ `bash -n scripts/prepare-node-runtime.sh scripts/build-x86-offline.sh`、`actionlint build-fpk.yml build-dashboard-app.yml`、`git diff --check` 全部通过 |
| 打包入口 | ✅ ARM workflow / 脚本 / 文档已删除；`build-fpk.yml` 固定 x86，`prepare-node-runtime.sh` 仅接受 x86 |
| Release Actions | ✅ run `50707097259`（提交 `7516591`）success，自动上传 3 个资产到 `v0.3.0-rc.4.1` |
| 打包产物 | ✅ `dsh-0.3.0-rc.4.1-x86.fpk` / `dsh-0.3.0-rc.4.1-iframe-x86.fpk`，约 244 MB/个 |
| 包内版本 | ✅ manifest `version=0.3.0-rc.4.1`、`platform=x86`；`@deepseek-ai/dsh` 仍为 `0.3.0-rc.4` |
| 包内修复 | ✅ `cmd/proxy.py` 含 `<base>` 固定与 `/api/` 垫片；`cmd/dashboard.js` 含跨站围栏；Node x86_64 ELF、`libatomic.so.1` 与 5 个补丁均在 |

### Release 资产校验（v0.3.0-rc.4.1）

| 资产 | SHA-256 | 校验 |
|---|---|---|
| `dsh-0.3.0-rc.4.1-iframe-x86.fpk` | `c3b2c1089ef7b86dc7db8c37588544b2c07414d8c4fcdb5fdcd3cc74f323cdbf` | ✅ 与 GitHub digest 一致 |
| `dsh-0.3.0-rc.4.1-x86.fpk` | `6757ec7d893b22b5be38717d5ded15e57f62f2e7a93e9bd51a70820e8551a10b` | ✅ 与 GitHub digest 一致 |
| `dsh-dashboard-v1.0.2.fpk` | `7944c40cdb2e411309b1e80acd08a16681ac1425f9366d746fccc5096740068e` | ✅ 与 GitHub digest 一致 |

## 0.3.0-rc.4 (2026-12-18)

> 升级上游 `@deepseek-ai/dsh@0.3.0-rc.4`（Bash 工具 `description` 可选兼容）；保留 CUA 默认启用与 `0.3.0-rc.2.1` 安全加固。本机完成依赖、补丁与 web smoke，GitHub Actions 双架构构建成功并发布；本地 `release-0.3.0-rc.3` 说明目录已删除。

### 本机包级 smoke

| 检查项 | 结果 |
|--------|------|
| npm 包版本 | ✅ `@deepseek-ai/dsh@0.3.0-rc.4`，`engines.node = ^24.22.3 || >=26.13.1` |
| Bash 子包 | ✅ `@deepseek-ai/dsh-tool-bash@0.3.0-rc.4` |
| 依赖重点 | ✅ CUA 使用 `dsh-cua-mcp@0.3.0-rc.4`；无 `dsh-cua-bundle`；Cordis `~4.2.1` |
| runtime compat | ✅ Authentication Provider / attachment / wildcard bind 三个锚点全部命中 |
| Settings | ✅ `SettingsDescribeMirror` 命中，脚本写 native 标记 |
| polyfill | ✅ `dsh-web-frontend/dist/index.html` 注入成功 |
| dsh web smoke | ✅ Node.js 26.15.0 + 临时 `DSH_HOME`，根页面无 Cookie 返回 200，信任围栏内探测 API 返回 404 |
| 版本命令 | ✅ `dsh/lib/bin.js --version` → `0.3.0-rc.4` |

### GitHub Actions 双架构构建与 Release

| 架构 | Run | 结果 | Release 资产 |
|---|---|---|---|
| x86 | `50102186147` | ✅ success | `dsh-0.3.0-rc.4-x86.fpk` / `dsh-0.3.0-rc.4-iframe-x86.fpk` |
| ARM | `50102190177` | ✅ success | `dsh-0.3.0-rc.4-arm.fpk` / `dsh-0.3.0-rc.4-iframe-arm.fpk` |

构建提交 `ab365c4`。Release `v0.3.0-rc.4` 另含 `dsh-dashboard-v1.0.2.fpk`，不是 draft / prerelease，且为 latest。

### 发布资产校验

| 资产 | SHA-256 | 校验 |
|---|---|---|
| `dsh-0.3.0-rc.4-arm.fpk` | `14db4e9e571ae9aa39d644c12d7152dc8071f701538ff431dc602344bf469547` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.4-iframe-arm.fpk` | `332aca8f337486b071bddc2f847b92f153afcdf6fff5552f04a657bb197bbb28` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.4-iframe-x86.fpk` | `29ddd6f842c97fddcb2eeea2e62cf484e5d944881c5ef3b14df7fb865472777e` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.4-x86.fpk` | `64aa09bab0dd608511c4827ad2f99b52f4765b6f4dd4f635f821203303a1deb6` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-dashboard-v1.0.2.fpk` | `986fc6d0abcec9ac8cf15207a10579895a2cb91f8eada031006889b60d2a5ce2` | ✅ 下载后与 GitHub digest 一致 |

四个主 fpk 均可正常解出 `app.tgz`，manifest 按架构为 `platform=arm` / `x86`、`install_dep_apps=bunjs`；dsh 与 `dsh-tool-bash` 均为 `0.3.0-rc.4`，Node runtime 分别为 ARM aarch64 / x86-64 ELF，Sharp 原生模块架构一致，`libatomic.so.1` 存在，5 个补丁标记均为 1；CUA 平台门控、管理面板 Origin/JSON 围栏、网关 chunked、hot-apply 归档校验均进入产物。

> NAS `10.0.0.5` 当前运行 `fpkVersion=0.3.0-rc.3` / `dshPkgVersion=0.3.0-rc.3`，health OK；无免密 SSH，尚未执行 rc.4 真机覆盖安装。

## 0.3.0-rc.3 (2026-12-16)

> 升级上游 `@deepseek-ai/dsh@0.3.0-rc.3`，CUA 默认启用；继承 `0.3.0-rc.2.1` 全部本地安全加固。本机完成依赖、补丁与 web smoke，GitHub Actions 双架构构建成功并发布。

### 本机包级 smoke

| 检查项 | 结果 |
|--------|------|
| npm 包版本 | ✅ `@deepseek-ai/dsh@0.3.0-rc.3`，`engines.node = ^24.22.3 || >=26.13.1` |
| 依赖重点 | ✅ CUA 使用 `dsh-cua-mcp@0.3.0-rc.3`；无 `dsh-cua-bundle`；Cordis `~4.2.1` |
| runtime compat | ✅ Authentication Provider / attachment / wildcard bind 三个锚点全部命中 |
| Settings | ✅ `SettingsDescribeMirror` 命中，脚本写 native 标记 |
| CUA 平台门控 | ✅ `cua.patch.yml` 在非 darwin/win32 上禁用 CUA UI、macOS 与 Windows provider |
| polyfill | ✅ `dsh-web-frontend/dist/index.html` 注入成功 |
| dsh web smoke | ✅ Node.js 26.15.0 + 临时 `DSH_HOME`，根页面无 Cookie 返回 200，信任围栏内探测 API 返回 404 |
| 版本命令 | ✅ `dsh/lib/bin.js --version` → `0.3.0-rc.3` |

### GitHub Actions 双架构构建与 Release

| 架构 | Run | 结果 | Release 资产 |
|---|---|---|---|
| x86 | `49768676490` | ✅ success | `dsh-0.3.0-rc.3-x86.fpk` / `dsh-0.3.0-rc.3-iframe-x86.fpk` |
| ARM | `49768678112` | ✅ success | `dsh-0.3.0-rc.3-arm.fpk` / `dsh-0.3.0-rc.3-iframe-arm.fpk` |

构建提交 `832a6c4`。Release `v0.3.0-rc.3` 另含 `dsh-dashboard-v1.0.2.fpk`，不是 draft / prerelease，且为 latest。

### 发布资产校验

| 资产 | SHA-256 | 校验 |
|---|---|---|
| `dsh-0.3.0-rc.3-arm.fpk` | `978ebed5b6656d66a4286fd55a3368f6dc612f3be448dca5d14d3a85ef792d16` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.3-iframe-arm.fpk` | `54364eebdc18fe2ea88ff25e451f96bf4e04ec1c8bf17cae76a7637743df0cd3` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.3-iframe-x86.fpk` | `818eae3a92613a09034bd83797602ed60f3df62fb31986f7da34bcf45ef3de12` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.3-x86.fpk` | `93b30a2f7b1e69473ddb5c31d38054875d166bb0965135d88c6f734a58d88c3e` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-dashboard-v1.0.2.fpk` | `e58e08a72f29fe9c565ea9cb57b76b3266e8c80020ef6f46384f4620445ba445` | ✅ 下载后与 GitHub digest 一致 |

四个主 fpk 均可正常解出 `app.tgz`，manifest 按架构为 `platform=arm` / `x86`、`install_dep_apps=bunjs`；dsh 均为 `0.3.0-rc.3`，Node runtime 分别为 ARM aarch64 / x86-64 ELF，`libatomic.so.1` 均存在，5 个补丁标记均为 1。`cua.patch.yml` 平台门控存在；管理面板 Origin/JSON 围栏、网关 chunked、hot-apply 归档校验等安全修复均进入产物。

> NAS `10.0.0.5` 当前运行 `fpkVersion=0.3.0-rc.2.1` / `dshPkgVersion=0.3.0-rc.2`，health OK；无免密 SSH，尚未执行 rc.3 真机覆盖安装。

## 0.3.0-rc.2 (2026-12-14)

> 升级上游 `@deepseek-ai/dsh@0.3.0-rc.2`。本机完成依赖安装、运行时补丁与包内产物核验；GitHub Actions 双架构构建成功并发布到 Release。

### 本机包级 smoke

| 检查项 | 结果 |
|--------|------|
| npm 包版本 | ✅ `@deepseek-ai/dsh@0.3.0-rc.2`，`engines.node = ^24.22.3 || >=26.13.1` |
| 依赖重点 | ✅ `dsh-cua-bundle` 已移除，`dsh-cua-mcp@0.3.0-rc.2` 就位 |
| runtime compat | ✅ Authentication Provider / attachment / wildcard bind 三个锚点全部命中 |
| Settings | ✅ `SettingsDescribeMirror` 命中，脚本写 native 标记 |
| polyfill | ✅ `dsh-web-frontend/dist/index.html` 注入成功 |
| 版本命令 | ✅ `node app/server/node_modules/@deepseek-ai/dsh/lib/bin.js --version` → `0.3.0-rc.2` |

### GitHub Actions 双架构构建与 Release

| 架构 | Run | 结果 | Release 资产 |
|---|---|---|---|
| x86 | `49305642612` | ✅ success | `dsh-0.3.0-rc.2-x86.fpk` / `dsh-0.3.0-rc.2-iframe-x86.fpk` |
| ARM | `49305647779` | ✅ success | `dsh-0.3.0-rc.2-arm.fpk` / `dsh-0.3.0-rc.2-iframe-arm.fpk` |

构建提交 `7f27251`。Release `v0.3.0-rc.2` 另含 `dsh-dashboard-v1.0.2.fpk`，不是 draft / prerelease。

### 发布资产校验

| 资产 | SHA-256 | 校验 |
|---|---|---|
| `dsh-0.3.0-rc.2-arm.fpk` | `7ab7004cb1d13673e96892f527405a6dc758fe37283961ca42660028b2d7f560` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.2-iframe-arm.fpk` | `aa3bccf83120268ebe38b37af29e87fa77174a132957ce0ce2449fc1a697c9ef` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.2-iframe-x86.fpk` | `0f01616f44024242c7399199e0cb81538b1dc77eb9bc57c8a62ce90e789dbcc1` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-0.3.0-rc.2-x86.fpk` | `d746ec90543ee6a2dc718d1ebcbe2996c0af7b152bee7a7d09e73cc84284df61` | ✅ 下载后与 GitHub digest 一致 |
| `dsh-dashboard-v1.0.2.fpk` | `02b6481bde662721a87548ac2c3a3eb02b96e691e04c207116c1db0646de4e32` | ✅ 下载后与 GitHub digest 一致 |

四个主 fpk 均可正常解出 `app.tgz`；包内 manifest 分别为 `platform=arm` / `x86`，dsh 版本均为 `0.3.0-rc.2`，Node runtime 分别为 ARM aarch64 / x86-64 ELF，关键补丁标记均为 1。

> NAS `10.0.0.5` 当前无免密 SSH，尚未执行 rc.2 覆盖安装；设备仍为已运行的 `0.3.0-rc.1`。

## 0.3.0-rc.1 (2026-12-12)

> 上游 0.3 首个 RC 适配。重点验证 Node.js 26.15.0 内置运行时和新版 Authentication Provider 补丁。

### 本机包级 smoke

| 检查项 | 结果 |
|--------|------|
| npm 包版本 | ✅ `@deepseek-ai/dsh@0.3.0-rc.1`，`engines.node = ^24.22.3 || >=26.13.1` |
| fnOS 依赖 | ✅ `install_dep_apps = bunjs`；不再依赖 `nodejs_v24` |
| 默认工作区迁移 | ✅ 旧 registry 缺少 `defaultWorkspaceId` 时，启动自动补齐首个有效工作区 |
| runtime compat | ✅ Authentication Provider / attachment / wildcard bind 三个锚点全部命中 |
| dsh web 启动 | ✅ Node.js 26.15 + 临时 `DSH_HOME`，监听 `127.0.0.1:28080`，无启动异常 |
| 无 Cookie 根页面 | ✅ `GET /` 返回 200（旧版会 401） |
| 信任围栏内 API | ✅ `POST /api/__compat_probe` 返回 404，而不是 401，说明已进入路由层 |
| WebSocket 认证 | ✅ 可信 Host/Origin 下 `/api/remote.mux` 返回 101；伪造 Origin 返回 403 |
| `cmd/main` 生命周期 | ✅ 模拟 fnOS 目录布局启动：Node 26 runtime、corepack 0.36.0 同步、runtime compat 幂等，dsh / 面板 / proxy socket 全部就绪，`stop` 后无监听残留 |
| 面板平台过滤 | ✅ `DSH_PLATFORM=linux` 下拒绝安装 `@deepseek-ai/dsh-cua-bundle`（platforms: darwin / win32），插件列表也不再展示 |
| 内置 Node.js 资产 | ✅ v26.15.0 x64 运行时，npm 11.21.3；Node 26 已移除内置 corepack，由 `corepack@0.36.0` 依赖同步到 runtime；同时内置 Debian `libatomic.so.1`，无 symlink |

### GitHub Actions 双架构构建

| 架构 | Run | 结果 | Artifact |
|---|---|---|---|
| x86 | `48997587206` | ✅ success（1m53s） | `dsh-fpk-x86-17bbac9`，约 546 MB |
| ARM | `48997582969` | ✅ success（2m55s） | `dsh-fpk-arm-17bbac9`，约 573 MB |

> 构建提交 `17bbac94dddf8a09919324591433a32a2fd0d49f`。两个 run 均完成 Node 26.15.0 runtime、corepack sync、runtime compat、polyfill、settings、fnpack url/iframe 打包与 Artifact 上传；未创建 Release。
> 待 fnOS 真机安装验证。

### libatomic 真机修复（2026-12-13）

fnOS `10.0.0.5` 首次启动发现 Node 26 官方二进制依赖 `libatomic.so.1`，但系统未安装 `libatomic1`。修复后验证：

| 检查项 | 结果 |
|---|---|
| 内置库 | ✅ `runtime/lib/libatomic.so.1`（Debian bookworm amd64） |
| Node 动态链接 | ✅ `ldd` 显示 `libatomic.so.1 => runtime/lib/libatomic.so.1`，无 `not found` |
| 运行时版本 | ✅ Node `v26.15.0` / npm `11.21.3` / corepack `0.36.0` |
| dsh 服务 | ✅ pid `2314521`，`health=OK`，监听 `28000` |
| 管理面板 | ✅ pid `2314576`，监听 `28001` |
| HTTP | ✅ `http://10.0.0.5:28000/` 与 `:28001/` 均返回 200 |
| Chromium 清理 | ✅ 旧 DSH Playwright Chromium 进程已终止 |

### libatomic 修复后 CI

| 架构 | Run | 结果 | Artifact |
|---|---|---|---|
| x86 | `49002445579` | ✅ success（1m58s） | `dsh-fpk-x86-f013537`，约 549 MB |
| ARM | `49002453543` | ✅ success（3m19s） | `dsh-fpk-arm-f013537`，约 547 MB |

### 移除 nodejs_v24 依赖

- `manifest` 已改为 `install_dep_apps = bunjs`
- `cmd/main`、安装、升级、401 热修和 dashboard 均不再探测 `/var/apps/nodejs_v24`
- 当前 NAS manifest 已同步更新，重启后仍使用内置 Node `v26.15.0`

| 架构 | Run | 结果 | Artifact |
|---|---|---|---|
| x86 | `49006153965` | ✅ success（2m8s） | `dsh-fpk-x86-3d02a99`，约 549 MB |
| ARM | `49006155785` | ✅ success（2m53s） | `dsh-fpk-arm-3d02a99`，约 547 MB |

### 默认工作区迁移与最终双架构构建

| 检查项 | 结果 |
|---|---|
| 旧 registry 迁移 | ✅ 缺少 `global.defaultWorkspaceId` 时，从 `workspaceIds` 中选择首个有效记录并原子写入 |
| 迁移幂等 | ✅ 第二次启动输出 `workspace default: already set`，不再改写 registry |
| NAS 当前默认工作区 | ✅ `e416e846-416b-444e-8f4e-ca9e7271a734` / `DS Bot` / `/vol1/@appshare/dsh/dsh_home/bot/workspace` |
| 服务状态 | ✅ dsh `28000`、面板 `28001` 均返回 200，面板 `health: OK` |
| 浏览器强制刷新 | ✅ 直接打开 NAS dsh 后加载 `DS Bot`；DOM 中不存在“无法创建默认工作区”或“选择工作区”报错文本 |
| 整包覆盖安装 | ✅ x86 Artifact SHA-256 `36041ce79dee044113491d388f29ec27cac4746b2d1b78c252b18bc7b966f175`；iframe fpk SHA-256 `dca8a2fea79dc4180c4b033e46a08aaad42cfb8253264107afabe0da358f07bf`；`hot-apply: success`，默认工作区保留 |
| 运行时依赖 | ✅ manifest 仅声明 `bunjs`，构建日志确认 `nodejs_v24` 检查通过，内置 Node.js `v26.15.0` / npm `11.21.3` |

| 架构 | Run | 结果 | Artifact |
|---|---|---|---|
| x86 | `49081946368` | ✅ success（1m50s） | `dsh-fpk-x86-b8f9a9e`，约 549 MB；SHA-256 `36041ce79dee044113491d388f29ec27cac4746b2d1b78c252b18bc7b966f175` |
| ARM | `49081947126` | ✅ success（3m22s） | `dsh-fpk-arm-b8f9a9e`，约 547 MB；SHA-256 `d085c3094e37e8a903d133b15cb1d22bfc06ccc315cb88948c275fe21e88eaee` |

> 构建提交 `b8f9a9ef4cc37c7123a27d6a291193cf8c556c8e`。两个 run 均成功生成 url / iframe 两版 fpk 并上传 Artifact；未自动创建 Release。

---

## 0.1.5-rc.2 (2026-09-13)

> 升级上游 `@deepseek-ai/dsh` 到 0.1.5-rc.2（npm `next`，rc.1→rc.2 小幅体验优化）。本版起 fpk 内置 28001 管理面板 + install_dep_apps 恢复 + 补丁 node 兜底（三者为首次进入发布包）。

### 测试报告

**安装方式**：NAS 101 手动构建（`build-x86-offline.sh`，fnpack 1.2.1 PATH 前置），交付 `X:pk\dsh`；CI 双架构同步构建（run 34773759999/34773766008，**manifest 必需字段硬校验首次生效**：`install_dep_apps = nodejs_v24:bunjs` ✓ `patched: 1` ✓）

**验证项**：

| 检查项 | 结果 |
|--------|------|
| manifest | ✅ version=0.1.5-rc.2 + install_dep_apps 声明在包内 |
| 管理面板 | ✅ `dashboard started :0.0.0.0:28001`，`/api/status`（dsh web 健康/pid/时长）、`/api/plugins`（正确列出 @liustack/modlens 启用态 + 核心 bundles）、`/api/logs` 三通道 tail、`/api/version`（上游 npm latest + Gitee Release 探测）全部正常 |
| 面板信任围栏 | ✅ 本机/LAN 200，伪造 Host 403 |
| 面板重启联动 | ✅ main stop() 不杀面板；面板"重启 dsh"经 main restart |
| 升级链路 | ✅ rc.1 升级 rc.2 覆盖安装，dsh_home 数据保留，面板 pid 文件独立 |
| 卸载清理 | ✅ uninstall_callback 显式停面板（stop 不杀，卸载时必须杀） |

**过程坑（已修复入库）**：
1. Windows checkout 的 CRLF 使 scp 过去的 cmd/main 在 NAS 报 `$'': command not found`——部署脚本需 `sed -i 's/$//'`（正式 fpk 内的 cmd/main 由 NAS git 构建产出，无此问题）
2. dashboard.js 用 http.get 请求 https URL 静默失败 → 改 https 模块（69e727d）
3. NAS 构建目录「删 lock 后下次 pull 必冲突」→ 脚本改 fetch+reset --hard（4faf9ab）
4. fnpack 1.2.4 拒预发布版本号 → 1.2.1 PATH 前置（已固化进脚本）

---

## 0.1.5-rc.1 (2026-09-10)

> 升级上游 `@deepseek-ai/dsh` 到 0.1.5-rc.1（npm `latest`，跨 0.1.3/0.1.4 汇总 rc）。CI 双架构在线打包（x86 106MB / ARM 99MB artifacts），fpk 版本跟随上游。

### 测试报告

**安装方式**：fnOS App Center 手动安装 `dsh-0.1.5-rc.1-iframe-x86.fpk`（NAS 192.168.31.101，x86_64）。ARM 版用户装机未做自动化测试（与 x86 同构打包流程）。

**验证项**：

| 检查项 | 结果 |
|--------|------|
| manifest 版本 | ✅ 0.1.5-rc.1 |
| 服务启动 | ✅ `dsh web started 0.0.0.0:28000`，app.log health OK 无错误 |
| trusted-host 参数 | ✅ LAN IP + docker 网段 + fnos.net + techysy.fnos.net + dsh.techysy.fnos.net + techysy.5ddd.com（自定义域名随 trusted_hosts.conf 生效） |
| HTTP 访问 | ✅ 127.0.0.1 / 192.168.31.101 均 200 |
| settings host-mode 补丁 | ✅ client.js 标记命中（CI `patched: 1` + 装机复核） |
| browser-auth 放行补丁（401 修复延续） | ✅ isAuthenticated 早返回标记命中，桌面裸开不 401 |
| crypto polyfill | ✅ 首页 HTML 含 randomUUID |
| proxy.py 网关 | ✅ app.sock → 28000 运行中，web url 落盘 dsh-web-url.txt |
| ARM 包冗余 | ✅ CI 日志 `removed node_modules-arm64.tar.gz`，fpk 50M（上一版 48M 同级） |
| 会话 V2→V3 迁移 | ✅ 上游自动迁移保留原文件（首次打开旧会话时触发） |

**补丁核对（升级前逐项 grep 0.1.5-rc.1 包内容）**：
- settings memory→host：`ctx.remote.$host.isLoopback ? "host" : "memory"` 原样保留 → 正则补丁命中
- privileged-fence：上游保持原生修复，patch 自动跳过
- 桌面 401 放行：`isAuthenticated` old4 模式逐字节精确命中
- `--trusted-host` variadic / `ALL_INTERFACES_HOST` / CLI 拒绝 0.0.0.0：均不变
- crypto polyfill：前端 randomUUID 仍零引用，注入保留无害

**注意**：Detail 面板已移除（改为 Sidebar 多标签）；破坏性变更（SessionHandle/默认工具调整）仅影响插件/SDK 开发者。

---

## 0.1.2-rc.1 (2026-09-06)

> 升级上游 `@deepseek-ai/dsh` 到 0.1.2-rc.1（npm `latest`），首次走 GitHub Actions 在线打包（x86 44s，对比 NAS npm install 10min+）。fpk 版本跟随上游，桌面 401 修复以运行时补丁覆盖（不抬版本号）。

### 测试报告

**安装方式**：fnOS App Center 手动安装 `dsh-0.1.2-rc.1-iframe-x86.fpk`（Actions artifact `dsh-fpk-x86-99db3a7`，run 33984388938）

**验证项**：

| 检查项 | 结果 |
|--------|------|
| CI 构建补丁 | ✅ polyfill 注入 + settings memory→host `patched: 1`（settings-models 无此模式跳过，符合 0.1.2 上游结构） |
| 服务启动 | ✅ 桌面入口打开正常（browser-auth 放行 patch 生效，不再 401） |
| 本机/LAN 访问 | ✅ 信任围栏内放行（`--trusted-host` + 上游原生 `resolveLanTrust`） |
| 工具卡片 | ✅ claw-fry-cards 端到端测试卡渲染正常（`🔧1`），卡片 schema 校验通过 |
| 回答 footer 统计 | ✅ 回答末尾显示 token 用量与耗时，可展开详情（0.1.2 新特性，上游原文措辞） |
| 过程内容折叠 | ✅ 0.1.2 默认行为：回答完成后折叠过程内容（工具调用/思考），点击可展开 |
| FN Connect | ✅ 外网域名访问正常（用户实测） |
| nodejs_v24 兼容 | ✅ 上游 0.1.2 修复了 Node 24.0–24.11.1 启动失败问题，本版本启动正常 |

**过程记录**：
- 初版 rc.1（run 33979436501）发现桌面打开 401 —— 上游 0.1.2 新增浏览器 token 鉴权（launch token → 30 天 authority cookie）与静态桌面入口冲突 → cmd/main 运行时 patch `isAuthenticated()` 放行（信任面 = Host/Origin 围栏 + `--trusted-host`），同版本重打包
- 版本号策略确立：fpk 版本跟随上游发行版，本地修复不抬版（见 docs/packaging-fpk.md §1）
- 补丁核对结论：privileged-fence / crypto polyfill 在 0.1.2 上游已原生修复或不再需要（详见 docs/upstream-sync-checklist.md）

---

## 0.1.1-rc.2 (2026-08-22)

> 升级上游 `@deepseek-ai/dsh` 到 0.1.1-rc.2。回归历史 `npm install` 打包方式（自包含 node_modules，无 symlink）。

### 测试报告

**安装方式**：fnOS App Center 手动安装 `dsh-0.1.1-rc.2-iframe-x86.fpk`

**验证项**：

| 检查项 | 结果 |
|--------|------|
| 服务启动 | ✅ `dsh web started 0.0.0.0:28000`，health OK |
| HTTP 访问 | ✅ `http://127.0.0.1:28000/` → 200 |
| offline 包识别 | ✅ `offline dsh package OK: .../node_modules/@deepseek-ai/dsh/lib/bin.js`（免联网） |
| 0.0.0.0 绑定 | ✅ cordis.patch.yml 覆盖 webserver host |
| trusted-host | ✅ LAN IP + fnos.net + `techysy.fnos.net` + `dsh.techysy.fnos.net` |
| 数据迁移 | ✅ 3 工作空间（test 14 / fnOS App 7 / hermes 3 会话） |
| crypto polyfill | ✅ 服务端 index.html 含 |
| settings memory→host 补丁 | ✅ client.js 含 |
| node_modules 自包含 | ✅ `@deepseek-ai/dsh` 为实体目录（非 symlink） |

### 关键回归：打包方式

**问题**：v0.1.1-rc.2 曾误用 pnpm workspace 源码构建，node_modules 全是 symlink，导致：
1. fnpack 打包 `copy_file_range: is a directory` 报错
2. 安装后依赖链断裂（js-yaml 找不到、bin.js 找不到、dsh not found）

**回归方案**：改用历史 `npm install @deepseek-ai/dsh@0.1.1-rc.2` 方式
- `app/server/package.json` 只声明 `{"dependencies": {"@deepseek-ai/dsh": "0.1.1-rc.2"}}`
- `npm install` 生成**扁平自包含 node_modules**（283M，fpk 压缩后 48M）
- 无 symlink，打包/安装无需任何特殊处理
- node-pty 等原生模块走 prebuild（`prebuilds/linux-x64/pty.node`），无 glibc 编译问题

**补丁**（对 npm 安装后的 node_modules）：
- `scripts/inject_crypto_polyfill.py` → 注入 index.html（crypto.randomUUID）
- `cmd/patch_settings_memory.py` → client.js `memory→host`（非 loopback 配置可读）
- 0.0.0.0 绑定 → cmd/main 写 cordis.patch.yml 覆盖（不依赖源码补丁）

### 关键坑记录

1. **npm install 在 NAS 上慢**：dsh 依赖树大，解析要 10+ 分钟。需 `NODE_OPTIONS=--max-old-space-size=4096`（默认 1024 会 OOM）。
2. **install_callback 的 patch 目标路径**：fnOS 安装时 APP_DIR 指向 `/vol4/appcenter-downloads/...-tpk`（临时解压目录），patch_settings_memory.py 找不到 node_modules → 打印 `target root not found`。但补丁已打进 fpk（server 里已补好），安装后无需再打，该 warning 无害。
3. **fpk 大小**：npm 方式 48M vs 错误 pnpm 方式 394M。历史 0.1.0-rc.7 也是 ~53M，印证 npm 方式正确。
4. **.bin symlink**：npm 布局下 `node_modules/.bin/` 有命令 symlink，fnpack 打包前需移除（指向文件，但保险起见 unlink）。

### 补丁脚本（幂等，随 fpk 携带）
- `scripts/inject_crypto_polyfill.py`：注入 crypto.randomUUID polyfill 到 `dsh-web-frontend/dist/index.html`
- `cmd/patch_settings_memory.py`：`connection.isLoopback ? "host" : "memory"` → `"host"`（dsh-client-ui-settings）

---

## 历史条目

## 0.0.15 (2026-08-14)
- **数据保护：卸载不再删除工作空间**：移除 uninstall_callback 对 `dsh_home` 的 `rm -rf`
- dsh_home 含工作空间（profiles/storages）、API Key（.env）、代理（proxy.conf）等用户数据，卸载/升级后全部保留
- 卸载只清理运行时日志/pid

## 0.0.14 (2026-08-14)
- **fnOS 应用设置页加网络代理入口**：应用中心 → dsh 应用设置可修改代理（写 `DSH_HOME/proxy.conf`）
- **更新逻辑**：设置页填写代理才更新 proxy.conf；**留空保留当前值**（不置空）
- 改后需重启 dsh 应用生效（fnOS 设置保存不自动重启）

## 0.0.13 (2026-08-14)
- **安装向导可填网络代理**：wizard 加"网络代理（可选）"输入项，填了会写入 `DSH_HOME/proxy.conf`，dsh 网络请求（git/npm/API）走该代理
- **默认不走代理**：proxy.conf 不存在时不设置代理，仅用户配置时才走代理
- 需代理时也可手动编辑 `/vol4/@appdata/dsh/dsh_home/proxy.conf`（`PROXY=http://127.0.0.1:7890`）
