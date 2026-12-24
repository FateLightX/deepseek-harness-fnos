# dsh 回环监听与网页设置

fnOS 提供登录会话和应用访问权限。浏览器访问 `/app/dsh`，网关通过 `app.sock` 将请求交给应用代理。dsh 网页服务只在 NAS 本机的 `127.0.0.1:28000` 监听。

## 已有配置的升级

`cmd/main` 在启动 dsh 前更新当前工作区 `profiles/web/cordis.patch.yml` 中的 `webserver.config.host` 和数字类型的 `port`，保留其他插件设置。有效工作区路径记录在 `@appdata/dsh/workspace.active`。

## 网页设置与插件

网页使用 `/app/dsh/` 作为资源基址。代理会为指向站点根目录的 API 和插件请求补齐网关前缀。构建运行包时，`cmd/patch_settings_memory.py` 检查上游的设置读取方式，支持使用 `SettingsDescribeMirror` 的版本。

| 现象 | 检查项 |
| --- | --- |
| 打开应用时要求登录 | 使用同一浏览器登录对应的 fnOS 站点，确认应用访问权限 |
| 控制台可以打开，网页服务未就绪 | 检查运行包、`workspace.active`、`dsh.log` 以及回环监听状态 |
| 模型或插件设置空白 | 检查浏览器中的资源路径、API 响应和 WebSocket 连接，再核对运行包版本 |
| DeepSeek 账号登录失败 | 见 [账号登录指南](dsh-account-login.md) 中的 OAuth 回调要求 |

参见 [访问与网关](dsh-access-and-gateway.md) 和 [运行包构建与升级](packaging-fpk.md)。
