# 🐳 【应用分享】DeepSeek Harness 官方 Agent 框架，一键装进你的飞牛 NAS

DeepSeek Harness（dsh）是 DeepSeek 推出的开源 AI Agent 框架，可在 NAS 工作区处理文件、编写代码和运行命令。

## 桌面控制台

点击 fnOS 桌面图标，在亮色窗口查看 dsh 版本、运行时间、进程树 CPU、内存和系统依赖。在线下载完成后会校验 SHA-256，支持回滚至上一个运行包。

## 安装和使用

1. 在 x86_64 飞牛 NAS 上安装 `nodejs_v26`（26.13.1 及以上的 26.x）和 `bunjs`。
2. 从 [GitHub Releases](https://github.com/FateLightX/deepseek-harness-fnos/releases/latest) 下载 `dsh-<版本>-iframe-x86.fpk`，在应用中心手动安装。向导可填写 DeepSeek API Key 和出站代理。
3. 打开桌面控制台，点击「安装 dsh」。首次安装需要联网下载运行包。
4. 服务就绪后，点击「打开 DeepSeek Harness」，或登录 fnOS 后在浏览器访问 `/app/dsh`。

## 升级

用新版 FPK 在应用中心覆盖升级即可沿用工作区、会话和凭据。之后可在控制台单独更新 dsh。若 GitHub 检查更新遇到限流，可在应用的「运行设置」中填写 GitHub 令牌。
