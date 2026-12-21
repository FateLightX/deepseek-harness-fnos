# DeepSeek Harness fnOS v0.3.0-rc.4.1

上游 `@deepseek-ai/dsh` 仍为 **0.3.0-rc.4**；本版为本地修复重发布（纯数字构建段递增），仅提供 x86 离线安装包。

## 本地修复

- **修复 `/app/dsh` 白屏**：把上游 HTML 自带的 `<base href="./">` 固定为 `<base href="/app/dsh/">`，并扩展 fetch/XHR 垫片覆盖 `/api/`，无尾斜杠与带尾斜杠入口均正常加载资源与 API。
- **移除 ARM 打包**：删除 ARM 专用工作流、构建脚本、离线打包脚本与文档；`build-fpk.yml` 与 `prepare-node-runtime.sh` 固定为 x86。
- **代理与面板加固**：HTTP/1.1 Keep-Alive 连接池、流式大请求/响应、gzip HTML 重写、WebSocket selectors 中继、缓存与异步日志/磁盘统计、IPv6 Host 解析、跨站写请求围栏与热安装归档校验。
- **体积优化**：打包前裁剪文档、类型声明与 sourcemap。

## 下载

仅 x86：

- `dsh-0.3.0-rc.4.1-x86.fpk`
- `dsh-0.3.0-rc.4.1-iframe-x86.fpk`
- 伴生管理面板：`dsh-dashboard-v1.0.2.fpk`

推荐下载 `iframe` 变体，在 fnOS 应用中心手动安装。标准安装被 rc 版本号判定跳过时，使用管理面板的「强制覆盖热安装」或 `cmd/main hot-apply`。

**Full Changelog**: https://github.com/FateLightX/deepseek-harness-fnos/compare/v0.3.0-rc.4...v0.3.0-rc.4.1
