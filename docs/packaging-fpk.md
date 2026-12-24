# 构建、升级与恢复

## 版本和产物

主包 `1.0.0` 的应用标识沿用 `dsh`，依赖 `nodejs_v26:bunjs`。两个手动工作流默认仅保存 14 天的构件。发布到 GitHub 时使用新的标签，正式 FPK 由 `/releases/latest` 提供，运行包作为独立预发布提供。

| 工作流 | 来源 | 产物 |
| --- | --- | --- |
| `build-fpk.yml` | `VERSION`、`manifest`、`cmd/`、`design-preview/`、桌面配置 | `dsh-1.0.0-iframe-x86.fpk`、`dsh-1.0.0-x86.fpk` 和校验文件 |
| `build-payload.yml` | `app/server/package.json` 和 `package-lock.json` | `dsh-payload-0.3.0-rc.4-x86.tar.gz` 和同名 `.sha256` |

## 构建

使用 Linux x86_64、Node.js 26、npm、Python 3.9+ 和 fnpack。运行包采用 gzip，直接用 fnOS 已有的 Python 标准库解压。控制台由 Svelte、Vite 和 Tailwind 编译，打包脚本仅复制所需文件，并检查最终 FPK 的 `app.tgz`。

```bash
bash scripts/build-x86-offline.sh
REVISION=1 bash scripts/build-payload.sh
```

运行包目录包含 `payload.json`、`server/package.json`、`server/package-lock.json` 和 `server/node_modules`。变更上游版本时先同步并提交锁文件。CI 用 `npm ci` 安装依赖，执行兼容处理、裁剪和原生模块加载检查，再解包检查生成的归档。

## 发布顺序

1. 先运行 `build-payload.yml`，勾选 `publish`。首次发布标签示例为 `runtime-v0.3.0-rc.4-r1`。同版修复使用 `r2` 等更高修订号。
2. 若需要发布主包，运行 `build-fpk.yml` 并把 `release_tag` 设为 `v1.0.0`。标签须与 `VERSION` 一致。伴生桌面入口仅在正式主包发布时附带。
3. 在 fnOS 桌面点击「检查更新」。控制台根据 dsh 版本及修订号选择同时包含运行包和 SHA-256 的 Release。手动校验可在文件所在目录执行 `sha256sum -c dsh-payload-0.3.0-rc.4-x86.tar.gz.sha256`。

## 迁移 v0.3.0-rc.4.1

先安装 fnOS Node.js 26 和 Bun，确认应用数据卷有足够空间。通过应用中心覆盖升级。`upgrade_init` 调用 `cmd/migrate-current-payload.sh`，从旧 `target/server` 或 `server` 读取实际 dsh 版本，将依赖与锁文件复制到暂存目录。旧版自带的 Node 由系统包接替。校验成功后，`@appdata/dsh/releases/current` 指向 `0.3.0-rc.4`，入口为 `current/server/node_modules/@deepseek-ai/dsh/lib/bin.js`。旧版的迁移修订号为 0。

需要在替换旧包前手工预迁移时，在 NAS 上解压新 FPK 的 `cmd/` 到临时目录，在其上级目录执行以下命令。脚本会读取旧应用目录，已迁移时会验证当前包。请保留原来的 `@appshare/dsh/dsh_home` 和 `@appdata/dsh/dsh_home`。

```bash
sudo -u dsh bash cmd/migrate-current-payload.sh
readlink /var/apps/dsh/var/releases/current
```

## 故障恢复

在线安装先检查 GitHub 摘要、归档大小、路径和元数据。切换后等待新进程存活并收到 HTTP 200。失败会重启上一版，首次安装失败时可通过控制台重试。若切换中断，应用下次启动会通过 `.pending.json` 还原链接。需要手工回滚时使用控制台的「回滚」或执行 `sudo -u dsh /var/apps/dsh/cmd/main rollback`。检查 `app.log`、`dsh.log` 和 `dashboard.log` 确认启动结果。
