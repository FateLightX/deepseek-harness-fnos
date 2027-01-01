# 通过 fnOS 统一网关访问 dsh

当前 FPK（1.0.8）中，应用设置仅显示 `/app/dsh`。请先登录 fnOS。

| 打开方式 | 显示内容 |
| --- | --- |
| 点击 fnOS 桌面图标 | 亮色 iframe 控制台，提供运行时间、进程树 CPU 和内存、依赖、更新及回滚 |
| 点击「打开 DeepSeek Harness」或在浏览器访问 `/app/dsh` | dsh 网页 |
| dsh 已安装但未运行时从浏览器打开应用入口 | 控制台，可启动或回滚运行包 |
| 尚未安装运行包 | 控制台，点击「安装 dsh」即可开始下载 |

## 请求转发

控制台的状态查询可以由已登录用户使用。安装、更新、取消下载、回滚、清理和重启要求 fnOS 管理员会话。dsh 停止时，从应用入口打开的顶层页面会回退到同一控制台，便于启动或回滚运行包。

`manifest` 启用 `micro_app`，`app/ui/config` 仅声明 `dsh.Application`。`url` 和 `gatewayPrefix` 均为 `/app/dsh`，fnOS 将请求转发到 `target/app.sock`。

`cmd/proxy.py` 根据 `Sec-Fetch-Dest` 识别 iframe 和顶层文档。局域网 HTTP 等环境可能省略该请求头，此时页面通过窗口层级选择视图。首页响应禁用缓存，避免两个窗口共用旧页面。

- 控制台通过 `@appdata/dsh/console.sock` 提供服务，权限为 `0600`。`_console` 子路径只用于控制台的静态资源和管理 API。
- dsh 仅监听 `127.0.0.1:28000`。网页代理剥离网关前缀，处理 HTML 资源基址并转发 API、WebSocket 与事件流。
- 代理连接池仅对 `GET`/`HEAD` 复用回环 Keep-Alive；`POST` 等写请求每次新建连接，避免 dsh 关闭空闲连接后返回 502。

## 故障定位

若桌面仍加载旧入口，刷新 fnOS 桌面后重新点击应用图标。若控制台显示服务未就绪，检查 `@appdata/dsh/dsh.log` 并在控制台启动或回滚 dsh。若网页资源加载失败，检查 `proxy.log` 以及浏览器请求的路径前缀。提交消息出现 `HTTP 502 (gateway/internal)` 时，确认 FPK 已升级到 1.0.8；旧版代理会复用 POST 的失效 Keep-Alive 连接。详见 [回环监听与网页设置](dsh-loopback-restriction.md)。
