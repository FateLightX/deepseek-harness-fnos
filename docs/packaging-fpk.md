# 构建、升级与恢复

## 版本和产物

主包 `1.0.6` 的应用标识沿用 `dsh`，依赖 `nodejs_v26:bunjs`。工作流默认仅保存 14 天的构件。发布到 GitHub 时使用新的标签，正式 FPK 由 `/releases/latest` 提供，运行包作为独立预发布提供。

| 工作流 | 来源 | 产物 |
| --- | --- | --- |
| `build-fpk.yml` | `VERSION`、`manifest`、`cmd/`、`design-preview/`、桌面配置 | `dsh-1.0.6-iframe-x86.fpk` 和同名 SHA-256 校验文件 |
| `build-payload.yml` | `app/server/package.json` 和 `package-lock.json` | `dsh-payload-0.3.0-rc.4-x86.tar.gz` 和同名 `.sha256` |

## 构建

使用 Linux x86_64、Node.js 26、npm、Python 3.9+ 和 fnpack。运行包采用 gzip，直接用 fnOS 已有的 Python 标准库解压。控制台由 Svelte、Vite 和 Tailwind 编译，打包脚本仅复制所需文件，并检查最终 FPK 的 `app.tgz`。

```bash
bash scripts/build-x86-offline.sh
REVISION=1 bash scripts/build-payload.sh
```

运行包目录包含 `payload.json`、`server/package.json`、`server/package-lock.json` 和 `server/node_modules`。自动工作流会更新并提交锁文件；手动适配时也需先同步锁文件。CI 用 `npm ci` 安装依赖，执行兼容处理、裁剪和原生模块加载检查，再解包检查生成的归档。

## 发布顺序

1. `build-payload.yml` 每日 09:17（北京时间）自动检查上游 npm。预发布阶段默认跟踪 `next`，稳定版跟踪 `latest`；可用仓库变量 `DSH_NPM_TAG` 覆盖。发现新版本时，工作流会更新 `app/server/package.json` 和锁文件、构建并发布 `runtime-v<版本>-r1`。
2. 手动触发 `build-payload.yml` 默认也会检查上游并构建最新版本；勾选 `force_current` 可只构建当前锁定版本，填写 `revision` 并按需勾选 `publish`。同一 dsh 版本修改适配时使用 `r2` 等更高修订号。
3. 若需要发布主包，运行 `build-fpk.yml` 并把 `release_tag` 设为 `v1.0.6`。标签须与 `VERSION` 一致。主包仅发布 x86 iframe 版本。
4. 从 fnOS 桌面打开亮色控制台，点击「检查更新」。控制台根据 dsh 版本及修订号选择同时包含运行包和 SHA-256 的 Release。手动校验可在文件所在目录执行 `sha256sum -c dsh-payload-0.3.0-rc.4-x86.tar.gz.sha256`。

## 从 1.0.0 升级

在应用中心使用新 FPK 覆盖升级，保留现有 `releases/current`、工作区和凭据。启动后会更新 `profiles/web/cordis.patch.yml` 的网页监听地址。打开「应用设置 → 访问路径」，确认只有 `/app/dsh`。从桌面图标进入控制台，再点「打开 DeepSeek Harness」检查网页。

当前版本仅支持从 1.0.x 直接覆盖升级；更早的旧包布局不再支持。

## 故障恢复

在线安装先检查 GitHub 摘要、归档大小、路径和元数据。切换后等待新进程存活并收到 HTTP 200。失败会重启上一版，首次安装失败时可通过控制台重试。若切换中断，应用下次启动会通过 `.pending.json` 还原链接。需要手工回滚时使用控制台的「回滚」或执行 `sudo -u dsh /var/apps/dsh/cmd/main rollback`。控制台检测到旧运行包时会显示清理入口；清理会删除包括 `previous` 在内的旧运行包，只保留当前版本，清理后不再提供回滚。检查 `app.log`、`dsh.log`、`proxy.log` 和 `dashboard.log` 确认启动结果。
