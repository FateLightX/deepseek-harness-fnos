#!/usr/bin/env python3
"""CI 和 fnOS 共用运行包校验及版本目录约定。"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import pwd
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

REPO = 'FateLightX/deepseek-harness-fnos'
RELEASES_API = 'https://api.github.com/repos/' + REPO + '/releases?per_page=100'
TOKEN_FILE = 'github.token'
TOKEN_PATTERN = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,511}')
VERSION = re.compile(r'(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?')
TAG = re.compile(r'runtime-v(?P<version>' + VERSION.pattern + r')-r(?P<revision>[1-9]\d*)')
ENTRY = Path('node_modules/@deepseek-ai/dsh/lib/bin.js')
COREPACK = Path('node_modules/corepack')
MAX_DOWNLOAD = 600 * 1024**2
MAX_EXPANDED = 3 * 1024**3
MAIN = Path(__file__).resolve().with_name('main')


def version_key(version, revision):
    match = VERSION.fullmatch(version)
    if not match or len(version) > 64 or type(revision) is not int or revision < 0:
        raise ValueError('无效的 dsh 版本或修订号')
    major, minor, patch, rc = match.groups()
    return int(major), int(minor), int(patch), rc is None, int(rc or 0), revision


def digest(file):
    sha = hashlib.sha256()
    with file.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024**2), b''):
            sha.update(chunk)
    return sha.hexdigest()


def read_json(file):
    return json.loads(file.read_text(encoding='utf-8'))


def metadata(server, revision):
    package = read_json(server / ENTRY.parent.parent / 'package.json')
    version_key(package['version'], revision)
    corepack = read_json(server / COREPACK / 'package.json')
    return dict(schema=1, app='dsh', arch='x86_64', platform='linux', node_major=26,
                dsh_version=package['version'], revision=revision, corepack_version=corepack['version'],
                package_lock_sha256=digest(server / 'package-lock.json'))


def verify(root, version, revision):
    server = root / 'server'
    info = read_json(root / 'payload.json')
    expected = metadata(server, revision)
    if expected['dsh_version'] != version or any(info.get(k) != v for k, v in expected.items()):
        raise ValueError('运行包版本、架构或锁文件校验失败')
    deps = read_json(server / 'package.json')['dependencies']
    locked = read_json(server / 'package-lock.json')['packages']
    for package, wanted in [('@deepseek-ai/dsh', version), ('corepack', info['corepack_version'])]:
        if deps[package] != wanted or locked['node_modules/' + package]['version'] != wanted:
            raise ValueError('依赖版本不匹配 ' + package)
    if (server / 'runtime').exists():
        raise ValueError('运行包包含额外的 Node.js')
    for item in [ENTRY, COREPACK / 'dist/corepack.js', COREPACK / 'shims/pnpm', COREPACK / 'shims/yarn',
                 Path('node_modules/@deepseek-ai/dsh-web-frontend/dist/index.html')]:
        file = server / item
        if not file.is_file() or not file.stat().st_size:
            raise ValueError('运行包缺少 ' + str(item))
    return info


def extract(archive, root):
    # 逐条限制类型、路径和解压大小，只向本次新建的目录写入。
    total = 0
    with tarfile.open(archive, 'r|gz') as tar:
        for count, item in enumerate(tar, 1):
            name = Path(item.name)
            if name == Path('.') and item.isdir():
                continue
            if (not name.parts or name.parts[0] not in ('payload.json', 'server') or
                    '..' in name.parts or name.is_absolute() or '\\' in item.name or
                    not (item.isdir() or item.isfile()) or item.size < 0):
                raise ValueError('运行包包含非法路径、链接或特殊文件')
            total += item.size
            if count > 200000 or total > MAX_EXPANDED:
                raise ValueError('运行包解压超过上限')
            dest = root / name
            if item.isdir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(item) as src, dest.open('xb') as out:
                shutil.copyfileobj(src, out, 256 * 1024)
            dest.chmod(0o755 if item.mode & 0o111 else 0o644)


def emit(phase, **values):
    print(json.dumps(dict(phase=phase, **values), ensure_ascii=False), flush=True)


class GithubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urllib.parse.urlsplit(newurl)
        if url.scheme != 'https' or url.hostname not in ('github.com', 'release-assets.githubusercontent.com',
                                                          'objects.githubusercontent.com', 'github-releases.githubusercontent.com'):
            raise ValueError('下载地址不属于 GitHub Release')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def configure_token(data, value):
    value = value.strip(' \t')
    if not value:
        return
    dest = data / TOKEN_FILE
    if value == '-':
        dest.unlink(missing_ok=True)
        return
    if not TOKEN_PATTERN.fullmatch(value):
        raise ValueError('GitHub 令牌格式无效，请只填写令牌本身')
    # 使用同目录临时文件，写入失败时原配置仍可用。
    with tempfile.NamedTemporaryFile(dir=data, prefix='.github-token-', delete=False) as tmp:
        try:
            os.fchmod(tmp.fileno(), 0o600)
            tmp.write(value.encode('ascii'))
            tmp.flush()
            if os.geteuid() == 0:
                account = pwd.getpwnam('dsh')
                os.fchown(tmp.fileno(), account.pw_uid, account.pw_gid)
            os.fsync(tmp.fileno())
            os.replace(tmp.name, dest)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def update_token():
    data = os.environ.get('TRIM_PKGVAR')
    if not data:
        return None
    try:
        fd = os.open(Path(data) / TOKEN_FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as stream:
        raw = stream.read(513)
    if not raw.isascii() or not TOKEN_PATTERN.fullmatch(raw.decode('ascii')):
        raise ValueError('已保存的 GitHub 令牌格式无效，请在运行设置中重新填写')
    return raw.decode('ascii')


def github(url, timeout=15):
    opener = urllib.request.build_opener(GithubRedirect())
    request = urllib.request.Request(url, headers={'User-Agent': 'dsh-fnos'})
    if url == RELEASES_API:
        token = update_token()
        if token:
            # urllib 跟随重定向时不会复制此请求头。附件始终使用公开下载地址。
            request.add_unredirected_header('Authorization', 'Bearer ' + token)
    try:
        return opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        if url != RELEASES_API:
            raise
        with error:
            if error.code == 401:
                raise RuntimeError('GitHub 令牌无效或已过期，请在运行设置中更新或清除') from None
            if error.code in (403, 429):
                limited = (error.code == 429 or error.headers.get('X-RateLimit-Remaining') == '0'
                           or error.headers.get('Retry-After') or 'rate limit' in str(error.reason).lower()
                           or b'rate limit' in error.read(4096).lower())
                if limited:
                    hint = '请稍后重试' if token else '请在运行设置中填写 GitHub 令牌，或稍后重试'
                    raise RuntimeError('GitHub API 已限流，' + hint) from None
                raise RuntimeError('GitHub 拒绝读取发布信息，请检查令牌的公开仓库读取权限') from None
        raise


def latest_release():
    with github(RELEASES_API) as response:
        releases = json.loads(response.read(8 * 1024**2))
    candidates = []
    for release in releases:
        tag = release.get('tag_name', '')
        match = TAG.fullmatch(tag)
        if not match or release.get('draft'):
            continue
        version, revision = match['version'], int(match['revision'])
        name = 'dsh-payload-' + version + '-x86.tar.gz'
        assets = {a['name']: a for a in release['assets'] if a['state'] == 'uploaded'}
        if name in assets and name + '.sha256' in assets:
            size = assets[name]['size']
            if 0 < size <= MAX_DOWNLOAD:
                candidates.append((version_key(version, revision), dict(version=version, revision=revision,
                                    name=name, tag=tag, size=size, digest=assets[name].get('digest'))))
    if not candidates:
        raise ValueError('GitHub 暂无可安装的 x86 运行包')
    return max(candidates, key=lambda pair: pair[0])[1]


def download(asset, archive):
    url = 'https://github.com/' + REPO + '/releases/download/' + asset['tag'] + '/' + asset['name']
    with github(url + '.sha256') as response:
        line = response.read(1024).decode('ascii').strip().split()
    if len(line) != 2 or line[1] != asset['name'] or not re.fullmatch('[a-f0-9]{64}', line[0]):
        raise ValueError('SHA-256 文件格式错误')
    if asset.get('digest') and asset['digest'] != 'sha256:' + line[0]:
        raise ValueError('GitHub 资产摘要与校验文件不一致')
    total = asset['size']
    sha = hashlib.sha256()
    received = 0
    started = time.monotonic()
    last = 0
    with github(url, timeout=60) as response, archive.open('xb') as out:
        while True:
            chunk = response.read(256 * 1024)
            if not chunk:
                break
            received += len(chunk)
            if received > total:
                raise ValueError('下载超过发布大小')
            out.write(chunk)
            sha.update(chunk)
            now = time.monotonic()
            if now - last >= 0.4 or received == total:
                emit('downloading', received=received, total=total, speed=int(received / max(0.01, now - started)))
                last = now
    emit('verifying')
    if received != total or sha.hexdigest() != line[0]:
        raise ValueError('下载不完整或 SHA-256 校验失败')


class Releases:
    def __init__(self, data):
        self.root = data / 'releases'
        self.pending = self.root / '.pending.json'
        self.root.mkdir(mode=0o700, exist_ok=True)
        if self.root.is_symlink():
            raise ValueError('releases 必须是应用数据区内的目录')

    @contextlib.contextmanager
    def locked(self):
        with (self.root / '.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError('已有更新任务正在执行') from None
            yield

    def target(self, link):
        path = self.root / link
        if not path.is_symlink():
            if path.exists():
                raise ValueError(link + ' 必须是版本链接')
            return None
        name = os.readlink(path)
        if not re.fullmatch(r'\d+\.\d+\.\d+(?:-rc\.\d+)?(?:-r[1-9]\d*)?', name):
            raise ValueError('无效的版本路径')
        directory = self.root / name
        if directory.is_symlink() or not (directory / 'server' / ENTRY).is_file():
            raise ValueError('版本目录不完整 ' + name)
        return name

    def point(self, link, name):
        path = self.root / link
        if name is None:
            path.unlink(missing_ok=True)
            return
        if not re.fullmatch(r'\d+\.\d+\.\d+(?:-rc\.\d+)?(?:-r[1-9]\d*)?', name):
            raise ValueError('无效的版本链接')
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            dest = Path(tmp) / 'next'
            dest.symlink_to(name)
            os.replace(dest, path)

    def cleanup_candidates(self):
        keep = {name for name in (self.target('current'),) if name}
        candidates = []
        for entry in self.root.iterdir():
            if entry.is_symlink() or not entry.is_dir():
                continue
            if entry.name in keep:
                continue
            if re.fullmatch(r'\d+\.\d+\.\d+(?:-rc\.\d+)?(?:-r[1-9]\d*)?', entry.name):
                candidates.append(entry)
        return sorted(candidates), keep

    @staticmethod
    def tree_size(directory):
        total = 0
        for root, _, files in os.walk(directory, followlinks=False):
            root_path = Path(root)
            for name in files:
                file_path = root_path / name
                try:
                    if not file_path.is_symlink():
                        total += file_path.stat().st_size
                except OSError:
                    pass
        return total

    def cleanup_info(self):
        candidates, _ = self.cleanup_candidates()
        return {
            'count': len(candidates),
            'bytes': sum(self.tree_size(path) for path in candidates),
            'versions': [path.name for path in candidates],
        }

    def cleanup(self):
        candidates, keep = self.cleanup_candidates()
        removed = []
        freed = 0
        for directory in candidates:
            size = self.tree_size(directory)
            shutil.rmtree(directory)
            removed.append(directory.name)
            freed += size
        previous = self.root / 'previous'
        if previous.is_symlink():
            previous.unlink(missing_ok=True)
        return {
            'ok': True,
            'count': len(removed),
            'bytes': freed,
            'removed': removed,
            'kept': sorted(keep),
        }

    def check(self):
        asset = latest_release()
        current = self.target('current')
        installed = read_json(self.root / current / 'payload.json') if current else None
        latest = version_key(asset['version'], asset['revision'])
        available = not installed or latest > version_key(installed['dsh_version'], installed['revision'])
        return dict(ok=True, currentVersion=installed and installed['dsh_version'], available=available,
                    latestVersion=asset['version'], revision=asset['revision'], size=asset['size'],
                    releaseTag=asset['tag'], previous=self.target('previous'))

    def service(self, command):
        subprocess.run(['bash', str(MAIN), command], check=True, timeout=90, stdout=sys.stderr)

    def recover(self):
        if not self.pending.exists():
            return
        saved = read_json(self.pending)
        self.point('current', saved['current'])
        self.point('previous', saved['previous'])
        self.pending.unlink()

    def activate(self, name):
        old = self.target('current')
        previous = self.target('previous')
        if old == name:
            return
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            pending = Path(tmp) / 'links'
            pending.write_text(json.dumps(dict(current=old, previous=previous)))
            os.replace(pending, self.pending)
        emit('restarting')
        try:
            self.service('stop-dsh')
            self.point('current', name)
            self.service('start-dsh')
            self.point('previous', old)
            self.pending.unlink()
        except Exception as error:
            emit('restoring')
            try:
                self.service('stop-dsh')
            finally:
                self.recover()
            if old:
                try:
                    self.service('start-dsh')
                except Exception as restore:
                    raise RuntimeError('已还原版本链接，旧服务启动失败，请查看 dsh.log') from restore
                raise RuntimeError('新版本启动失败，已恢复 ' + old) from error
            raise RuntimeError('首次启动失败，请查看 dsh.log 后重试') from error
        if previous and previous not in (name, old):
            stale = self.root / previous
            if (stale / 'payload.json').is_file():
                shutil.rmtree(stale, ignore_errors=True)

    def install(self, asset):
        version, revision = asset['version'], asset['revision']
        key = version_key(version, revision)
        current = self.target('current')
        if current:
            info = read_json(self.root / current / 'payload.json')
            if key <= version_key(info['dsh_version'], info['revision']):
                raise ValueError('已安装相同或更高版本')
        name = version + '-r' + str(revision)
        dest = self.root / name
        with tempfile.TemporaryDirectory(dir=self.root, prefix='.staging-') as tmp:
            archive = Path(tmp) / 'archive.tar.gz'
            stage = Path(tmp) / 'payload'
            stage.mkdir()

            def cancel(signum, frame):
                raise RuntimeError('已取消下载')

            old_handler = signal.signal(signal.SIGTERM, cancel)
            try:
                download(asset, archive)
            finally:
                signal.signal(signal.SIGTERM, old_handler)
            emit('extracting')
            extract(archive, stage)
            verify(stage, version, revision)
            server = stage / 'server'
            node = os.environ['NODE_BIN']
            subprocess.run([node, '--check', str(server / ENTRY)], check=True, timeout=30, stdout=sys.stderr)
            subprocess.run([node, str(server / COREPACK / 'dist/corepack.js'), '--version'],
                           check=True, timeout=30, stdout=sys.stderr)
            if dest.is_symlink():
                raise ValueError('目标路径无效')
            # 重试时保留已经验证过的版本目录，避免在切换前中断 previous。
            existing = dest.exists()
            if existing:
                verify(dest, version, revision)
                if read_json(dest / 'payload.json') != read_json(stage / 'payload.json'):
                    raise ValueError('同名版本的运行包元数据不同')
            else:
                stage.rename(dest)
            try:
                self.activate(name)
            except Exception:
                if not existing and not self.pending.exists() and name != self.target('current'):
                    dest.rename(stage)
                raise

        emit('done', version=version)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        'action',
        choices=['configure-token', 'check', 'cleanup', 'cleanup-info', 'install',
                 'rollback', 'restart', 'recover', 'pack', 'verify'],
    )
    parser.add_argument('arg', nargs='?')
    args = parser.parse_args()
    if args.action == 'configure-token':
        configure_token(Path(args.arg), sys.stdin.read(513))
        return
    if args.action in ('pack', 'verify'):
        root = Path(args.arg)
        if args.action == 'pack':
            info = metadata(root / 'server', int(os.environ.get('REVISION', '1')))
            (root / 'payload.json').write_text(json.dumps(info, sort_keys=True) + '\n')
        info = read_json(root / 'payload.json')
        verify(root, info['dsh_version'], info['revision'])
        print(info['dsh_version'])
        return
    if os.geteuid() == 0 and args.action not in ('check', 'cleanup-info'):
        raise RuntimeError('请使用应用账号执行版本管理')
    releases = Releases(Path(os.environ['TRIM_PKGVAR']))
    if args.action == 'check':
        print(json.dumps(releases.check()))
        return
    if args.action == 'cleanup-info':
        print(json.dumps(releases.cleanup_info()))
        return
    with releases.locked():
        if args.action == 'cleanup':
            if releases.pending.exists():
                raise RuntimeError('上次切换中断，请先从应用中心重启')
            emit('cleaning')
            result = releases.cleanup()
            emit('done', **result)
        elif args.action == 'recover':
            if releases.pending.exists():
                releases.service('stop-dsh')
                releases.recover()
        elif releases.pending.exists():
            raise RuntimeError('上次切换中断，请先从应用中心重启')
        elif args.action == 'rollback':
            name = releases.target('previous')
            if not name:
                raise RuntimeError('没有上一版本')
            releases.activate(name)
            emit('done', version=name)
        elif args.action == 'restart':
            releases.service('stop-dsh')
            releases.service('start-dsh')
            emit('done', version=releases.target('current'))
        else:
            asset = latest_release()
            if args.arg and args.arg != asset['tag']:
                raise RuntimeError('可用版本发生变化，请重新检查')
            releases.install(asset)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
