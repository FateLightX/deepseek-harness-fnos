# 同步上游后的检查清单

每次更新 `@deepseek-ai/dsh`、重新安装运行包或升级 FPK 后，按下面的范围验证 x86 iframe 版本。

## 运行包

1. 核对 `app/server/package.json` 和 `package-lock.json` 中的 dsh、Corepack 版本。
2. 每日 `build-payload.yml` 会自动检查 npm 上游并构建、发布新版本；手动触发默认同样检查上游，勾选 `force_current` 才只构建当前锁定版本。也可在 Linux x86_64 上运行 `bash scripts/build-payload.sh`。预发布阶段默认跟踪 `next`，稳定版跟踪 `latest`，可用 `DSH_NPM_TAG` 覆盖。同一 dsh 版本的适配修复需手动触发 `force_current` 并递增 `revision`。
3. 检查运行包包含 `payload.json`、锁文件、Corepack shims、Linux x86_64 原生依赖和 `@deepseek-ai/dsh/lib/bin.js`。运行包不能包含额外的 Node.js runtime。
4. 发布 `runtime-v<版本>-r<修订号>` 时同时上传归档和 `.sha256` 文件。控制台的「检查更新」应能识别该版本。

## FPK 与系统依赖

1. 核对 `VERSION` 与 `manifest` 的版本一致，且 `platform = x86`、`install_dep_apps = nodejs_v26:bunjs`。
2. 运行 `bash scripts/build-x86-offline.sh`。最终产物只应有 `dsh-<版本>-iframe-x86.fpk` 和同名 `.sha256`。
3. 解包检查 `app/ui/config` 只有 `dsh.Application`，类型为 `iframe`，`url` 与 `gatewayPrefix` 都是 `/app/dsh`，没有 `port`。
4. 解包检查 FPK 不包含 `dashboard-app`、独立 URL 入口或 Node.js runtime。控制台静态文件位于 `app/ui/console`。

## 安装后的实时验证

1. 在 fnOS 应用中心覆盖安装 FPK。确认「应用设置 → 访问路径」只有 `/app/dsh`。
2. 确认 dsh 进程只监听 `127.0.0.1:28000`，应用网关监听 `target/app.sock`，控制台监听 `console.sock` 且权限为 `0600`。不应有 `28001` 或其他管理端口。
3. 点击 fnOS 桌面图标，确认亮色控制台显示运行时间、dsh 进程树 CPU、RSS 内存、系统依赖和更新状态。
4. 在桌面 iframe 和浏览器新标签页分别打开 `/app/dsh`。前者应显示控制台，后者应显示 dsh 网页。检查 API、插件资源、WebSocket 和 SSE。
5. dsh 停止时从浏览器新标签页打开应用入口，确认能回到控制台。用普通用户确认状态可读但管理操作被拒绝，用管理员确认启动、更新、取消下载、回滚、清理和重启可用。
6. 在「运行设置」填写 GitHub 令牌后再次检查更新。令牌只应出现在 `@appdata/dsh/github.token`，权限为 `0600`，日志和错误中不得打印令牌。
7. 分别验证首次安装、下载取消、更新失败恢复和回滚。升级后确认 `releases/current`、`workspace.active`、工作区、凭据和现有 dsh 配置仍在。

## 故障定位

- 控制台打不开时查看 `app.log`、`proxy.log`、`dashboard.log` 和 `console.sock`。
- dsh 网页未就绪时查看 `dsh.log`、`workspace.active` 和当前工作区的 `profiles/web/cordis.patch.yml`。
- 网关页面出现旧内容时刷新 fnOS 桌面并清除该路径的缓存。首页响应应带 `Cache-Control: no-store`。
- GitHub 返回 403 或 429 时，检查令牌权限和应用代理设置，再从控制台重试。
