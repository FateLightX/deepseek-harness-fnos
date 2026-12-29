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
  let cleanupConfirm = $state(false);
  let timer;
  let alive = true;
  let stateRequest;

  const phases = {
    checking: '正在连接 GitHub',
    cleaning: '正在清理旧版本',
    downloading: '正在下载',
    verifying: '校验 SHA-256',
    extracting: '正在解压并验证',
    restarting: '正在启动并检查服务',
    restoring: '正在恢复上一版本',
  };
  const dsh = $derived(status?.dsh);
  const resources = $derived(dsh?.resources);
  const healthy = $derived(dsh?.running && dsh.health === 'OK');
  const busy = $derived(job.busy || sending);
  const system = $derived(status?.system);
  const progress = $derived(job.total ? Math.min(100, Math.round(job.received * 100 / job.total)) : 0);
  const cleanup = $derived(status?.cleanup || { count: 0, bytes: 0, versions: [] });
  const canCleanup = $derived((cleanup?.count || 0) > 0);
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
      method: body ? 'POST' : 'GET',
      cache: 'no-store',
      headers: { 'X-DSH-Console': '1', 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(35000),
    });
    if (!response.headers.get('content-type')?.includes('application/json')) {
      throw Error('控制台服务暂时不可用');
    }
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
      const route = action === 'update/stop' ? 'update/stop' : action;
      const body = action === 'update' ? { tag: release?.releaseTag } : {};
      job = await api('dsh/' + route, body);
    } catch (cause) {
      error = cause.message;
    } finally {
      sending = false;
      await poll();
    }
  }

  async function confirmCleanup() {
    cleanupConfirm = false;
    await perform('cleanup');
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

{#snippet metricIcon(kind)}
  {#if kind === 'arch'}
    <svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <rect x="7" y="7" width="10" height="10" rx="2"/><rect x="10" y="10" width="4" height="4" rx="1"/><path d="M9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4"/>
    </svg>
  {:else if kind === 'uptime'}
    <svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>
    </svg>
  {:else if kind === 'cpu'}
    <svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M3 12h4l2.2-6 4.6 12 2.2-6H21"/>
    </svg>
  {:else}
    <svg class="metric-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h10M7 14h6M6 18v3M10 18v3M14 18v3M18 18v3"/>
    </svg>
  {/if}
{/snippet}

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

{#snippet checkIcon()}
  <svg class="svg-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="m5 12 4.5 4.5L19 7"/>
  </svg>
{/snippet}

{#snippet arrowIcon()}
  <svg class="flow-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>
  </svg>
{/snippet}

{#snippet trashIcon()}
  <svg class="svg-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M4 7h16"/><path d="M9 7V4h6v3"/><path d="m6.5 7 .8 13h9.4l.8-13"/><path d="M10 11v5.5"/><path d="M14 11v5.5"/>
  </svg>
{/snippet}

{#snippet cleanupArea()}
  {#if canCleanup}
    {#if cleanupConfirm}
      <div class="cleanup-panel">
        <div class="cleanup-head">
          <div class="icon-badge danger">{@render trashIcon()}</div>
          <div>
            <div class="cleanup-title">确认清理旧运行包？</div>
            <p class="cleanup-desc">
              将删除 {cleanup.count} 个旧版本，释放约 {size(cleanup.bytes)}。当前版本会保留，清理后将无法回滚到旧版本。
            </p>
          </div>
        </div>
        <div class="cleanup-facts">
          <div><span>将删除</span><strong>{cleanup.count} 个旧运行包</strong></div>
          <div><span>保留</span><strong>当前版本</strong></div>
        </div>
        <div class="cleanup-actions">
          <button class="outline-btn" disabled={sending} onclick={() => (cleanupConfirm = false)}>取消</button>
          <button class="danger-btn" disabled={sending} onclick={confirmCleanup}>确认清理</button>
        </div>
      </div>
    {:else}
      <div class={busy ? 'cleanup-block is-disabled' : 'cleanup-block'}>
        <div class="icon-badge">{@render trashIcon()}</div>
        <div class="cleanup-content">
          <div class="cleanup-title">清理旧版本</div>
          <div class="cleanup-desc">保留当前版本 · {cleanup.count} 个旧版本 · 可释放 {size(cleanup.bytes)}</div>
        </div>
        <button class="outline-btn small" disabled={busy} onclick={() => (cleanupConfirm = true)}>清理</button>
      </div>
    {/if}
  {/if}
{/snippet}

<main class="console-page">
  <header class="console-header">
    <div class="brand">
      <img class="brand-logo" src={logo} alt="" />
      <div>
        <h1>DeepSeek Harness</h1>
        <p>fnOS 控制台 {status?.fpkVersion ? '· v' + status.fpkVersion : ''}</p>
      </div>
    </div>
    {#if healthy}
      <a class="primary-btn small" href="/app/dsh" target="_blank" rel="noopener">打开 DeepSeek Harness ↗</a>
    {:else}
      <button class="primary-btn small" disabled>打开 DeepSeek Harness ↗</button>
    {/if}
  </header>

  {#if disconnected}
    <p class="warn alert" role="alert">控制台连接中断，正在重试</p>
  {/if}

  <div class="console-grid">
    <section class="panel status-panel" aria-labelledby="service">
      <div class="panel-head">
        <h2 id="service">运行状态</h2>
        <span class={healthy ? 'status-good' : 'status-warn'}>
          {#if !status}{disconnected ? '离线' : '检测中'}
          {:else if !status.dshPkgVersion}待安装
          {:else if healthy}● 正常运行
          {:else}{dsh.running ? '服务未就绪' : '已停止'}{/if}
        </span>
      </div>
      <div class="status-version">
        <strong>{status?.dshPkgVersion ? 'v' + status.dshPkgVersion : '—'}</strong>
        {#if status?.dshPkgVersion}
          <button class="outline-btn small" disabled={busy} onclick={() => perform('restart')}>
            {dsh.running ? '重启 dsh' : '启动 dsh'}
          </button>
        {/if}
      </div>
      <div class="status-metrics">
        <div class="metric">
          <div class="metric-label">{@render metricIcon('arch')}架构</div>
          <div class="metric-value">{system?.arch || '—'}</div>
        </div>
        <div class="metric">
          <div class="metric-label">{@render metricIcon('uptime')}运行时间</div>
          <div class="metric-value">{dsh?.uptime || '—'}</div>
        </div>
        <div class="metric">
          <div class="metric-label">{@render metricIcon('cpu')}CPU 占用</div>
          <div class="metric-value">{Number.isFinite(resources?.cpuPercent) ? resources.cpuPercent.toFixed(1) + '%' : '—'}</div>
          <div class="meter" title="单核满载为 100%"><i style:width={Math.min(100, resources?.cpuPercent || 0) + '%'}></i></div>
        </div>
        <div class="metric">
          <div class="metric-label">{@render metricIcon('memory')}内存占用 · RSS</div>
          <div class="metric-value">{size(resources?.memoryBytes)}</div>
          <div class="meter" title="dsh 进程树 RSS 占物理内存的比例"><i style:width={(resources?.memoryPercent || 0) + '%'}></i></div>
        </div>
      </div>
    </section>

    <section class="panel update-card" aria-labelledby="updates">
      <div class="panel-head">
        <div>
          <div class="overline">运行包管理</div>
          <h2 id="updates">dsh 更新</h2>
        </div>
        <button class="icon-btn" disabled={busy || checking} onclick={() => check(true)}>
          <svg class="svg-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M20 11a8 8 0 0 0-14.2-4.8L4 8"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.2 4.8L20 16"/><path d="M20 20v-4h-4"/>
          </svg>
          {checking ? '检查中…' : '检查更新'}
        </button>
      </div>

      <div class="update-body">
        {#if job.busy}
          {#if job.phase === 'downloading'}
            <div class="update-hero update-downloading">
              <div class="hero-head">
                <div>
                  <div class="overline">正在更新</div>
                  <div class="version-line">
                    <strong>v{release?.latestVersion || ''}</strong>
                    {#if release?.revision}<span class="release-badge">r{release.revision}</span>{/if}
                  </div>
                </div>
                <span class="status-pill">{progress}%</span>
              </div>
              <div class="progress-track"><span style:width={progress + '%'}></span></div>
              <div class="progress-meta">
                <span>{size(job.received)} / {size(job.total)}</span>
                <span>{size(job.speed)}/s</span>
                <button class="cancel-link" disabled={sending} onclick={() => perform('update/stop')}>取消下载</button>
              </div>
            </div>
          {:else}
            <div class="update-hero update-downloading">
              <div class="overline">{job.phase === 'cleaning' ? '清理旧版本' : '正在处理'}</div>
              <div class="hero-note">{phases[job.phase] || '正在处理'}</div>
            </div>
          {/if}
          {@render cleanupArea()}
        {:else if release?.available}
          <div class="update-hero update-available">
            <div class="hero-head">
              <div>
                <div class="overline">发现新版本</div>
                <div class="version-flow">
                  {#if status?.dshPkgVersion}<span class="version-muted">v{status.dshPkgVersion}</span>{@render arrowIcon()}{/if}
                  <strong class="version-target">v{release.latestVersion}</strong>
                  <span class="release-badge">r{release.revision}</span>
                </div>
              </div>
              <span class="status-pill">可更新</span>
            </div>
            <div class="meta-row">
              <span class="meta-chip">Linux x86_64</span>
              <span class="meta-chip">{size(release.size)}</span>
              <span class="meta-chip">SHA-256 校验</span>
            </div>
          </div>
          {#if !status?.dshPkgVersion}
            <div class="update-actions">
              <button class="primary-btn" disabled={checking || sending} onclick={() => perform('update')}>安装 dsh</button>
            </div>
          {:else}
            <div class="update-actions">
              <button class="primary-btn" disabled={checking || sending} onclick={() => perform('update')}>更新</button>
            </div>
          {/if}
          {@render cleanupArea()}
        {:else if status?.dshPkgVersion}
          <div class="update-hero update-current">
            <div class="hero-head">
              <div>
                <div class="overline">当前运行包</div>
                <div class="version-line">
                  <strong>v{status.dshPkgVersion}</strong>
                  <span class="status-pill good-pill">{@render checkIcon()}{release ? '已是最新' : '已安装'}</span>
                </div>
              </div>
            </div>
            <div class="meta-row">
              <span class="meta-chip">Linux x86_64</span>
              <span class="meta-chip">SHA-256 已校验</span>
              {#if status.previous}<span class="meta-chip">上一版本 v{status.previous}</span>{/if}
            </div>
          </div>
          <div class="update-actions version-actions">
            <span class="action-note">{@render checkIcon()}{release ? '已安装最新运行包' : '当前运行包已就绪'}</span>
            {#if status.previous}
              <button class="outline-btn small" disabled={busy} onclick={() => perform('rollback')}>回滚至 v{status.previous}</button>
            {/if}
          </div>
          {@render cleanupArea()}
        {:else}
          <div class="update-hero update-downloading">
            <div class="overline">等待安装</div>
            <div class="hero-note">{checking ? '正在检查可用版本…' : '尚未安装 dsh 运行包'}</div>
          </div>
          {@render cleanupArea()}
        {/if}

        {#if error || job.err}<p class="warn alert" role="alert">{error || job.err}</p>{/if}
        {#if job.phase === 'done' && !job.busy}
          {#if job.count !== undefined}
            <p class="good result-note">已清理 {job.count} 个旧运行包 · 释放 {size(job.bytes)}</p>
          {:else if job.version}
            <p class="good result-note">操作完成 · v{job.version}</p>
          {/if}
        {/if}
      </div>
    </section>

    <section class="panel deps-panel" aria-labelledby="deps">
      <div class="panel-head">
        <h2 id="deps">系统依赖</h2>
        <span class={ready ? 'status-ready' : 'status-warn'}>{system ? (ready ? '已就绪' : '缺少依赖') : '等待检测'}</span>
      </div>
      <div class="deps-grid">
        {#each dependencies as dependency}
          <div class="dep-row">
            <div class="dep-name">
              {@render dependencyIcon(dependency.kind)}
              <strong>{dependency.name}</strong>
            </div>
            <span class={dependency.version ? 'dep-version' : 'status-warn'}>
              {dependency.version ? 'v' + dependency.version : system ? '不可用' : '—'}
            </span>
          </div>
        {/each}
      </div>
    </section>
  </div>
</main>
