# dsh Agent 环境 node 原生命令兼容矩阵（最新）

> 说明 dsh 的 Agent / bash 工具环境里，**可用的全部 node 生态原生命令**（node / npm / npx / pnpm / yarn / bun / corepack），以及数据区配置。
>
> 这是 **dsh-nodejs.md**（只讲 node/npm 基础接入）的**升级版**：覆盖后续加入的 pnpm/yarn/bun/corepack 与数据区持久化。

---

## 1. 命令速查表

安装后可在 dsh 的 Agent / bash 工具里直接使用：

| 命令 | 来源 | 版本（实测） | 数据落点 |
|------|------|-------------|---------|
| `node` | fnOS `nodejs_v26` | 26.x | - |
| `npm` | fnOS `nodejs_v26` | 11.21.3 | `DSH_HOME/.npm-global`（全局）|
| `npx` | fnOS `nodejs_v26` | 11.21.3 | - |
| `pnpm` | 运行包 Corepack | 由 profile 的 `packageManager` 决定 | `DSH_HOME/.corepack` |
| `yarn` | 运行包 Corepack | 由 profile 的 `packageManager` 决定 | `DSH_HOME/.corepack` |
| `bun` | bunjs 依赖应用 | 1.3.9 | - |
| `corepack` | 运行包 Corepack | 0.36.0 | - |

## 2. 运行环境

`cmd/main` 将 `/var/apps/nodejs_v26/target/bin`、`/var/apps/bunjs/target/bin` 和数据区 `releases/current/server/node_modules/corepack/shims` 加入 PATH。优先使用 fnOS Node 包提供的 npm、npx。

## 3. 应用依赖

`manifest` 声明 `install_dep_apps = nodejs_v26:bunjs`。Corepack 版本由运行包锁文件管理。

## 4. 数据区持久化（npm/pnpm/yarn 缓存落数据盘）

为**避免占用系统盘**、并**避免读到 `/home/<user>/.npmrc` 的 prefix 冲突**，全部全局缓存/全局安装落数据区：

```bash
export COREPACK_HOME="${DSH_HOME}/.corepack"     # pnpm/yarn 版本缓存
export npm_config_prefix="${DSH_HOME}/.npm-global"  # npm 全局安装目录
export npm_config_cache="${DSH_HOME}/.npm"        # npm 缓存
export HOME="${DSH_HOME}"
```

> **npm prefix warning 说明**：若出现
> `config prefix cannot be changed from project config: /home/<user>/.npmrc`
> 是**无害**的 —— 它只是提示「忽略系统用户 npmrc 里的 prefix」，实际 prefix 已正确指向数据区（`npm config get prefix` 可验证）。
> 彻底消除需改 `/home/<user>/.npmrc`（会影响该 NAS 用户本人），不建议。

**验证**：
```bash
npm config get prefix     # 应显示 DSH_HOME/.npm-global
npm i -g <pkg>            # 全局安装应落在数据区
```

---

## 5. 验证命令

在 dsh Agent 里执行，确认全部命令可用：

```bash
node -v && npm -v && npx --version && pnpm --version && yarn --version && bun --version && corepack --version
```

期望输出（对应第 1 节版本表）。

---

配置和诊断见 [fnOS Node.js 26](dsh-nodejs.md)。
