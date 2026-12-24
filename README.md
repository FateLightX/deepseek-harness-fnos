<div align="center">

<img src="ICON_256.PNG" width="96" alt="DeepSeek Harness for fnOS">

# DeepSeek Harness for fnOS

**在飞牛 fnOS 上运行 DeepSeek Harness，通过桌面控制台管理 dsh 版本和进程。**

[![Release](https://img.shields.io/github/v/release/FateLightX/deepseek-harness-fnos?label=%E7%89%88%E6%9C%AC&color=2563eb)](https://github.com/FateLightX/deepseek-harness-fnos/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/FateLightX/deepseek-harness-fnos/total?label=%E4%B8%8B%E8%BD%BD&color=16a34a)](https://github.com/FateLightX/deepseek-harness-fnos/releases)
[![Platform](https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-%E9%A3%9E%E7%89%9B%20fnOS%20%28x86%29-6b7280)](#下载)
[![Upstream dsh](https://img.shields.io/github/package-json/dependency-version/FateLightX/deepseek-harness-fnos/@deepseek-ai/dsh?filename=app%2Fserver%2Fpackage.json&label=%E4%B8%8A%E6%B8%B8%20dsh&color=4d6bfe)](https://github.com/deepseek-ai/deepseek-harness)
[![Node](https://img.shields.io/badge/Node.js-fnOS%20nodejs__v26-339933?logo=node.js&logoColor=white)](https://nodejs.org/)
[![License](https://img.shields.io/github/license/FateLightX/deepseek-harness-fnos?label=%E8%AE%B8%E5%8F%AF&color=f59e0b)](LICENSE)

[下载](#下载) · [功能](#功能) · [快速开始](#快速开始) · [访问方式](#访问方式) · [管理面板](#管理面板) · [配置](#配置) · [贡献者致谢](#贡献者致谢) · [更新日志](CHANGELOG.md)

</div>

上游项目：[deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)（DeepSeek Harness 开发者预览版，官网 <https://www.deepseek.com/harness/>）。本仓库不 fork 上游代码，只负责 fpk 打包、fnOS 生命周期脚本和少量运行时 / 构建期补丁；应用图标为 DeepSeek 官方黑色鲸鱼 logo。

## 下载

从 [**Releases**](https://github.com/FateLightX/deepseek-harness-fnos/releases/latest) 下载 x86 fpk：

| 架构 | 文件 | 说明 |
| --- | --- | --- |
| x86 | `dsh-<版本>-iframe-x86.fpk` | **推荐**：fnOS 桌面窗口内打开 |
| x86 | `dsh-<版本>-x86.fpk` | 桌面图标在浏览器新标签页打开 |

主应用适用于 x86_64。fnOS 应用中心提供 `nodejs_v26`（Node.js 26.13.1 及以上的 26.x 版本）和 `bunjs`。控制台与 dsh 使用独立版本，运行包由 GitHub Actions 从官方 npm 包和仓库锁文件构建。

## 功能

- 在 fnOS 桌面查看 dsh 运行时间、端口、架构和依赖状态。CPU 和 RSS 每 5 秒刷新，统计 dsh 及子进程。
- 在线安装或更新 dsh，下载后验证 SHA-256。切换时仅重启 dsh，启动或健康检查失败会尝试恢复上一版本。
- 支持 fnOS 统一网关、局域网和 FN Connect，保留共享工作区、会话与插件配置。

## 快速开始

1. 在 fnOS 应用中心安装上述依赖，选择手动安装主应用 FPK。安装向导可填写 API Key、出站代理、FN ID 和自定义域名。
2. 打开桌面控制台，点击「安装 dsh」。首次安装需要 NAS 能访问 GitHub API 和 Release 下载地址。如果发布页暂时只有 FPK，请等待维护者发布对应的运行包。
3. 服务就绪后点击「打开 DeepSeek Harness」，浏览器进入 `/app/dsh/`。

### 从 v0.3.0-rc.4.1 迁移

保留已安装的 dsh，在应用中心用新版 FPK 覆盖升级。升级初始化会把原来的 dsh 0.3.0-rc.4 依赖复制到应用数据区，校验后建立 `releases/current`。再次升级时优先使用已经激活的版本。已有共享工作区和凭据沿用原路径。迁移期间需预留一份依赖目录的空间。

旧版面板的「强制覆盖」会跳过应用中心升级回调。首次迁移请使用应用中心，手工预迁移和恢复步骤见 [打包与迁移指南](docs/packaging-fpk.md)。

## 访问方式

| 入口 | 用途 |
| --- | --- |
| `/app/dsh/console/` | fnOS 桌面管理窗口，首次安装即可访问 |
| `/app/dsh/` | DeepSeek Harness 网页，通过 fnOS 统一网关访问 |
| `http://<NAS_IP>:28000/` | 局域网直连 dsh |
| `http://<NAS_IP>:28001/` | 管理控制台，直接访问时建议通过 fnOS 网关打开 dsh 网页 |
| `http://<NAS_IP>:28001/advanced/` | 原有日志、插件、代理和管理工具 |

## 管理面板

「检查更新」查询本仓库发布的 Linux x86_64 运行包。运行包下载支持取消，校验通过后切换，保留一个上一版本。需要手动恢复时选择「回滚」。程序回滚仅切换运行包，工作区和数据库由 dsh 自行管理。

fnOS 控制台随主包安装。已装的 `dsh-dashboard` 可继续用作独立快捷方式。引导程序、管理界面和网关由 fnOS 应用中心升级。

## 配置

### DeepSeek API Key

- 安装向导填写，或编辑数据区 `dsh_home/.env`：
  ```
  DEEPSEEK_API_KEY=sk-xxx
  ```
- 也可在 dsh 设置页内直接配置官方 / 自定义提供方的 API Key（改后重启应用生效）
- 应用设置页不含 API Key 字段；`.env` 权限每次启动自动修正为 600

### 账号登录（dsh 界面左下角）

dsh 左下角的「登录」走 OAuth 授权，**仅当浏览器地址是 `http://localhost:<端口>` 时可用**——从 `http://NAS_IP:28000`、统一网关或 FN Connect 打开时点击必报「登录失败 · 操作未完成，请重试」（上游 `loginOrigin()` 白名单 + DeepSeek 平台只收回环 redirect_uri，补丁无法绕过）。NAS 上的登录方法——电脑上建一次 SSH 隧道：

```bash
ssh -L 28000:127.0.0.1:28000 <fnOS用户名>@<NAS_IP>
```

然后浏览器打开 `http://localhost:28000` 点「登录」，完成平台授权后即可关掉隧道。凭据存在 NAS 数据区，**之后所有设备经任意入口访问都是登录态**；`localhost` 属安全上下文，语音输入的麦克风限制也顺带解除。没有 SSH 条件可改用上方 API Key 或弹窗里的「添加 API Key」。详见 [账号登录指南](docs/dsh-account-login.md)。

### 网络代理（可选）

在安装向导或应用设置页填写代理 IP + 端口，写入 `dsh_home/proxy.conf`：

```
PROXY=http://127.0.0.1:7890
```

启动时据此设置 `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` 并写入 git 全局代理，dsh 的出站请求（git / npm / API）走该代理；没有 `proxy.conf` 或没有 `PROXY=` 行则不走代理。启动环境已带 `HTTP_PROXY` 时以环境变量为准；上游 0.1.2 起也遵循 `HTTP_PROXY` / `HTTPS_PROXY` / `ALL_PROXY` / `NO_PROXY`。

### 信任域（FN Connect / 自定义域名）

`dsh_home/trusted_hosts.conf`，每行一个主机名，`#` 开头为注释；`http(s)://` 前缀和结尾 `/` 会被自动去掉。可在安装向导或应用设置页修改：

- **FN Connect ID**：重写整个文件为 `<ID>.fnos.net`、`dsh.<ID>.fnos.net`、`fnos.net`
- **自定义域名**：追加一行

应用设置页的字段留空表示保留当前值；修改后重启应用生效。

### 数据目录

| 位置 | 内容 |
| --- | --- |
| `@appdata/dsh/releases/` | 版本目录、当前版本 `current` 和上一版本 `previous` |
| `@appdata/dsh/dsh_home/` | API Key、登录凭据、出站代理、信任域 |
| `@appshare/dsh/dsh_home/` | 工作区、插件、会话、npm 和 Corepack 缓存 |
| `@appdata/dsh/` | 日志、PID 和 `workspace.active` |

## Agent 环境命令

安装后可在 dsh 的 Agent / bash 工具里直接使用以下命令（启动时自动加入 PATH）：

| 命令 | 来源 | 版本验证 | 数据落点 |
| --- | --- | --- | --- |
| `node` | fnOS `nodejs_v26` | `node -v` → 26.x | — |
| `npm` / `npx` | fnOS `nodejs_v26` | `npm -v` | 全局安装 → 数据区 `dsh_home/.npm-global` |
| `pnpm` / `yarn` | dsh payload 内 corepack | `pnpm --version` | corepack 缓存 → 数据区 `dsh_home/.corepack` |
| `bun` | bunjs 依赖 | `bun --version` | — |
| `corepack` | dsh 运行包中的 Corepack | `corepack --version` | — |

```bash
# 一键验证全部命令
node -v && npm -v && pnpm --version && yarn --version && bun --version
```

完整命令兼容矩阵与实测版本号见 [docs/dsh-nodejs-commands.md](docs/dsh-nodejs-commands.md)。

## 构建与发布

- `build-fpk.yml` 生成两个轻量 FPK。`release_tag` 留空时仅上传 Actions 构件。
- `build-payload.yml` 构建 dsh 运行包。启用 `publish` 选项可发布 `runtime-v<dsh版本>-r<修订号>`。同一 dsh 版本修改适配时递增修订号。
- 全新发布时先发布运行包，再发布 FPK。两个工作流均须手动触发。

## 文档

- [fpk 打包指南](docs/packaging-fpk.md) — 控制台与运行包的构建、升级和迁移
- [同步上游后检查清单](docs/upstream-sync-checklist.md) — 每次同步上游 / 重装后验证本地补丁是否还在
- [访问与网关](docs/dsh-access-and-gateway.md) — 统一网关与网页入口
- [回环限制详解](docs/dsh-loopback-restriction.md) — 信任围栏 / trusted-host / settings host-mode
- [fnOS Node.js 26](docs/dsh-nodejs.md) — node / npm 基础接入
- [dsh Agent 命令兼容矩阵](docs/dsh-nodejs-commands.md) — node / npm / npx / pnpm / yarn / bun / corepack 完整命令与数据区配置
- [语音输入插件兼容指南](docs/dsh-voice-input.md) — 官方 SenseVoice 语音输入安装、模型代理 / 离线部署、麦克风安全上下文与局域网方案
- [账号登录指南](docs/dsh-account-login.md) — 左下角「登录」在 NAS 地址下失败的原因（上游仅接受 localhost 回调）与 SSH 隧道 / API Key 两种解法

## 已知限制

- 28000 / 28001 除信任围栏外没有登录鉴权（浏览器 token 鉴权已被补丁关闭），只适合局域网 / FN Connect 使用，请勿直接暴露到公网
- 语音输入插件在**局域网 HTTP 直连**时无法录音 —— 浏览器只在 HTTPS / localhost 开放麦克风（与封装无关的安全上下文限制，FN Connect 外网 HTTPS 不受影响）；局域网方案见 [语音输入插件兼容指南](docs/dsh-voice-input.md)
- fnOS 统一网关 `/app/dsh` 需 fnOS 登录会话（`0.2.0-rc.2.2` 起打通）；更早版本的 fpk 请用 28000 直连或 FN Connect 访问
- 账号登录（dsh 界面左下角「登录」）在 `http://NAS_IP:28000` / 网关 / FN Connect 地址下**必然失败**（提示「登录失败 · 操作未完成，请重试」）——上游 OAuth 仅接受浏览器地址为 `http://localhost:<端口>` 的回调，且 DeepSeek 平台侧同样只收回环 redirect_uri（实测非回环返回 50005），补丁无法绕过。用 SSH 隧道登录一次即可（凭据存 NAS，之后所有设备共用），步骤见 [账号登录指南](docs/dsh-account-login.md)；无 SSH 条件可改用「添加 API Key」
- 上游仍是开发者预览版（`-rc`），本地补丁依赖上游代码的特定写法，上游改动后可能失效，需按检查清单核对
- `v0.1.7-rc.2` 及更早的 fpk 中，Web 侧边栏终端可能因服务账号登录 shell 为 `nologin` 而打开即退出（提示 `This account is currently not available.`）；0.2.0-rc.2 起安装脚本自动修正，老版本可手动执行 `sudo usermod -s /bin/bash dsh`
- 更新包的获取和解压失败会在控制台显示具体原因。可配置应用出站代理后重试。

## 贡献者致谢

<p>
  <a href="https://github.com/techysy" title="techysy — 主要维护者"><img src="https://github.com/techysy.png?size=160" width="80" height="80" alt="techysy" /></a>
  <a href="https://github.com/Solismuchengxue" title="Solismuchengxue (曹政) — 累计 4 个 issue（#9 图片输入 EACCES 根因修复 · #10 重启按钮 · #16 sudo 授权折行误判定位 · #18 面板转义回归定位 + 渲染产物校验建议被采纳）"><img src="https://github.com/Solismuchengxue.png?size=160" width="80" height="80" alt="Solismuchengxue" /></a>
  <a href="https://github.com/cygnushan" title="cygnushan — #14 代理残留根因定位与真机验证 + PR #15"><img src="https://github.com/cygnushan.png?size=160" width="80" height="80" alt="cygnushan" /></a>
  <a href="https://github.com/xiehuc" title="xiehuc — #5 反馈定位 + PR #6 cordis.patch.yml 幂等保留方案（主线等价实现）"><img src="https://github.com/xiehuc.png?size=160" width="80" height="80" alt="xiehuc" /></a>
  <a href="https://github.com/taorliu" title="taorliu — #11 下载卡死行号定位与补丁（方案全量采纳）"><img src="https://github.com/taorliu.png?size=160" width="80" height="80" alt="taorliu" /></a>
  <a href="https://github.com/Snowkei" title="Snowkei — #13 插件卡片 UI 对齐建议"><img src="https://github.com/Snowkei.png?size=160" width="80" height="80" alt="Snowkei" /></a>
  <a href="https://github.com/wjyspace" title="wjyspace — #12 插件市场反馈"><img src="https://github.com/wjyspace.png?size=160" width="80" height="80" alt="wjyspace" /></a>
  <a href="https://github.com/fffy520" title="fffy520 — #2 工作区落共享目录建议"><img src="https://github.com/fffy520.png?size=160" width="80" height="80" alt="fffy520" /></a>
  <a href="https://github.com/wendellace" title="wendellace — #3 prefix 路由 400 反馈"><img src="https://github.com/wendellace.png?size=160" width="80" height="80" alt="wendellace" /></a>
  <a href="https://github.com/ayscb" title="ayscb — #7 5ddd 域名反馈"><img src="https://github.com/ayscb.png?size=160" width="80" height="80" alt="ayscb" /></a>
</p>

<sub>名单由 issue 与 PR 的反馈者汇总，头像取自 GitHub 公开个人信息；PR 合入者另见 GitHub Contributors 统计；若有遗漏请随时提 issue 补充。</sub>

## 许可证

[MIT](LICENSE)
