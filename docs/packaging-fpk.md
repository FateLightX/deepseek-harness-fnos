# 📦 fpk 打包指南（dsh）

> DeepSeek Harness for fnOS 的两条打包路径：**GitHub Actions 在线打包**（推荐，无需本地构建机）
> 和 **离线脚本**（NAS / 容器本机构建）。两者产出一致的 fpk（url 版 + iframe 版）。
>
> 相关文档：[arm-build.md](arm-build.md)（ARM 多架构细节）、[upstream-sync-checklist.md](upstream-sync-checklist.md)（同步上游后补丁核对）。

---

## 1. 产物命名与变体

### 版本号策略

**fpk 版本号 = 上游发行版（`@deepseek-ai/dsh`）+ 纯数字本地构建段**。规则三条：

1. **首次打包某上游版本** → `manifest.version` 原样用上游号（如 `0.2.0-rc.2`）
2. **本地修复重发布** → 追加纯数字构建段并递增（`0.2.0-rc.2.1`、`0.2.0-rc.2.2`…），**保证每个发布的 fpk 版本号唯一且严格递增**
3. **上游升级** → 构建段清零，回到新上游号（如 `0.2.0-rc.3`），本地修复再从 `.1` 开始

为什么必须这样（2026-10-01 实测教训）：同版本号重打包会让 fnOS `install-fpk`
**静默跳过**（视为"已安装"，无报错无部署），面板热更新也因版本相同误判"已是最新" ——
用户会拿着旧包以为升了级。严格递增的版本号是升级链路可用的前提。

> **2026-11-13 补充**：静默跳过的边界比此前记录的更宽 —— 不仅同版本号，
> **rc 预发布号之间的递增（`0.2.2-rc.1` → `0.2.2-rc.2`）也会被 fnOS 判"已安装"跳过**
> （日志特征：`Verifying files` → `[Info]Application [dsh] is installed.`，版本不变进程不重启）。
> fnOS 的版本比较对 `-rc` 后缀不是标准 SemVer。面板已加自动检测：标准安装派发后轮询版本，
> 90s 未变化则弹窗引导用户改走「强制覆盖热安装」绕过版本校验。

构建段必须用**纯数字**（`.1`），不要用连字符或字母后缀：SemVer 预发布段中
纯数字标识符按数值比较，`rc.2.1 > rc.2`、`rc.3 > rc.2.1`、`0.2.0 > 0.2.0-rc.*`
全场景排序正确；连字符后缀（如 `rc.2-1`）是字母序标识符，会出现 `rc.2-1 > rc.3` 的错误排序。

- 上游升级 → fpk 版本跟着变（如 0.1.1-rc.2 → 0.1.2-rc.1），构建段清零
- 本地补丁/修复 → 构建段 +1 重发布，变更记入 CHANGELOG 顶部「未发布」段，发版时落为对应版本条目
- Release tag 用 `v` + manifest version（如 `v0.2.0-rc.2.1`）
- 面板「上游版本」对比逻辑兼容构建段：`installed === upstream` 或 `installed` 以
  `upstream + "."` 开头（构建段）均视为已是最新；上游有更新版本时正常提示升级
- README 的 **dsh 徽章**显示上游版本；「当前版本」与 fpk 文件名显示 fpk 版本

每次打包产出两个主变体，并在 Release 资产中包含伴生管理面板应用（`<ver>` 取自 `manifest` 的 `version`）：

| 文件 | 打开方式 | 用途 |
|------|---------|------|
| `dsh-<ver>-<arch>.fpk` | url（新标签页） | 桌面图标 → 浏览器新标签打开 |
| `dsh-<ver>-iframe-<arch>.fpk` | iframe（桌面窗口内） | 桌面窗口内嵌打开（推荐） |
| `dsh-dashboard-v<ver>.fpk` | iframe（桌面窗口微应用） | 伴生独立桌面管理面板窗口应用（`platform = all` 通用包，x86/ARM 共用） |

`<arch>`：`x86`（Actions x86 路径 / 离线脚本）或 `arm`（Actions ARM 路径）。
离线包含 `app/server/node_modules`（npm install 扁平自包含布局，无 symlink），安装免联网。

---

## 2. 在线打包（GitHub Actions，推荐）

**Workflow**：[`.github/workflows/build-fpk.yml`](../.github/workflows/build-fpk.yml)（手动触发 `workflow_dispatch`）

### 触发方式

