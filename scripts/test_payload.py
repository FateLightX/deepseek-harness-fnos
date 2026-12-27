#!/usr/bin/env python3
"""在临时目录内验证在线安装、失败恢复和版本选择。"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest
import urllib.error
import urllib.request
import secrets
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cmd'))
import payload


def fixture(server, version):
    deps = {'@deepseek-ai/dsh': version, 'corepack': '0.36.0'}
    server.mkdir(parents=True)
    (server / 'package.json').write_text(json.dumps({'dependencies': deps}))
    packages = {}
    for name, value in deps.items():
        key = 'node_modules/' + name
        packages[key] = {'version': value}
        (server / key).mkdir(parents=True)
        (server / key / 'package.json').write_text(json.dumps(packages[key]))
    (server / 'package-lock.json').write_text(json.dumps({'packages': packages}))
    for item in [payload.ENTRY, payload.COREPACK / 'dist/corepack.js',
                 payload.COREPACK / 'shims/corepack', payload.COREPACK / 'shims/pnpm',
                 payload.COREPACK / 'shims/yarn', 'node_modules/@deepseek-ai/dsh-web-frontend/dist/index.html']:
        file = server / item
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text('void 0;')


class UpdateToken(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.token = secrets.token_hex(24)
        env = patch.dict(os.environ, TRIM_PKGVAR=temp.name)
        env.start()
        self.addCleanup(env.stop)

    def test_configuration(self):
        self.assertIsNone(payload.update_token())
        with patch.object(payload.os, 'geteuid', return_value=1000):
            payload.configure_token(self.data, self.token)
            payload.configure_token(self.data, '')
            self.assertEqual(payload.update_token(), self.token)
            self.assertEqual((self.data / payload.TOKEN_FILE).stat().st_mode & 0o777, 0o600)
            with self.assertRaises(ValueError):
                payload.configure_token(self.data, 'bad\nheader')
            self.assertEqual(payload.update_token(), self.token)
            payload.configure_token(self.data, 'replacement')
            self.assertEqual(payload.update_token(), 'replacement')
            payload.configure_token(self.data, '-')
            self.assertIsNone(payload.update_token())

    def test_release_header_only(self):
        with patch.object(payload.urllib.request.OpenerDirector, 'open') as send:
            payload.github(payload.RELEASES_API)
            self.assertFalse(send.call_args.args[0].has_header('Authorization'))
            with patch.object(payload, 'update_token', return_value=self.token):
                payload.github(payload.RELEASES_API)
                request = send.call_args.args[0]
                self.assertTrue(request.get_header('Authorization') == 'Bearer ' + self.token)
                redirected = payload.GithubRedirect().redirect_request(
                    request, None, 302, 'Found', {}, 'https://github.com/' + payload.REPO)
                self.assertFalse(redirected.has_header('Authorization'))
                for suffix in ['package.tar.gz', 'package.tar.gz.sha256']:
                    payload.github('https://github.com/' + payload.REPO + '/releases/download/' + suffix)
                    self.assertFalse(send.call_args.args[0].has_header('Authorization'))

    def test_api_limits(self):
        for code, token, hint in [(401, self.token, '已过期'), (403, None, '运行设置'), (429, self.token, '稍后重试')]:
            response = urllib.error.HTTPError(payload.RELEASES_API, code, 'rate limit exceeded',
                                              {'X-RateLimit-Remaining': '0'}, io.BytesIO())
            with patch.object(payload, 'update_token', return_value=token), \
                 patch.object(urllib.request.OpenerDirector, 'open', side_effect=response):
                with self.assertRaisesRegex(RuntimeError, hint) as caught:
                    payload.latest_release()
                self.assertNotIn(self.token, str(caught.exception))


class Install(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.releases = payload.Releases(self.base)
        self.home = self.base / 'dsh_home'
        self.home.mkdir()
        (self.home / 'sentinel').write_text('preserve')
        self.old = '0.3.0-rc.4'
        self.new = '0.3.0-rc.5'
        self.asset = dict(version=self.new, revision=1, tag='runtime-v' + self.new + '-r1',
                          name='dsh-payload-' + self.new + '-x86.tar.gz')
        candidate = self.base / 'candidate'
        fixture(candidate / 'server', self.new)
        (candidate / 'payload.json').write_text(json.dumps(payload.metadata(candidate / 'server', 1)))
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w:gz') as archive:
            archive.add(candidate / 'server', 'server')
            archive.add(candidate / 'payload.json', 'payload.json')
        self.body = data.getvalue()
        self.asset['size'] = len(self.body)
        self.checksum = (hashlib.sha256(self.body).hexdigest() + '  ' + self.asset['name']).encode()
        self.responses = patch.object(payload, 'github', side_effect=self.fetch)
        self.responses.start()
        self.addCleanup(self.responses.stop)
        env = patch.dict(os.environ, NODE_BIN=shutil.which('node'))
        env.start()
        self.addCleanup(env.stop)

    def fetch(self, url, **kwargs):
        if url.startswith('https://api.github.com/'):
            assets = [dict(name=self.asset['name'] + ext, size=len(self.body), state='uploaded')
                      for ext in ['', '.sha256']]
            releases = [dict(tag_name='v1.0.0', assets=[]), dict(tag_name=self.asset['tag'], assets=assets)]
            return io.BytesIO(json.dumps(releases).encode())
        return io.BytesIO(self.checksum if url.endswith('.sha256') else self.body)

    def prepare_current(self):
        directory = self.releases.root / self.old
        fixture(directory / 'server', self.old)
        (directory / 'payload.json').write_text(
            json.dumps(payload.metadata(directory / 'server', 0))
        )
        self.releases.point('current', self.old)

    def test_update_and_rollback(self):
        self.prepare_current()
        with patch.object(self.releases, 'service'):
            self.assertTrue(self.releases.check()['available'])
            self.releases.install(payload.latest_release())
            self.assertFalse(self.releases.check()['available'])
            self.assertEqual(self.releases.target('previous'), self.old)
            self.assertEqual(self.releases.target('current'), self.new + '-r1')
            self.releases.activate(self.old)
            self.assertEqual(self.releases.target('current'), self.old)
        self.assertEqual((self.home / 'sentinel').read_text(), 'preserve')

    def test_health_failure(self):
        self.prepare_current()
        with patch.object(self.releases, 'service', side_effect=[None, RuntimeError('health'), None, None]) as service:
            with self.assertRaisesRegex(RuntimeError, '已恢复'):
                self.releases.install(self.asset)
            self.assertEqual([c.args[0] for c in service.call_args_list], ['stop-dsh', 'start-dsh'] * 2)
        self.assertEqual(self.releases.target('current'), self.old)
        self.assertFalse(self.releases.pending.exists())

    def test_first_install_and_retry(self):
        with patch.object(self.releases, 'service', side_effect=[None, RuntimeError('health'), None]):
            with self.assertRaisesRegex(RuntimeError, '首次启动失败'):
                self.releases.install(self.asset)
        self.assertIsNone(self.releases.target('current'))
        with patch.object(self.releases, 'service'):
            self.releases.install(self.asset)
            self.assertEqual(self.releases.target('current'), self.new + '-r1')
            with self.assertRaises(ValueError):
                self.releases.install(self.asset)

    def test_invalid_checksum_and_lock(self):
        self.prepare_current()
        self.body = b'x' * len(self.body)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.releases.install(self.asset)
        self.assertEqual(self.releases.target('current'), self.old)
        with self.releases.locked():
            with self.assertRaises(RuntimeError):
                with self.releases.locked():
                    self.fail('duplicate lock')

    def test_interruption(self):
        self.prepare_current()
        self.releases.pending.write_text(json.dumps(dict(current=self.old, previous=None)))
        self.releases.point('current', None)
        self.releases.recover()
        self.assertEqual(self.releases.target('current'), self.old)
        self.assertGreater(payload.version_key('0.3.0', 1), payload.version_key('0.3.0-rc.10', 1))
        self.assertGreater(payload.version_key('0.3.0-rc.10', 1), payload.version_key('0.3.0-rc.9', 2))

    def test_cleanup_keeps_current_only(self):
        self.prepare_current()
        previous = self.releases.root / '0.3.0-rc.3'
        fixture(previous / 'server', '0.3.0-rc.3')
        (previous / 'payload.json').write_text(
            json.dumps(payload.metadata(previous / 'server', 0))
        )
        self.releases.point('previous', previous.name)
        for version in ('0.3.0-rc.1', '0.3.0-rc.2'):
            fixture(self.releases.root / version / 'server', version)
        info = self.releases.cleanup_info()
        self.assertEqual(info['count'], 3)
        self.assertGreater(info['bytes'], 0)
        result = self.releases.cleanup()
        self.assertEqual(result['count'], 3)
        self.assertEqual(result['removed'], ['0.3.0-rc.1', '0.3.0-rc.2', previous.name])
        self.assertEqual(self.releases.target('current'), self.old)
        self.assertIsNone(self.releases.target('previous'))
        self.assertFalse((self.releases.root / '0.3.0-rc.1').exists())
        self.assertFalse((self.releases.root / '0.3.0-rc.2').exists())
        self.assertFalse(previous.exists())
        self.assertEqual(self.releases.cleanup_info()['count'], 0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
