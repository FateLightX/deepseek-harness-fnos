'use strict';
const fs = require('node:fs/promises');
const { performance } = require('node:perf_hooks');
const { setTimeout: delay } = require('node:timers/promises');

// Linux x86_64 的 /proc/stat 时钟刻度为 100 Hz，基础页为 4096 字节。
async function snapshot(root) {
  const procs = new Map();
  const children = new Map();
  const names = (await fs.readdir('/proc')).filter(name => /^\d+$/.test(name));
  for (let i = 0; i < names.length; i += 32) {
    await Promise.all(names.slice(i, i + 32).map(async name => {
      let stat;
      try { stat = await fs.readFile('/proc/' + name + '/stat', 'utf8'); }
      catch { return; } // 采样过程中进程可能退出
      const fields = stat.slice(stat.lastIndexOf(')') + 2).trim().split(/\s+/);
      const pid = Number(name);
      const parent = Number(fields[1]);
      if (!children.has(parent)) children.set(parent, []);
      children.get(parent).push(pid);
      procs.set(pid, {
        start: fields[19], ticks: Number(fields[11]) + Number(fields[12]),
        rss: Math.max(0, Number(fields[21])) * 4096,
      });
    }));
  }
  if (!procs.has(root)) return null;
  const tree = new Map();
  const queue = [root];
  for (const pid of queue) {
    if (tree.has(pid)) continue;
    tree.set(pid, procs.get(pid));
    queue.push(...(children.get(pid) || []));
  }
  return { tree, time: performance.now() };
}

let previous;
let sampling;
async function sampleTree(pid) {
  if (process.platform !== 'linux') return null;
  if (sampling) return sampling.pid === pid ? sampling.promise : null;
  const promise = (async () => {
    let before = previous;
    if (!before?.tree.has(pid) || performance.now() - before.time > 15000) {
      before = await snapshot(pid);
      await delay(300);
    }
    const after = await snapshot(pid);
    previous = after;
    if (!before || !after || before.tree.get(pid).start !== after.tree.get(pid).start) return null;
    let ticks = 0;
    let memoryBytes = 0;
    for (const [id, proc] of after.tree) {
      const old = before.tree.get(id);
      if (old?.start === proc.start) ticks += Math.max(0, proc.ticks - old.ticks);
      memoryBytes += proc.rss;
    }
    const cpuPercent = Number((ticks * 1000 / (after.time - before.time)).toFixed(1));
    const memoryPercent = Math.min(100, 100 * memoryBytes / require('node:os').totalmem());
    return { cpuPercent, memoryBytes, memoryPercent, processCount: after.tree.size };
  })().catch(() => null).finally(() => { sampling = null; });
  sampling = { pid, promise };
  return promise;
}
module.exports = { sampleTree };
