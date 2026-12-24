#!/usr/bin/env python3
"""Regression: gateway HTML must pin <base> to GATEWAY_PREFIX and rebase root API calls."""
import importlib.util
import os
import socket
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


def load_proxy():
    path = Path(__file__).resolve().parents[1] / "cmd" / "proxy.py"
    spec = importlib.util.spec_from_file_location("dsh_proxy", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_routes(proxy):
    # 同一地址要覆盖 fnOS 转发完整路径、剥前缀、HTTP 缺少 Fetch Metadata 三种情况。
    handler = SimpleNamespace(command='GET', headers={}, _console=Mock(), _web=Mock(), send_error=Mock())
    handler._document = lambda path: proxy.Handler._document(handler, path)
    for path in ('/app/dsh', '/app/dsh/', '/'):
        handler.path = path
        with patch.object(proxy.os.path, 'isfile', return_value=True):
            handler.headers = {'Sec-Fetch-Dest': 'iframe'}
            assert proxy.Handler._proxy(handler) == handler._console.return_value
            handler._console.assert_called_with('/')
            handler.headers = {'Sec-Fetch-Dest': 'document'}
            assert proxy.Handler._proxy(handler) == handler._web.return_value
            handler._web.assert_called_with('/')
            handler.headers = {'X-DSH-View': 'iframe'}
            assert proxy.Handler._proxy(handler) == handler._console.return_value
        with patch.object(proxy.os.path, 'isfile', return_value=False):
            handler.headers = {'Sec-Fetch-Dest': 'document'}
            assert proxy.Handler._proxy(handler) == handler._console.return_value
    handler.path = '/app/dsh/_console/api/dsh/update/check?refresh=1'
    proxy.Handler._proxy(handler)
    handler._console.assert_called_with('/api/dsh/update/check?refresh=1')
    handler.path = '/app/dsh/api/status'
    proxy.Handler._proxy(handler)
    handler._web.assert_called_with('/api/status')
    for path in ('/app/dsh/console/', '/app/dsh/console/api/status', '/app/dsh/_console/',
                 '/app/dsh/advanced/', '/app/dsh/advanced/index.html'):
        handler.path = path
        proxy.Handler._proxy(handler)
        handler.send_error.assert_called_with(404)


def test_socket_recovery(proxy):
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        path = Path(tmp) / 'app.sock'

        def expect_in_use():
            original = path.lstat()
            try:
                with proxy.UnixServer(str(path), proxy.Handler):
                    raise AssertionError('覆盖了正在使用的路径')
            except (OSError, RuntimeError):
                assert os.path.samestat(original, path.lstat())

        path.write_text('occupied')
        expect_in_use()
        assert path.read_text() == 'occupied'
        path.unlink()
        path.symlink_to('absent')
        expect_in_use()
        path.unlink()
        with socket.socket(socket.AF_UNIX) as old:
            old.bind(str(path))
        with patch.object(proxy.os, 'geteuid', return_value=os.geteuid() + 1):
            expect_in_use()
        with proxy.UnixServer(str(path), proxy.Handler):
            expect_in_use()


def main():
    proxy = load_proxy()
    test_routes(proxy)
    test_socket_recovery(proxy)
    html = b'<!doctype html><html><head><base href="./"><title>x</title></head><body></body></html>'
    out = proxy._rewrite_html(html).decode("utf-8")
    assert out.count("<base") == 1, out
    assert '<base href="/app/dsh/">' in out, out
    assert '<base href="./">' not in out, out
    assert 'u.indexOf("/plugins/")===0||u.indexOf("/api/")===0' in out, out
    print("gateway base regression: OK")


if __name__ == "__main__":
    main()
