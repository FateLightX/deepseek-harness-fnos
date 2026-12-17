# DeepSeek Harness fnOS v0.3.0-rc.4

对齐上游 `@deepseek-ai/dsh@0.3.0-rc.4`，内置 Node.js 26.15.0 与离线依赖，适用于 fnOS 手动安装；继承 `0.3.0-rc.2.1` 的安全加固。

## 上游更新

- Bash 工具参数兼容性增强：执行命令时可省略 `description` 参数直接运行。
- 所有 `@deepseek-ai/dsh-*` 子包与 `dsh-cua-mcp` 同步到 `0.3.0-rc.4`。

## fnOS 打包说明

- Authentication Provider、附件持久化、webserver wildcard、Settings host mode 与 `--trusted-host` 补丁均已对 rc.4 复核通过。
- CUA 默认启用，但 Linux 上按 `process.platform` 禁用 macOS / Windows 原生 provider。
- 保留管理面板跨站围栏、凭据目录隔离、原子配置写入、网关 chunked / WebSocket 101 修复、伴生面板来源校验与 hot-apply 归档安全校验。
- 保留 Node.js 26.15.0、corepack 0.36.0、`libatomic.so.1`、默认工作区迁移和管理面板。

## 下载

- x86：`dsh-0.3.0-rc.4-x86.fpk` / `dsh-0.3.0-rc.4-iframe-x86.fpk`
- ARM：`dsh-0.3.0-rc.4-arm.fpk` / `dsh-0.3.0-rc.4-iframe-arm.fpk`
- 伴生管理面板：`dsh-dashboard-v1.0.2.fpk`

推荐下载 `iframe` 变体，在 fnOS 应用中心手动安装。标准安装被 rc 版本号判定跳过时，使用管理面板的「强制覆盖热安装」或 `cmd/main hot-apply`。

**Full Changelog**: https://github.com/deepseek-ai/deepseek-harness/compare/dsh-v0.3.0-rc.3...dsh-v0.3.0-rc.4
