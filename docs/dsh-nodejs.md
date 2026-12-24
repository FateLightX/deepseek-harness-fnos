# fnOS Node.js 26

主包通过 `nodejs_v26:bunjs` 声明系统依赖。`cmd/runtime_env.sh` 选用 `/var/apps/nodejs_v26/target/bin/node`，要求 x64 和 Node.js 26.13.1 及以上的 26.x 版本。启动时将同目录的 npm、npx 加入 PATH，并加载同包的 libatomic。

`cmd/main` 使用 `@appdata/dsh/releases/current/server/node_modules/@deepseek-ai/dsh/lib/bin.js` 启动服务。Corepack 来自运行包。首次使用指定版本的 pnpm 或 yarn 可能需要网络。工作区位置由 `workspace.active` 记录。

在 NAS 上验证系统运行环境可执行以下命令。

```bash
export PATH="/var/apps/nodejs_v26/target/bin:$PATH"
node -p 'process.execPath + " " + process.version + " " + process.arch'
npm --version
npx --version
```

详见 [运行包构建和升级](packaging-fpk.md) 与 [Agent 命令](dsh-nodejs-commands.md)。
