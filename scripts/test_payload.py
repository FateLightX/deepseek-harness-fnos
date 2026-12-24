#!/usr/bin/env python3
"""在临时目录内验证升级、独立安装、失败恢复和版本选择。"""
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


class Install(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.releases = payload.Releases(self.base)
        self.app = self.base / 'app'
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

    def migrate(self):
        server = self.app / 'target/server'
        fixture(server, self.old)
        (server / 'runtime').mkdir()
        self.releases.migrate(self.app)
        self.assertTrue((server / 'runtime').is_dir())
        self.assertFalse((self.releases.root / 'current/server/runtime').exists())
        self.assertEqual(self.releases.target('current'), self.old)
        shutil.rmtree(self.app)
        self.releases.migrate(self.app)
        self.assertTrue((self.releases.root / 'current/server' / payload.ENTRY).is_file())

    def test_migration_and_update(self):
        self.migrate()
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
        self.migrate()
        with patch.object(self.releases, 'service', side_effect=[None, RuntimeError('health'), None, None]) as service:
            with self.assertRaisesRegex(RuntimeError, '已恢复'):
                self.releases.install(self.asset)
            self.assertEqual([c.args[0] for c in service.call_args_list], ['stop-dsh', 'start-dsh'] * 2)
        self.assertEqual(self.releases.target('current'), self.old)
        self.assertFalse(self.releases.pending.exists())

    def test_first_install_and_retry(self):
        self.releases.migrate(self.app)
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
        self.migrate()
        self.body = b'x' * len(self.body)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.releases.install(self.asset)
        self.assertEqual(self.releases.target('current'), self.old)
        with self.releases.locked():
            with self.assertRaises(RuntimeError):
                with self.releases.locked():
                    self.fail('duplicate lock')

    def test_interruption(self):
        self.migrate()
        self.releases.pending.write_text(json.dumps(dict(current=self.old, previous=None)))
        self.releases.point('current', None)
        self.releases.recover()
        self.assertEqual(self.releases.target('current'), self.old)
        self.assertGreater(payload.version_key('0.3.0', 1), payload.version_key('0.3.0-rc.10', 1))
        self.assertGreater(payload.version_key('0.3.0-rc.10', 1), payload.version_key('0.3.0-rc.9', 2))


if __name__ == '__main__':
    unittest.main(verbosity=2)
