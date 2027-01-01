#!/usr/bin/env python3
"""Gateway regressions for HTML paths, SSE streams, recovery, and admin controls."""
import http.client
import http.server
import importlib.util
import json
import os
import socket
import tempfile
import threading
import time
from contextlib import contextmanager
from email.message import Message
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
            handler._web.assert_called_with('/', recover_console=True)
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


def test_console_admin_identity(proxy):
    headers = Message()
    headers['X-Trim-Userid'] = '1000'
    headers['X-Trim-Username'] = 'admin'
    headers['X-Trim-Isadmin'] = 'TRUE'
    assert proxy._is_platform_admin(headers)

    headers.replace_header('X-Trim-Isadmin', 'false')
    assert not proxy._is_platform_admin(headers)
    headers.replace_header('X-Trim-Isadmin', 'true')
    headers.replace_header('X-Trim-Username', 'admin, forged')
    assert not proxy._is_platform_admin(headers)

    missing = Message()
    missing['X-Trim-Isadmin'] = 'true'
    assert not proxy._is_platform_admin(missing)

    headers.replace_header('X-Trim-Username', 'admin')
    headers['X-Trim-Isadmin'] = 'true'
    assert not proxy._is_platform_admin(headers)
    del headers['X-Trim-Isadmin']
    headers['X-Trim-Isadmin'] = 'true'
    headers.replace_header('X-Trim-Userid', 'user')
    assert not proxy._is_platform_admin(headers)


@contextmanager
def gateway_request(proxy, request):
    browser, gateway = socket.socketpair()
    browser.settimeout(2)
    gateway.settimeout(3)

    def serve():
        with gateway:
            proxy.Handler(gateway, ('localhost', 0), None)

    worker = threading.Thread(target=serve, daemon=True)
    worker.start()
    try:
        browser.sendall(request)
        yield browser
    finally:
        browser.close()
        worker.join(2)
        assert not worker.is_alive(), 'gateway did not release the client connection'


def test_console_writes_require_admin(proxy):
    for action in ('update', 'update/stop', 'restart', 'rollback', 'cleanup'):
        request = (
            f'POST /app/dsh/_console/api/dsh/{action} HTTP/1.1\r\n'
            'Host: localhost\r\nX-DSH-Console: 1\r\nContent-Type: application/json\r\n'
            'X-Trim-Userid: 1000\r\nX-Trim-Username: user\r\nX-Trim-Isadmin: false\r\n'
            'Content-Length: 2\r\n\r\n{}'
        ).encode()
        with gateway_request(proxy, request) as browser, http.client.HTTPResponse(browser) as response:
            response.begin()
            assert response.status == 403
            assert response.headers.get_content_type() == 'application/json'
            assert json.load(response)['err'] == '需要 fnOS 管理员权限'


@contextmanager
def sse_request(proxy, framing):
    upstream, backend = socket.socketpair()
    conn = http.client.HTTPConnection('localhost')
    conn.sock = backend
    request = b'GET /app/dsh/api/events HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n'
    with upstream, backend, patch.object(proxy._POOL, 'acquire', return_value=(conn, False)):
        upstream.settimeout(2)
        backend.settimeout(5)
        with gateway_request(proxy, request) as browser:
            with upstream.makefile('rb') as incoming:
                assert incoming.readline() == b'GET /api/events HTTP/1.1\r\n'
                http.client.parse_headers(incoming)
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n' + framing + b'\r\n\r\n')
            yield browser, upstream
        assert upstream.recv(1) == b'', 'upstream SSE socket was not closed'


def test_sse_streaming(proxy):
    event = b'event: ready\ndata: 1\n\n'
    for framing in (b'Transfer-Encoding: chunked', b'Connection: close'):
        with sse_request(proxy, framing) as (browser, upstream):
            data = event
            if framing == b'Transfer-Encoding: chunked':
                data = f'{len(event):x}\r\n'.encode() + event + b'\r\n'
            upstream.sendall(data)
            with http.client.HTTPResponse(browser) as response:
                response.begin()
                assert response.status == 200
                assert 'no-transform' in response.getheader('Cache-Control')
                assert response.getheader('X-Accel-Buffering') == 'no'
                assert response.read(len(event)) == event
                # 超过旧版的 1 秒短读超时后，同一连接仍能收到新事件。
                time.sleep(1.15)
                upstream.sendall(data)
                assert response.read(len(event)) == event