- **网页**：Actions → Build dsh fpk (在线打包) → Run workflow → 选参数
- **CLI**：

```bash
# x86
gh workflow run build-fpk.yml --ref main -f arch=x86
# ARM (glibc 兼容模式默认开, manylinux_2_28 容器保证旧 glibc 可用)
gh workflow run build-fpk.yml --ref main -f arch=arm
# 临时指定上游 dsh 版本 (留空用 app/server/package.json 声明)
gh workflow run build-fpk.yml -f arch=x86 -f dsh_version=0.1.2-rc.1
```

### 输入参数

| 参数 | 说明 | 默认 |
|------|------|------|
| `arch` | `arm` / `x86`（每次一个架构，两个架构跑两次） | `arm` |
| `dsh_version` | 覆盖 `@deepseek-ai/dsh` 版本；留空用 package.json | 空 |
| `glibc_compat` | ARM 是否用 manylinux_2_28 容器构建（仅 arm 生效） | `true` |

### 流程与产物

1. checkout → npm install（arm 走 manylinux 容器 / x86 runner 原生）
2. **注入本地补丁**（与离线脚本一致，见 §4）
3. 下载 fnpack 1.2.1（飞牛官方，可 `FNPACK_URL` secret 覆盖）
4. 移除 symlink（fnpack 不支持）→ 设置 `manifest.platform` → fnpack build × 2（url/iframe）
5. 上传 artifacts：`dsh-fpk-<arch>-<sha>`（保留 14 天），Step Summary 有产物路径

下载：`gh run download <run-id> -n dsh-fpk-x86-<sha>` 或 Actions 页面。

### 运行时补丁（随 fpk 携带，安装 / 升级 / 启动时幂等执行）

`cmd/patch_runtime_compat.js` 处理 0.3 的 Authentication Provider 放行、附件持久化边界与
webserver wildcard 校验；`cmd/main` 启动时还负责 `cordis.patch.yml`、`--trusted-host`
（LAN IP + fnos.net + trusted_hosts.conf）、Node.js runtime / corepack / bun / npm prefix。
**改 host/信任逻辑只动 cmd/main，无需重新打包；改 node_modules 补丁则必须重新打包。**

---

## 3. 离线脚本（本机构建）

| 脚本 | 平台 | 说明 |
|------|------|------|
| `scripts/build-x86-offline.sh` | x86 NAS（如打包机 101） | clone 本仓库 → 准备 Node.js runtime → npm install → 补丁 → fnpack → 交付到应用中心扫描目录 |
| `scripts/package-arm-offline.sh` + `scripts/build-arm-node-modules.sh` | ARM NAS / x86 交叉 | ARM node_modules 构建与打包（详见 [arm-build.md](arm-build.md)） |

```bash
bash scripts/build-x86-offline.sh              # url + iframe 两个 fpk
```

依赖：curl、xz、ar、fnpack、python3。`scripts/prepare-node-runtime.sh` 自动下载官方 Node.js v26.15.0 与 Debian `libatomic1` 并校验 SHA-256；Node 26 不附带 corepack，`cmd/sync_corepack_runtime.sh` 会从 npm 依赖同步。npm 堆内存已内置 `--max-old-space-size=4096`（依赖树大，默认 1024 会 OOM）。

> ⚠️ **fnpack 版本坑（2026-09-11 踩过）**：NAS 本地的 fnpack 1.2.4 拒绝预发布版本号（`Invalid version "0.1.5-rc.1". Expected format: x.y.z[-r]`），而 CI 用的 1.2.1 接受。rc/alpha 版本 NAS 打包时用 1.2.1：
> ```bash
> curl -sL -o /tmp/fnpack-1.2.1 https://static2.fnnas.com/fnpack/fnpack-1.2.1-linux-amd64
> mkdir -p /tmp/fnpack121 && cp /tmp/fnpack-1.2.1 /tmp/fnpack121/fnpack && chmod +x /tmp/fnpack121/fnpack
> PATH="/tmp/fnpack121:$PATH" bash scripts/build-x86-offline.sh
> ```
> （放 PATH 前部即可，不必覆盖系统 fnpack。离线脚本会删除临时构建目录中的 `package-lock.json` 以使用 NAS 本地 npm 源。）

> ⚠️ **manifest 改动防误删（2026-09-11 踩过）**：`install_dep_apps = nodejs_v24:bunjs` 仍是必需声明。dsh 本身使用包内 Node.js 26.15.0，`nodejs_v24` 保留为 fnOS 生态兼容回退，`bunjs` 提供 `bun`。

