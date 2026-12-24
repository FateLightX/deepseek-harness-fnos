<script>
  import { onMount } from 'svelte';
  import logo from '../../app/ui/images/icon_128.png';

  let status = $state(null);
  let release = $state(null);
  let job = $state({ busy: false });
  let checking = $state(false);
  let sending = $state(false);
  let disconnected = $state(false);
  let error = $state('');
  let timer;
  let alive = true;
  let stateRequest;
  const phases = {
    checking: '正在连接 GitHub', downloading: '正在下载', verifying: '校验 SHA-256',
    extracting: '正在解压并验证', restarting: '正在启动并检查服务', restoring: '正在恢复上一版本',
  };
  const dsh = $derived(status?.dsh);
  const resources = $derived(dsh?.resources);
  const healthy = $derived(dsh?.running && dsh.health === 'OK');
  const busy = $derived(job.busy || sending);
  const system = $derived(status?.system);
  const progress = $derived(job.total ? Math.min(100, Math.round(job.received * 100 / job.total)) : 0);
  const dependencies = $derived([
    { kind: 'node', name: 'Node.js', version: system?.nodeVersion },
    { kind: 'npm', name: 'npm', version: system?.npmVersion },
    { kind: 'bun', name: 'Bun', version: system?.bunVersion },
  ]);
  const ready = $derived(dependencies.every(item => item.version));

  function size(bytes) {
    if (!Number.isFinite(bytes)) return '—';
    if (bytes < 1048576) return Math.round(bytes / 1024) + ' KiB';
    return (bytes / 1048576).toFixed(1) + ' MiB';
  }

  async function api(route, body) {
    const response = await fetch(import.meta.env.BASE_URL + 'api/' + route, {
      method: body ? 'POST' : 'GET', cache: 'no-store',
      headers: { 'X-DSH-Console': '1', 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(35000),
    });
    if (!response.headers.get('content-type')?.includes('application/json')) throw Error('控制台服务暂时不可用');
    const result = await response.json();
    if (!response.ok) throw Error(result.err || result.error || '请求失败');
    return result;
  }

  async function load() {
    try {
      status = await api('status');
      disconnected = false;
    } catch {
      disconnected = true;
      status = null;
    }
  }

  async function check(force = false) {
    if (checking || busy) return;
    checking = true;
    error = '';
    try {
      release = await api('dsh/update/check' + (force ? '?refresh=1' : ''));
    } catch (cause) {
      release = null;
      error = cause.message;
    } finally {
      checking = false;
    }
  }

  async function poll() {
    if (stateRequest) return stateRequest;
    clearTimeout(timer);
    stateRequest = (async () => {
      try {
        const wasBusy = job.busy;
        job = await api('dsh/update/state');
        if (!job.busy && wasBusy) {
          await load();
          await check();
        }
      } catch {
        error = '无法读取更新进度，正在重试';
      } finally {
        stateRequest = null;
        if (alive) timer = setTimeout(poll, job.busy ? 900 : 5000);
      }
    })();
    return stateRequest;
  }

  async function perform(action) {
    if (sending || (job.busy && action !== 'update/stop')) return;
    if (action === 'rollback' && !confirm('回滚至 ' + status.previous + ' 并重启 dsh？')) return;
    sending = true;
    error = '';
    try {
      await stateRequest;
      job = await api('dsh/' + action, { tag: release?.releaseTag });
    } catch (cause) {
      error = cause.message;
    } finally {
      sending = false;
      await poll();
    }
  }

  onMount(() => {
    load();
    poll();
    check();
    const refresh = setInterval(load, 5000);
    return () => {
      alive = false;
      clearTimeout(timer);
      clearInterval(refresh);
    };
  });
</script>

{#snippet dependencyIcon(kind)}
  {#if kind === 'node'}
    <svg class="dep-icon" viewBox="0 0 32 32" aria-hidden="true">
      <path fill="#5FA04E" d="M16 2.5 27.7 9.25v13.5L16 29.5 4.3 22.75V9.25Z"/>
      <text x="16" y="20.5" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="11.5" font-weight="700" fill="#fff">JS</text>
    </svg>
  {:else if kind === 'npm'}
    <svg class="dep-icon" viewBox="0 0 32 32" aria-hidden="true">
      <rect x="3" y="5" width="26" height="22" rx="3" fill="#CB3837"/>
      <text x="16" y="21" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="10.5" font-weight="700" fill="#fff">npm</text>
    </svg>
  {:else}
    <svg class="dep-icon" viewBox="0 0 32 32" aria-hidden="true">
      <circle cx="16" cy="16" r="13" fill="#FBF0DF" stroke="#F6DEB5" stroke-width="1.5"/>
      <ellipse cx="11.5" cy="14" rx="1.5" ry="2.1" fill="#4A3420"/>
      <ellipse cx="20.5" cy="14" rx="1.5" ry="2.1" fill="#4A3420"/>
      <path d="M12 20c2.4 2 5.6 2 8 0" stroke="#4A3420" stroke-width="1.6" fill="none" stroke-linecap="round"/>
    </svg>
  {/if}
{/snippet}

<main class="mx-auto max-w-[1080px] px-4 pb-8 sm:px-7">
  <header class="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 py-5">
    <div class="flex items-center gap-3">
      <img src={logo} width="40" height="40" alt="" />
      <div>
        <h1 class="text-lg font-semibold tracking-tight">DeepSeek Harness</h1>
        <p class="muted">fnOS 控制台 {status?.fpkVersion ? '· v' + status.fpkVersion : ''}</p>
      </div>
    </div>
    {#if healthy}
      <a class="primary" href="/app/dsh" target="_blank" rel="noopener">打开 DeepSeek Harness ↗</a>
    {:else}
      <button class="primary" disabled>打开 DeepSeek Harness ↗</button>
    {/if}
  </header>
  {#if disconnected}<p class="warn mt-4" role="alert">控制台连接中断，正在重试</p>{/if}
  <div class="mt-5 grid gap-4 md:grid-cols-[1.2fr_1fr]">
    <section aria-labelledby="service">
      <div class="row">
        <h2 id="service">运行状态</h2>
        <span class={healthy ? 'good' : 'warn'}>
          {#if !status}{disconnected ? '离线' : '检测中'}
          {:else if !status.dshPkgVersion}待安装
          {:else if healthy}● 正常运行
          {:else}{dsh.running ? '服务未就绪' : '已停止'}{/if}
        </span>
      </div>
      <div class="row mt-4">
        <strong class="text-xl font-semibold">{status?.dshPkgVersion ? 'v' + status.dshPkgVersion : '—'}</strong>
        {#if status?.dshPkgVersion}
          <button disabled={busy} onclick={() => perform('restart')}>{dsh.running ? '重启 dsh' : '启动 dsh'}</button>
        {/if}
      </div>
      <dl class="mt-4 grid grid-cols-2 gap-6 border-y border-slate-200 py-4">
        <div><dt>架构</dt><dd>{system?.arch || '—'}</dd></div>
        <div><dt>运行时间</dt><dd>{dsh?.uptime || '—'}</dd></div>
      </dl>
      <dl class="mt-4 grid grid-cols-2 gap-6" aria-label="dsh 进程树资源占用">
        <div>
          <dt>CPU 占用</dt><dd>{Number.isFinite(resources?.cpuPercent) ? resources.cpuPercent.toFixed(1) + '%' : '—'}</dd>
          <div class="track" title="单核满载为 100%"><i style:width={Math.min(100, resources?.cpuPercent || 0) + '%'}></i></div>
        </div>
        <div>
          <dt>内存占用 · RSS</dt><dd>{size(resources?.memoryBytes)}</dd>
          <div class="track" title="dsh 进程树 RSS 占物理内存的比例"><i style:width={(resources?.memoryPercent || 0) + '%'}></i></div>
        </div>
      </dl>
    </section>
    <section aria-labelledby="updates" class="flex flex-col gap-4">
      <div class="row">
        <h2 id="updates">dsh 更新</h2>
        <button disabled={busy || checking} onclick={() => check(true)}>{checking ? '检查中…' : '检查更新'}</button>
      </div>
      <div class="update flex-1" aria-live="polite">
        {#if busy}
          <strong>{phases[job.phase] || '正在处理'}</strong>
          {#if job.phase === 'downloading'}
            <progress max="100" value={progress} aria-label="下载进度"></progress>
            <p>{progress}% · {size(job.received)} / {size(job.total)} · {size(job.speed)}/s</p>
            <button disabled={sending} onclick={() => perform('update/stop')}>取消下载</button>
          {/if}
        {:else if release?.available}
          <strong>v{release.latestVersion} · r{release.revision}</strong>
          <p>Linux x86_64 · {size(release.size)}</p>
          <button class="primary" disabled={checking || !status} onclick={() => perform('update')}>
            {status?.dshPkgVersion ? '立即更新' : '安装 dsh'}
          </button>
        {:else if checking}正在检查可用版本…
        {:else if release}<strong>已是最新版本</strong>
        {:else}<strong>暂时无法获取运行包</strong>{/if}
        {#if error || job.err}<p class="warn" role="alert">{error || job.err}</p>
        {:else if job.phase === 'done' && !busy}<p class="good">操作完成 · {job.version}</p>{/if}
      </div>
      {#if status?.previous}
        <button class="self-start" disabled={busy} onclick={() => perform('rollback')}>回滚至 {status.previous}</button>
      {/if}
    </section>
    <section class="md:col-span-2" aria-labelledby="deps">
      <div class="row">
        <h2 id="deps">系统依赖</h2>
        <span class={ready ? 'good' : 'warn'}>{system ? (ready ? '已就绪' : '缺少依赖') : '等待检测'}</span>
      </div>
      <div class="mt-4 grid gap-3 sm:grid-cols-3">
        {#each dependencies as dependency}
          <div class="row rounded-lg bg-slate-50 p-3">
            <div class="dep-name">
              {@render dependencyIcon(dependency.kind)}
              <strong>{dependency.name}</strong>
            </div>
            <span class={dependency.version ? 'good' : 'warn'}>
              {dependency.version ? 'v' + dependency.version : system ? '不可用' : '—'}
            </span>
          </div>
        {/each}
      </div>
    </section>
  </div>
</main>
