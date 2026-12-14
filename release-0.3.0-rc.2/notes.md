# DeepSeek Harness fnOS v0.3.0-rc.2

对齐上游 `@deepseek-ai/dsh@0.3.0-rc.2`，内置 Node.js 26.15.0 与离线依赖，适用于 fnOS 手动安装。

## 上游更新

- Computer Use 从实验插件提升为内置能力，可在插件页的「内置插件配置」开启。
- 经 npm 分发的 Computer Use helper 增加签名校验。
- 修复旧 profile 中弃用的 `agents` 配置导致启动失败的问题。
- 修复会话面板展开一个活动折叠区时意外展开其他区域的问题。
- 新增官方 `--profile cua-mcp` 模板。

## fnOS 打包调整

- 依赖树移除 macOS / Windows 专用的 `dsh-cua-bundle`，改为 `dsh-cua-mcp`，避免旧 CUA bundle 在 Linux 插件图中引入不兼容节点。
- Authentication Provider、附件持久化、webserver wildcard、Settings host mode 与 `--trusted-host` 补丁均已对 rc.2 复核通过。
- 保留 Node.js 26.15.0、corepack 0.36.0、`libatomic.so.1`、默认工作区迁移、管理面板和 fnOS 信任围栏。

## 下载

- x86：`dsh-0.3.0-rc.2-x86.fpk` / `dsh-0.3.0-rc.2-iframe-x86.fpk`
- ARM：`dsh-0.3.0-rc.2-arm.fpk` / `dsh-0.3.0-rc.2-iframe-arm.fpk`
- 伴生管理面板：`dsh-dashboard-v1.0.2.fpk`

推荐下载 `iframe` 变体，在 fnOS 应用中心手动安装。标准安装被 rc 版本号判定跳过时，使用管理面板的「强制覆盖热安装」或 `cmd/main hot-apply`。

**Full Changelog**: https://github.com/deepseek-ai/deepseek-harness/compare/dsh-v0.3.0-rc.1...dsh-v0.3.0-rc.2