def test_sse_failure_after_headers(proxy):
    with sse_request(proxy, b'Transfer-Encoding: chunked') as (browser, upstream):
        # 截断一个尚未发送完的 HTTP 分块。
        upstream.sendall(b'20\r\ndata: partial')
        upstream.shutdown(socket.SHUT_WR)
        with browser.makefile('rb') as wire:
            result = wire.read()
        assert result.startswith(b'HTTP/1.1 200 OK') and b'data: partial' in result, result
        assert result.count(b'HTTP/1.1 ') == 1, result


def test_stopped_web_recovers_to_console(proxy):
    handler = SimpleNamespace(
        command='GET',
        headers={},
        _console=Mock(),
        _send_backend_request=Mock(side_effect=ConnectionRefusedError('stopped')),
    )
    with patch.object(proxy._POOL, 'acquire', return_value=(Mock(), False)):
        proxy.Handler._web(handler, '/', recover_console=True)
    handler._console.assert_called_once_with('/')


def test_post_does_not_reuse_closed_backend_connection(proxy):
    body = b'{"type":"server-response","rpcId":"r1","result":{"ok":true,"value":{"accepted":true}}}'

    class Backend(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        timeout = 0.15

        def log_message(self, *args):
            pass

        def _reply(self):
            length = int(self.headers.get('Content-Length', '0') or 0)
            if length:
                self.rfile.read(length)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()

        do_GET = _reply
        do_POST = _reply

    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Backend)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    original_backend = proxy.BACKEND
    original_pool = proxy._POOL
    try:
        proxy.BACKEND = ('127.0.0.1', server.server_address[1])
        proxy._POOL = proxy._ConnPool(maxsize=32, idle_ttl=30.0)
        get = b'GET /app/dsh/health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n'
        with gateway_request(proxy, get) as browser, http.client.HTTPResponse(browser) as response:
            response.begin()
            assert response.status == 200
            assert response.read() == body
        time.sleep(0.3)
        payload = b'{"type":"client-request","rpcId":"r1","method":"session/prompt","payload":{}}'
        post = (
            b'POST /app/dsh/api/session/prompt HTTP/1.1\r\n'
            b'Host: localhost\r\nContent-Type: application/json\r\nContent-Length: '
            + str(len(payload)).encode('ascii')
            + b'\r\nConnection: close\r\n\r\n'
            + payload
        )
        with gateway_request(proxy, post) as browser, http.client.HTTPResponse(browser) as response:
            response.begin()
            assert response.status == 200
            assert response.read() == body
    finally:
        proxy.BACKEND = original_backend
        proxy._POOL = original_pool
        server.shutdown()
        server.server_close()
        thread.join(2)


def main():
    proxy = load_proxy()
    test_routes(proxy)
    test_socket_recovery(proxy)
    test_console_admin_identity(proxy)
    test_console_writes_require_admin(proxy)
    test_sse_streaming(proxy)
    test_sse_failure_after_headers(proxy)
    test_stopped_web_recovers_to_console(proxy)
    test_post_does_not_reuse_closed_backend_connection(proxy)
    html = b'<!doctype html><html><head><base href="./"><title>x</title></head><body></body></html>'
    out = proxy._rewrite_html(html).decode("utf-8")
    assert out.count("<base") == 1, out
    assert '<base href="/app/dsh/">' in out, out
    assert '<base href="./">' not in out, out
    assert 'u.indexOf("/plugins/")===0||u.indexOf("/api/")===0' in out, out
    print("gateway regressions: OK")


if __name__ == "__main__":
    main()
