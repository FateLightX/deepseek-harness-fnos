#!/usr/bin/env node
// fnOS 单页控制台。仅通过应用私有 Unix socket 接收网关请求。
'use strict';
const fs = require('node:fs');
const http = require('node:http');
const net = require('node:net');
const path = require('node:path');
const { execFile, spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { promisify } = require('node:util');
const { sampleTree } = require('./process-tree.js');
const execFileAsync = promisify(execFile);

const DATA_DIR = process.env.DATA_DIR || process.env.TRIM_PKGVAR || '/var/apps/dsh/var';
const APP_DIR = process.env.APP_DIR || '/var/apps/dsh';
const CRED_DIR = path.join(DATA_DIR, 'dsh_home');
const DASH_SOCKET = path.join(DATA_DIR, 'console.sock');
const DSH_PORT = process.env.DSH_PORT || '28000';
const MANIFEST = process.env.MANIFEST || path.join(APP_DIR, 'manifest');
const NODE_BIN = process.execPath;
const activeServer = path.join(DATA_DIR, 'releases/current/server');
const CONSOLE_DIR = ['target/ui/console', 'ui/console', 'app/ui/console']
  .map(dir => path.join(APP_DIR, dir))
  .find(dir => fs.existsSync(path.join(dir, 'index.html')));
const STATIC_TYPES = { '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png', '.woff2': 'font/woff2' };

function manifestField(k) {
  try {
    const m = fs.readFileSync(MANIFEST, "utf8");
    const l = m.split("\n").find(l => l.startsWith(k));
    return l ? l.split("=").slice(1).join("=").trim() : "";
  } catch { return ""; }
}
function pidAlive(pid) {
  try { process.kill(Number(pid), 0); return true; } catch { return false; }
}

function readProxyConf() {
  try {
    const f = path.join(CRED_DIR, "proxy.conf");
    const line = fs.readFileSync(f, "utf8").split("\n").find(l => l.startsWith("PROXY="));
    if (line) { const v = line.slice(6).trim(); if (/^https?:\/\/.+/.test(v)) return v; }
  } catch {}
  return null;
}

function installedDshVersion() {
  try {
    const file = path.join(activeServer, 'node_modules/@deepseek-ai/dsh/package.json');
    return JSON.parse(fs.readFileSync(file, 'utf8')).version;
  } catch { return null; }
}

// 进程运行时间: Linux 直接读 /proc (零进程 fork), 其他平台回退异步 ps
async function processUptime(pid) {
  const n = Number(pid);
  if (!Number.isInteger(n) || n <= 0) return "";
  if (process.platform === "linux") {
    try {
      const [statStr, upStr] = await Promise.all([
        fs.promises.readFile(`/proc/${n}/stat`, "utf8"),
        fs.promises.readFile("/proc/uptime", "utf8"),
      ]);
      const closeIdx = statStr.lastIndexOf(")");
      if (closeIdx > 0) {
        const fields = statStr.slice(closeIdx + 2).trim().split(/\s+/);
        // fields[19] = starttime (第 22 列, clock ticks; Linux x86_64 固定 100Hz)
        const startTicks = Number(fields[19]);
        const sysUp = parseFloat(upStr.split(/\s+/)[0]);
        if (Number.isFinite(startTicks) && Number.isFinite(sysUp)) {
          const secs = Math.max(0, Math.floor(sysUp - startTicks / 100));
          const days = Math.floor(secs / 86400);
          const hrs = Math.floor((secs % 86400) / 3600);
          const mins = Math.floor((secs % 3600) / 60);
          const rem = secs % 60;
          const pad = v => String(v).padStart(2, "0");
          if (days > 0) return `${days}-${pad(hrs)}:${pad(mins)}:${pad(rem)}`;
          if (hrs > 0) return `${pad(hrs)}:${pad(mins)}:${pad(rem)}`;
          return `${pad(mins)}:${pad(rem)}`;
        }
      }
    } catch {}
  }
  try {
    const { stdout } = await execFileAsync("ps", ["-o", "etime=", "-p", String(n)], { timeout: 3000 });
    return stdout.trim();
  } catch { return ""; }
}
let dependencyCheck;
function dependencies() {
  if (dependencyCheck && Date.now() < dependencyCheck.expires) return dependencyCheck.result;
  const version = async bin => {
    try {
      const result = await execFileAsync(bin, ['--version'], { timeout: 5000 });
      return result.stdout.trim();
    } catch { return null; }
  };
  const result = Promise.all([
    version(path.join(path.dirname(NODE_BIN), 'npm')),
    version('/var/apps/bunjs/target/bin/bun'),
  ]).then(([npmVersion, bunVersion]) => ({
    nodeVersion: process.versions.node, nodePath: NODE_BIN, npmVersion, bunVersion,
    arch: process.arch === 'x64' ? 'x86_64' : process.arch,
  }));
  dependencyCheck = { result, expires: Date.now() + 60000 };
  return result;
}

function dshPid() {
  try {
    const pid = fs.readFileSync(path.join(DATA_DIR, 'dsh.pid'), 'utf8').trim();
    if (!/^[1-9]\d*$/.test(pid) || !pidAlive(pid)) return '';
    if (process.platform === 'linux') {
      const args = fs.readFileSync('/proc/' + pid + '/cmdline', 'utf8');
      if (!args.includes('@deepseek-ai/dsh/lib/bin.js')) return '';
    }
    return pid;
  } catch { return ''; }
}

function checkHealth() {
  return new Promise(resolve => {
    const request = http.get({
      host: '127.0.0.1', port: DSH_PORT, path: '/', signal: AbortSignal.timeout(3000),
    }, response => {
      response.resume();
      resolve(response.statusCode === 200);
    });
    request.on('error', () => resolve(false));
  });
}

async function apiStatus() {
  const pid = dshPid();
  const [uptime, resources, healthy, system, cleanup] = await Promise.all([
    pid ? processUptime(pid) : '',
    pid ? sampleTree(Number(pid)) : null,
    pid ? checkHealth() : false,
    dependencies(),
    cleanupInfo(),
  ]);
  const running = Boolean(pid && pid === dshPid());
  let previous = null;
  try { previous = fs.readlinkSync(path.join(DATA_DIR, 'releases/previous')); } catch {}
  return {
    fpkVersion: manifestField('version'), dshPkgVersion: installedDshVersion(), previous, system,
    cleanup,
    dsh: {
      running, pid: running ? pid : '', uptime: running ? uptime : '',
      resources: running ? resources : null,
      health: running && healthy ? 'OK' : '不可达',
    },
  };
}

const PROXY_KEYS = ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"];

// 面板子进程所需的完整环境: cmd/main 依赖 TRIM_PKGVAR 推导 DATA_DIR, 面板可能是被
// 显式 DATA_DIR 启动而未继承, 统一在这里补齐, 避免子进程写到错误路径.
// 同时严格以最新的 proxy.conf 为准同步代理变量 (issue #14: 清空代理后不继承旧代理环境变量).
function childEnv() {
  const env = { ...process.env, DATA_DIR, APP_DIR, DSH_HOME: CRED_DIR };
  env.TRIM_PKGVAR = DATA_DIR;
  env.TRIM_APPDEST = APP_DIR;
  env.TRIM_SERVICE_PORT = String(DSH_PORT);
  env.NODE_BIN = NODE_BIN;
  const curProxy = readProxyConf();
  if (curProxy) {
    for (const k of PROXY_KEYS) env[k] = curProxy;
  } else {
    for (const k of PROXY_KEYS) delete env[k];
  }
  return env;
}

const payloadTool = path.join(__dirname, 'payload.py');
let payloadJob = null;
let payloadState = { busy: false, phase: 'idle' };
let releaseCheck;
let releaseResult;
let cleanupCheck;

function cleanupInfo() {
  if (cleanupCheck && Date.now() < cleanupCheck.expires) return cleanupCheck.result;
  const result = execFileAsync('python3', [payloadTool, 'cleanup-info'], { env: childEnv(), timeout: 10000 })
    .then(({ stdout }) => JSON.parse(stdout))
    .catch(() => ({ count: 0, bytes: 0, versions: [] }));
  cleanupCheck = { result, expires: Date.now() + 30000 };
  return result;
}

async function dshUpdateCheck(force = false) {
  if (releaseCheck) return releaseCheck;
  if (!force && releaseResult && Date.now() < releaseResult.expires) return releaseResult.data;
  releaseCheck = execFileAsync('python3', [payloadTool, 'check'], { env: childEnv(), timeout: 30000 })
    .then(({ stdout }) => {
      const data = JSON.parse(stdout);
      releaseResult = { data, expires: Date.now() + 300000 };
      return data;
    }).catch(error => {
      const err = error.stderr?.trim().split('\n').pop() || '无法检查 GitHub 运行包，请检查网络或代理';
      return { ok: false, err };
    }).finally(() => { releaseCheck = null; });
  return releaseCheck;
}

// HTTP 请求只派发任务。浏览器断开时下载、切换和恢复由同一工作进程继续执行。
function runPayload(action, tag) {
  if (payloadJob) throw new Error('已有任务正在运行');
  const args = [payloadTool, action];
  if (tag) args.push(tag);
  const worker = spawn('python3', args, { env: childEnv(), stdio: ['ignore', 'pipe', 'pipe'] });
  payloadJob = worker;
  payloadState = {
    busy: true,
    phase: action === 'install' ? 'checking' : action === 'cleanup' ? 'cleaning' : 'restarting',
  };
  let diagnostic = '';
  const lines = createInterface({ input: worker.stdout });
  lines.on('line', line => {
    try {
      const event = JSON.parse(line);
      payloadState = { ...payloadState, ...event, busy: true };
    } catch { console.error('运行包状态格式错误'); }
  });
  worker.stderr.setEncoding('utf8');
  worker.stderr.on('data', chunk => { diagnostic = (diagnostic + chunk).slice(-2048); });
  return new Promise(resolve => {
    worker.once('error', error => { diagnostic = error.message; });
    worker.once('close', code => {
      const ok = code === 0 && payloadState.phase === 'done';
      const err = ok ? '' : diagnostic.trim().split('\n').pop() || '任务已中止';
      payloadState = { ...payloadState, busy: false, ok, phase: ok ? 'done' : 'failed', err };
      console.log(new Date().toISOString(), action, ok ? payloadState.version : err);
      releaseResult = null;
      cleanupCheck = null;
      payloadJob = null;
      resolve(payloadState);
    });
  });
}

// 沿用已配置的更新时间，仅更新 dsh 运行包。

const AUTO_UPD_CONF = path.join(DATA_DIR, 'auto-update.conf');
function readAutoUpd() {
  const def = { enabled: false, hour: 3, minute: 30, lastRun: 0, lastResult: "" };
  try { return Object.assign(def, JSON.parse(fs.readFileSync(AUTO_UPD_CONF, "utf8"))); } catch { return def; }
}
function writeAutoUpd(cfg) {
  const temp = AUTO_UPD_CONF + '.tmp-' + process.pid;
  fs.writeFileSync(temp, JSON.stringify(cfg), { mode: 0o600 });
  fs.renameSync(temp, AUTO_UPD_CONF);
}
let autoUpdRunning = false;

async function autoUpdateTick() {
  const cfg = readAutoUpd();
  if (!cfg.enabled || autoUpdRunning || payloadJob) return; // 手动下载在途时避让
  const slot = new Date(); slot.setHours(cfg.hour, cfg.minute, 0, 0);
  const now = Date.now();
  if (now < slot.getTime() || cfg.lastRun >= slot.getTime()) return; // 未到点 / 本档已执行 (lastRun 持久化, 面板重启不重复跑)
  autoUpdRunning = true;
  let result;
  try {
    const check = await dshUpdateCheck(true);
    if (!check.ok) result = check.err;
    else if (!check.available) result = 'dsh 已是最新版本';
    else {
      const job = await runPayload('install', check.releaseTag);
      result = job.ok ? 'dsh 已更新至 ' + job.version : job.err;
    }
  } catch (e) { result = "执行异常: " + (String(e && e.message || e)); }
  const c2 = readAutoUpd();
  c2.lastRun = now; c2.lastResult = result;
  try { writeAutoUpd(c2); } finally { autoUpdRunning = false; }
  console.log(`[${new Date().toISOString()}] dashboard: auto-update ${slot.toLocaleString()} → ${result}`);
}
setInterval(() => { autoUpdateTick().catch(e => console.error(`[${new Date().toISOString()}] dashboard: auto-update tick ${e.message}`)); }, 60000);

const actions = new Map([
  ['/api/dsh/update', 'install'],
  ['/api/dsh/cleanup', 'cleanup'],
  ['/api/dsh/rollback', 'rollback'],
  ['/api/dsh/restart', 'restart'],
]);

const server = http.createServer(async (req, res) => {
  function send(code, data, type) {
    const body = type ? data : JSON.stringify(data);
    res.writeHead(code, {
      'Content-Type': type || 'application/json; charset=utf-8',
      'Content-Length': Buffer.byteLength(body),
      'Cache-Control': 'no-store',
    });
    res.end(body);
  }

  try {
    const url = new URL(req.url, 'http://localhost');
    const route = url.pathname;
    if (req.headers.host !== 'localhost' || req.headers['x-dsh-console'] !== '1') {
      return send(403, { err: '请通过 fnOS 控制台访问' });
    }
    if (req.method === 'GET' || req.method === 'HEAD') {
      if (route === '/') {
        if (!CONSOLE_DIR) return send(503, '控制台资源缺失，请重新构建 FPK', 'text/plain; charset=utf-8');
        const index = await fs.promises.readFile(path.join(CONSOLE_DIR, 'index.html'));
        return send(200, index, 'text/html; charset=utf-8');
      }
      if (CONSOLE_DIR && /^\/assets\/[\w.-]+\.(js|css|png|woff2)$/.test(route)) {
        const file = path.join(CONSOLE_DIR, route.slice(1));
        if (!fs.existsSync(file)) return send(404, { err: '资源不存在' });
        return send(200, await fs.promises.readFile(file), STATIC_TYPES[path.extname(file)]);
      }
      if (route === '/api/status') return send(200, await apiStatus());
      if (route === '/api/dsh/update/state') return send(200, payloadState);
      if (route === '/api/dsh/update/check') {
        const result = await dshUpdateCheck(url.searchParams.get('refresh') === '1');
        return send(result.ok ? 200 : 502, result);
      }
      return send(404, { err: '请求路径无效' });
    }
    if (req.method !== 'POST') return send(405, { err: '请求方法无效' });
    if (!/^application\/json\b/i.test(req.headers['content-type'] || '')) {
      return send(415, { err: '需要 JSON 请求' });
    }
    let raw = '';
    for await (const chunk of req) {
      raw += chunk;
      if (raw.length > 4096) return send(413, { err: '请求过长' });
    }
    let body;
    try { body = JSON.parse(raw || '{}'); }
    catch { return send(400, { err: '请求格式无效' }); }
    if (route === '/api/dsh/update/stop') {
      if (payloadJob && payloadState.phase === 'downloading') payloadJob.kill('SIGTERM');
      return send(200, payloadState);
    }
    const action = actions.get(route);
    if (!action) return send(404, { err: '请求路径无效' });
    if (payloadJob) return send(409, { err: '已有任务正在运行' });
    if (action === 'install' && (!body?.tag || body.tag !== releaseResult?.data.releaseTag)) {
      return send(409, { err: '请重新检查可用版本' });
    }
    runPayload(action, action === 'install' ? body.tag : null);
    return send(202, payloadState);
  } catch (error) {
    console.error('控制台请求失败', error.code || error.name);
    return send(500, { err: '控制台请求失败' });
  }
});

// 仅在旧进程异常退出留下套接字时清理，避免误删文件或抢占正在使用的地址。
function listen(retry) {
  const onError = error => {
    if (!retry || error.code !== 'EADDRINUSE') throw error;
    const existing = fs.lstatSync(DASH_SOCKET);
    if (!existing.isSocket() || existing.uid !== process.getuid()) throw error;
    const probe = net.createConnection(DASH_SOCKET);
    probe.once('connect', () => {
      probe.destroy();
      throw error;
    });
    probe.once('error', failure => {
      if (failure.code !== 'ECONNREFUSED' || fs.lstatSync(DASH_SOCKET).ino !== existing.ino) throw failure;
      fs.unlinkSync(DASH_SOCKET);
      listen(false);
    });
  };
  server.once('error', onError);
  server.listen(DASH_SOCKET);
}
server.once('listening', () => {
  fs.chmodSync(DASH_SOCKET, 0o600);
  console.log('fnOS 控制台已启动', DASH_SOCKET);
});
listen(true);
process.once('SIGTERM', () => {
  server.close(() => process.exit(0));
  server.closeAllConnections();
});
