# DeepSeek 账号登录

在 dsh 网页左下角点击「登录」时，上游 OAuth 流程要求浏览器使用回环地址作为回调来源。通过 fnOS 统一网关访问时，可能提示「登录失败 · 操作未完成，请重试」。

## 使用账号订阅

1. 在 fnOS 启用 SSH，记下端口号。
2. 在电脑上运行以下命令并保留终端窗口。

   ```bash
   ssh -N -L 127.0.0.1:28000:127.0.0.1:28000 -p <SSH端口> <fnOS用户名>@<NAS_IP>
   ```

3. 在电脑浏览器打开 `http://127.0.0.1:28000`，点击「登录」并完成授权。
4. 登录成功后关闭隧道，再从 fnOS 的 `/app/dsh` 进入网页。登录凭据存放在 NAS 应用数据区 `dsh_home/.credentials.yaml`，授权访问该应用的用户共享这份登录状态。

## 使用 API Key

在安装向导或 dsh 网页内添加 [DeepSeek 开放平台](https://platform.deepseek.com) 的 API Key。该方式按开放平台用量计费。
