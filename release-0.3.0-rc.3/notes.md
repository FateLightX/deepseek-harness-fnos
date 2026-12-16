# DeepSeek Harness fnOS v0.3.0-rc.3

对齐上游 `@deepseek-ai/dsh@0.3.0-rc.3`，内置 Node.js 26.15.0 与离线依赖，适用于 fnOS 手动安装。本版继承 `v0.3.0-rc.2.1` 的全部本地安全加固。

## 上游更新

- Computer Use（CUA）插件默认启用，并优化智能体与用户的首次使用引导和提醒。
- CUA 投屏预览支持虚拟指针、移动轨迹与点击位置显示。
- Chat 模式只保留 Web Search 与 Fetch，启用插件时不再带入非预期工具。
- 修复 macOS CUA 截图选中虚拟指针/流光提示面板的问题。
- 修复 Windows CUA 操作失败或取消后未完整释放按键和鼠标按钮的问题，以及 UWP 临时窗口与缩放截图尺寸误报。
- 依赖升级：Cordis 4.2.1、cosmokit 1.10.1、Schemastery 3.20.1 等。

## fnOS 打包说明

- Authentication Provider、附件持久化、webserver wildcard、Settings host mode 与 `--trusted-host` 补丁均已对 rc.3 复核通过。
- CUA 在 Linux 上由上游按 `process.platform` 禁用 CUA UI 和 macOS / Windows 原生 provider，不加载桌面平台实现。
- 保留管理面板跨站围栏、IPv6 Host 解析、凭据目录隔离、原子写配置、chunked / WebSocket 101 代理修复、伴生面板来源校验与 hot-apply 归档安全校验。
- 保留 Node.js 26.15.0、corepack 0.36.0、`libatomic.so.1`、默认工作区迁移和管理面板。

## 下载

- x86：`dsh-0.3.0-rc.3-x86.fpk` / `dsh-0.3.0-rc.3-iframe-x86.fpk`
- ARM：`dsh-0.3.0-rc.3-arm.fpk` / `dsh-0.3.0-rc.3-iframe-arm.fpk`
- 伴生管理面板：`dsh-dashboard-v1.0.2.fpk`

推荐下载 `iframe` 变体，在 fnOS 应用中心手动安装。标准安装被 rc 版本号判定跳过时，使用管理面板的「强制覆盖热安装」或 `cmd/main hot-apply`。

**Full Changelog**: https://github.com/deepseek-ai/deepseek-harness/compare/dsh-v0.3.0-rc.2...dsh-v0.3.0-rc.3
