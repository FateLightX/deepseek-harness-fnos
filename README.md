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

[下载](#下载) · [功能](#功能) · [快速开始](#快速开始) · [访问方式](#访问方式) · [控制台](#控制台) · [配置](#配置) · [贡献者致谢](#贡献者致谢) · [更新日志](CHANGELOG.md)

</div>

上游项目：[deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)（DeepSeek Harness 开发者预览版，官网 <https://www.deepseek.com/harness/>）。本仓库不 fork 上游代码，只负责 fpk 打包、fnOS 生命周期脚本和少量运行时 / 构建期补丁；应用图标为 DeepSeek 官方黑色鲸鱼 logo。

## 下载

在 [Releases](https://github.com/FateLightX/deepseek-harness-fnos/releases/latest) 下载 `dsh-<版本>-iframe-x86.fpk`。同名 `.sha256` 文件用于校验下载。

主包适用于 x86_64。请在 fnOS 应用中心安装 `nodejs_v26`（26.13.1 及以上的 26.x）和 `bunjs`。控制台随 FPK 升级，dsh 运行包由 GitHub Actions 根据官方 npm 包和仓库锁文件独立构建。

## 功能

- 在 fnOS 桌面查看 dsh 运行时间、架构和依赖状态。CPU 和 RSS 每 5 秒刷新，统计 dsh 及子进程。
- 在线安装或更新 dsh，下载后验证 SHA-256。切换时仅重启 dsh，启动或健康检查失败会尝试恢复上一版本。
- 通过 fnOS 统一网关访问，共享工作区、会话和插件配置随升级保留。

## 快速开始

1. 在 fnOS 应用中心安装上述依赖，选择手动安装主应用 FPK。安装向导可填写 API Key 和出站代理。
2. 打开桌面控制台，点击「安装 dsh」。首次安装需要 NAS 能访问 GitHub API 和 Release 下载地址。如果发布页暂时只有 FPK，请等待维护者发布对应的运行包。
3. 服务就绪后点击「打开 DeepSeek Harness」，浏览器进入 `/app/dsh`。

### 覆盖升级

当前 FPK 支持从 1.0.x 版本在应用中心直接覆盖升级，现有运行包、工作区和凭据路径保持不变。更早的旧包布局需要重新安装。

## 访问方式

登录 fnOS 后，「应用设置 → 访问路径」只有 `/app/dsh`。点击桌面图标会在 iframe 内打开亮色控制台。服务就绪后，点击「打开 DeepSeek Harness」或在浏览器新标签页访问同一地址即可进入 dsh 网页。首次安装运行包前，两种打开方式都会显示控制台。

## 控制台

「检查更新」查询本仓库发布的 Linux x86_64 运行包。运行包下载支持取消，校验通过后切换，保留一个上一版本。需要手动恢复时选择「回滚」。程序回滚仅切换运行包，工作区和数据库由 dsh 自行管理。

检测到旧运行包时，控制台会显示「清理」入口。清理会保留当前版本，删除包括上一版本在内的旧运行包并显示可释放空间；清理后无法回滚到旧版本。

引导程序、控制台和网关由 fnOS 应用中心升级。

## 配置

### DeepSeek API Key

- 安装向导填写，或编辑数据区 `@appdata/dsh/dsh_home/.env`：
  ```
  DEEPSEEK_API_KEY=sk-xxx
  ```
- 也可在 dsh 设置页内直接配置官方 / 自定义提供方的 API Key（改后重启应用生效）
- 应用设置页不含 API Key 字段；`.env` 权限每次启动自动修正为 600

### 账号登录（dsh 界面左下角）

上游 OAuth 需要回环地址作为回调。可在电脑上通过 SSH 隧道登录一次，再从 fnOS 统一网关使用已保存的凭据。也可以在 dsh 设置中添加 API Key。详见 [账号登录指南](docs/dsh-account-login.md)。

### GitHub 令牌（可选）

在 fnOS 应用中心 → DeepSeek Harness → 运行设置 → **GitHub 令牌** 中填写仅能读取公开仓库的个人访问令牌。保存后点击控制台的「检查更新」。留空保留，输入 `-` 清除。

手动检查、定时检查和安装前的版本复查使用该令牌。应用将令牌保存在 `@appdata/dsh/github.token`（权限 `0600`），仅向本项目的 GitHub Releases API 发送认证头。运行包和校验文件使用公开下载链接。

### 网络代理（可选）

在安装向导或应用设置页填写代理 IP + 端口，写入 `@appdata/dsh/dsh_home/proxy.conf`：

```
PROXY=http://127.0.0.1:7890
```

应用重启后，dsh 通过该代理访问 Git、npm 和 API。控制台检查更新时会读取最新代理设置。

### 数据目录

| 位置 | 内容 |
| --- | --- |
| `@appdata/dsh/releases/` | 版本目录、当前版本 `current` 和清理前的上一版本 `previous` |
| `@appdata/dsh/dsh_home/` | API Key、登录凭据和出站代理 |
| `@appshare/dsh/dsh_home/` | 工作区、插件、会话、npm 和 Corepack 缓存 |
| `@appdata/dsh/` | 日志、PID 和 `workspace.active` |

## Agent 环境命令

安装后可在 dsh 的 Agent / bash 工具里直接使用以下命令（启动时自动加入 PATH）：

| 命令 | 来源 | 版本验证 | 数据落点 |
| --- | --- | --- | --- |
| `node` | fnOS `nodejs_v26` | `node -v` → 26.x | — |
| `npm` / `npx` | fnOS `nodejs_v26` | `npm -v` | 全局安装 → `DSH_HOME/.npm-global` |
| `pnpm` / `yarn` | dsh payload 内 corepack | `pnpm --version` | corepack 缓存 → `DSH_HOME/.corepack` |
| `bun` | bunjs 依赖 | `bun --version` | — |
| `corepack` | dsh 运行包中的 Corepack | `corepack --version` | — |

```bash
# 一键验证全部命令
node -v && npm -v && pnpm --version && yarn --version && bun --version
```

完整命令兼容矩阵与实测版本号见 [docs/dsh-nodejs-commands.md](docs/dsh-nodejs-commands.md)。

## 构建与发布

- `build-fpk.yml` 仅生成 x86 iframe 主包及其 SHA-256 校验文件。`release_tag` 留空时仅上传 Actions 构件。
- `build-payload.yml` 每天 09:17（北京时间）检查上游 npm；发现新版本会自动更新 `app/server/package.json` 与锁文件、构建并发布 `runtime-v<版本>-r1`。预发布阶段默认跟踪 `next`，稳定版跟踪 `latest`；可用仓库变量 `DSH_NPM_TAG` 覆盖。
- 手动触发 `build-payload.yml` 默认也会检查上游并构建最新版本；勾选 `force_current` 可只构建当前锁定版本，填写 `revision` 并按需勾选 `publish`。`build-fpk.yml` 仍需手动触发。

## 文档

- [fpk 打包指南](docs/packaging-fpk.md) — 控制台与运行包的构建、升级和恢复
- [同步上游后检查清单](docs/upstream-sync-checklist.md) — 每次同步上游 / 重装后验证本地补丁是否还在
- [访问与网关](docs/dsh-access-and-gateway.md) — 统一网关与网页入口
- [回环监听与网页设置](docs/dsh-loopback-restriction.md) — 回环监听、网页设置与故障定位
- [fnOS Node.js 26](docs/dsh-nodejs.md) — node / npm 基础接入
- [dsh Agent 命令兼容矩阵](docs/dsh-nodejs-commands.md) — node / npm / npx / pnpm / yarn / bun / corepack 完整命令与数据区配置
- [语音输入插件兼容指南](docs/dsh-voice-input.md) — 官方 SenseVoice 语音输入安装、模型代理 / 离线部署、麦克风安全上下文与局域网方案
- [账号登录指南](docs/dsh-account-login.md) — 左下角「登录」在 NAS 地址下失败的原因（上游仅接受 localhost 回调）与 SSH 隧道 / API Key 两种解法

## 已知限制

- 访问 `/app/dsh` 需要有效的 fnOS 登录会话。使用语音输入时，请通过受信任的 HTTPS 地址进入网页并授予麦克风权限。
- 首次下载运行包和在线更新需要连接 GitHub。遇到限流可在「运行设置」填写 GitHub 令牌，再点击「检查更新」。
- 上游 dsh 仍处于开发者预览阶段，升级前请核对插件兼容性。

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
