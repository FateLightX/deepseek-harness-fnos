# DeepSeek Harness fnOS v0.3.0-rc.2.1

上游 `@deepseek-ai/dsh` 仍为 **0.3.0-rc.2**，本版为本地安全修复重发布（构建段递增，避免 fnOS 对同号 / rc 号静默跳过）。内置 Node.js 26.15.0 与离线依赖，适用于 fnOS 手动安装。

## 安全加固

- **管理面板跨站围栏**：写请求（改代理、装插件、下发热更新等）现在校验 `Origin` / `Referer` 是否在信任围栏内，`Origin: null` 一律拒绝；同时要求 `application/json`，跨站表单/简单请求无法通过。此前只校验 `Host`，局域网内任意网页都可就地改写你的面板配置。
- **伴生面板 `:28003` 后门**：改为按连接来源判定可信入口，只有经 fnOS 统一网关（Unix Socket）的重写才生效，直连 `:28003` 不再能带着任意 `Host` / `Origin` 绕过面板围栏。
- **热安装提权面**：`hot-apply` 以 root 解包 fpk，现使用 `mktemp -d` 临时目录，并在停服前校验归档条目（绝对路径 / `..` 穿越 / 符号链接），校验失败时服务保持运行。

## 缺陷修复

- 网关代理支持 `Transfer-Encoding: chunked` 请求体；WebSocket 握手头限制 64KB；修复 `101` 响应丢失 `Connection: Upgrade` 导致 WebSocket 握手失败；非 `101` 响应补齐 body。
- 管理面板支持 IPv6 访问（`[::1]:28001` 不再被误判 403）。
- 凭据类配置统一落数据区，配置写入改为原子替换，避免断电/并发写坏 JSON。
- 停服改为 `SIGTERM` → 轮询 → `SIGKILL`，减少端口未释放导致的启动失败。
- 一键下载只清理 `dsh-*` 旧产物，不再删除用户授权目录里的其他 fpk。
- 移除 `cmd/main` 中已过时的内联补丁副本，统一以 `cmd/patch_runtime_compat.js` 为准。

## 下载

- x86：`dsh-0.3.0-rc.2.1-x86.fpk` / `dsh-0.3.0-rc.2.1-iframe-x86.fpk`
- ARM：`dsh-0.3.0-rc.2.1-arm.fpk` / `dsh-0.3.0-rc.2.1-iframe-arm.fpk`
- 伴生管理面板：`dsh-dashboard-v1.0.2.fpk`

推荐下载 `iframe` 变体，在 fnOS 应用中心手动安装。标准安装被 rc 版本号判定跳过时，使用管理面板的「强制覆盖热安装」或 `cmd/main hot-apply`。

**Full Changelog**: https://github.com/FateLightX/deepseek-harness-fnos/compare/v0.3.0-rc.2...v0.3.0-rc.2.1