> 历史：0.1.1-rc.2 曾误用 pnpm workspace 源码构建，node_modules 全 symlink 导致
> fnpack `copy_file_range` 报错、安装后依赖链断裂（fpk 394M）。**统一回归 npm install
> 扁平布局**（fpk ~48M，`@deepseek-ai/dsh` 为实体目录）。

---

## 4. 本地补丁清单（构建期注入 fpk）

> 同步上游后**必须**逐项核对（详见 [upstream-sync-checklist.md](upstream-sync-checklist.md)），
> npm install 会覆盖 node_modules 冲掉全部补丁。

| # | 补丁 | 脚本 | 0.3.0-rc.1 适用性 |
|---|------|------|------------------|
| 1 | Authentication Provider 放行 → `dsh-host-authentication-token/lib/index.js` | `cmd/patch_runtime_compat.js` | ✅ **必需**；0.3 已移除旧 `isAuthenticated` 锚点 |
| 2 | 附件持久化边界 → `dsh-attachment-local/lib/index.js` | `cmd/patch_runtime_compat.js` | ✅ **必需**（issue #9） |
| 3 | webserver `0.0.0.0` 放行 → `dsh-host-webserver/lib/index.js` | `cmd/patch_runtime_compat.js` | ✅ **必需**；用于 fnOS 局域网直连 |
| 4 | crypto.randomUUID polyfill → `dsh-web-frontend/dist/index.html` | `scripts/inject_crypto_polyfill.py` | ⚠️ 保留无害 |
| 5 | settings memory→host → `dsh-client-ui-settings/lib/client.js` | `cmd/patch_settings_memory.py` | ✅ 上游原生架构标记，脚本硬校验 |

### Actions 与离线脚本的补丁对齐

两条路径的构建步骤必须一致（当前：Node 26 runtime / corepack + runtime compat + polyfill + settings）：

- **build-x86-offline.sh**：Node 26 runtime + corepack sync + `patch_runtime_compat.js` + `inject_crypto_polyfill.py` + `patch_settings_memory.py`
- **build-fpk.yml**：runtime 准备 / corepack sync / runtime compat / crypto polyfill / settings；runtime、corepack 与 settings 均含硬校验，锚点变化会直接红灯

若新增补丁，**两处同步加**，并在 upstream-sync-checklist.md 登记。

---

## 5. 版本升级 SOP（上游发新版）

1. **核对上游**：npm `dist-tags`（`npm view @deepseek-ai/dsh dist-tags`）+ GitHub Releases 说明；
   alpha / 有已知回退的版本跳过，等 rc
2. **本地改版本（仅上游升级时）**：`app/server/package.json` → `npm install --package-lock-only` 重新生成 lock →
   `VERSION` / `manifest`（version+desc+changelog）/ `README.md` / `CHANGELOG.md`
   **本地修复重发布**：直接改补丁/cmd 脚本 → CHANGELOG 顶部「未发布」段追加条目 → `manifest` 版本构建段 +1（如 `0.2.0-rc.2` → `0.2.0-rc.2.1`，见 §1 版本号策略）→ 重打包
3. **补丁核对**：按 [upstream-sync-checklist.md](upstream-sync-checklist.md) 对每个补丁的目标模式做包内 grep
   （拉对应版本 tarball 验证，或装完后核）
4. **提交推送** → 触发 Actions `build-fpk.yml`（x86；有 ARM 需求再跑 arm）
5. **安装验证**：应用中心装 iframe 版 → 按 checklist §3 端到端验证（LAN API 200、设置页可读、
   polyfill/randomUUID 视版本）→ 写测试报告到 `test log.md`
6. **发 Release**：传两个 fpk + 更新 README 徽章/版本表

## 6. 常见坑

- **package-lock.json 版本漂移**：改 package.json 后务必 `npm install --package-lock-only` 同步 lock
  （0.1.1-rc.2 曾锁在 0.1.0-rc.7 半年未发现）
- **fnpack 不支持 symlink**：打包前 `find . -type l -delete`（脚本已内置）
- **npm install 在 NAS 慢**：解析 10+ 分钟，必须大堆内存；Actions runner 更快，优先在线打包
- **补丁静默失效**：`patch_settings_memory.py` 对「目标存在但模式不匹配」会 WARN 跳过；
  0.1.2-rc.1 起主包未命中直接 exit 1，CI 红灯即可发现
