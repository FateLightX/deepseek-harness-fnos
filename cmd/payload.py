#!/usr/bin/env python3
"""CI 和 fnOS 共用运行包校验及版本目录约定。"""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request

REPO = 'FateLightX/deepseek-harness-fnos'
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


def github(url, timeout=15):
    opener = urllib.request.build_opener(GithubRedirect())
    request = urllib.request.Request(url, headers={'User-Agent': 'dsh-fnos'})
    return opener.open(request, timeout=timeout)


def latest_release():
    with github('https://api.github.com/repos/' + REPO + '/releases?per_page=100') as response:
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
                raise RuntimeError('已有更新或迁移任务正在执行') from None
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

    def migrate(self, app):
        current = self.target('current')
        if current:
            existing = read_json(self.root / current / 'payload.json')
            verify(self.root / current, existing['dsh_version'], existing['revision'])
            return
        legacy = next((p for p in [app / 'target/server', app / 'server'] if (p / 'node_modules').is_dir()), None)
        if legacy is None:
            if any((p / 'runtime/bin/node').exists() for p in (app / 'target/server', app / 'server')):
                raise ValueError('旧 FPK 缺少 dsh 依赖，请检查后重试')
            return  # 全新安装或尚未安装 dsh 的引导包升级
        version = read_json(legacy / ENTRY.parent.parent / 'package.json')['version']
        version_key(version, 0)
        dest = self.root / version
        if dest.is_symlink():
            raise ValueError('迁移目标不能是符号链接')
        if not dest.exists():
            with tempfile.TemporaryDirectory(dir=self.root, prefix='.migration-') as tmp:
                stage = Path(tmp) / 'payload'
                server = stage / 'server'
                server.mkdir(parents=True)
                for name in ['package.json', 'package-lock.json']:
                    shutil.copyfile(legacy / name, server / name)
                shutil.copytree(legacy / 'node_modules', server / 'node_modules', symlinks=True)
                shim = server / COREPACK / 'shims/corepack'
                if shim.is_symlink() or not shim.resolve().is_relative_to(server.resolve()):
                    raise ValueError('旧版 Corepack 路径无效')
                shim.chmod(0o755)
                info = metadata(server, 0)
                info['source'] = 'installed-fpk'
                (stage / 'payload.json').write_text(json.dumps(info))
                verify(stage, version, 0)
                stage.rename(dest)
        verify(dest, version, 0)
        self.point('current', version)
        emit('migrated', version=version)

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
    parser.add_argument('action', choices=['migrate', 'check', 'install', 'rollback', 'restart', 'recover', 'pack', 'verify'])
    parser.add_argument('arg', nargs='?')
    args = parser.parse_args()
    if args.action in ('pack', 'verify'):
        root = Path(args.arg)
        if args.action == 'pack':
            info = metadata(root / 'server', int(os.environ.get('REVISION', '1')))
            (root / 'payload.json').write_text(json.dumps(info, sort_keys=True) + '\n')
        info = read_json(root / 'payload.json')
        verify(root, info['dsh_version'], info['revision'])
        print(info['dsh_version'])
        return
    if os.geteuid() == 0 and args.action != 'check':
        raise RuntimeError('请使用应用账号执行版本管理')
    releases = Releases(Path(os.environ['TRIM_PKGVAR']))
    if args.action == 'check':
        print(json.dumps(releases.check()))
        return
    with releases.locked():
        if args.action == 'migrate':
            releases.migrate(Path(os.environ['TRIM_APPDEST']))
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
