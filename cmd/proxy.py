#!/usr/bin/env python3
"""dsh fnOS 统一网关代理.

监听 Unix socket (/var/apps/dsh/target/app.sock, 由 fnOS 统一网关转发),
把 HTTP/WebSocket 请求反向代理到 127.0.0.1:DSH_PORT (dsh web).

同一个 /app/dsh 根据文档请求的目标选择桌面控制台或 dsh 网页。
控制台只通过应用数据区的 console.sock 提供服务。

重写 Host 头为 127.0.0.1:DSH_PORT, 规避 dsh web 的 browser-trust fence
(它检查 Host 防 DNS rebinding; 只信任回环地址和 --trusted-host).
"""
import errno
import gzip
import http.client
import os
import queue
import re
import select
import selectors
import signal
import socket
import stat
import threading
import time
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DSH_PORT = int(os.environ.get("DSH_PORT", "28000"))
SOCK_PATH = os.environ.get("SOCK_PATH", "/tmp/dsh_app.sock")
BACKEND = ("127.0.0.1", DSH_PORT)
DATA_DIR = os.environ.get('DATA_DIR', '/var/apps/dsh/var')
DASH_SOCKET = os.path.join(DATA_DIR, 'console.sock')
DSH_JS = os.path.join(DATA_DIR, 'releases/current/server/node_modules/@deepseek-ai/dsh/lib/bin.js')
CONSOLE_PREFIX = '/_console/'
# 后端 HTTP 超时 (覆盖长耗时工具调用 / 插件安装 / SSE 首字节)
BACKEND_TIMEOUT = int(os.environ.get("PROXY_TIMEOUT", "300"))
# 非 HTML 静态资源后缀: 允许透传客户端 Accept-Encoding 压缩流, 降低公网 FN Connect 传输体积
_COMPRESSIBLE_PASSTHROUGH_RE = re.compile(
    r"\.(?:m?js|css|map|wasm|svg|json|png|jpe?g|webp|gif|ico|woff2?|ttf|otf|mp3|wav|webm)(?:\?.*)?$",
    re.I,
)


class _ConnPool:
    """轻量级回环后端 HTTP/1.1 Keep-Alive 连接池 (仅用于 GET/HEAD，减少并发请求的 TIME_WAIT 与建连开销)."""

    def __init__(self, maxsize=32, idle_ttl=30.0):
        self._pool = queue.LifoQueue(maxsize=maxsize)
        self._idle_ttl = idle_ttl

    def acquire(self, host, port, timeout):
        now = time.monotonic()
        while True:
            try:
                conn, ts, target = self._pool.get_nowait()
            except queue.Empty:
                return http.client.HTTPConnection(host, port, timeout=timeout), False
            if target == (host, port) and (now - ts) < self._idle_ttl and conn.sock is not None:
                conn.timeout = timeout
                try:
                    conn.sock.settimeout(timeout)
                except OSError:
                    try:
                        conn.close()
                    except Exception:
                        pass
                    continue
                return conn, True
            try:
                conn.close()
            except Exception:
                pass

    def release(self, conn, host, port):
        if conn is None or conn.sock is None:
            return
        try:
            self._pool.put_nowait((conn, time.monotonic(), (host, port)))
        except queue.Full:
            try:
                conn.close()
            except Exception:
                pass


_POOL = _ConnPool()


def _relay(sock_a, sock_b):
    """基于 selectors 的单线程非阻塞双向透传 (每条 WebSocket 仅占 1 个线程, 带 256KB 背压上限)."""
    MAX_BUF = 256 * 1024
    sel = selectors.DefaultSelector()
    peers = {sock_a: sock_b, sock_b: sock_a}
    pending = {sock_a: bytearray(), sock_b: bytearray()}
    eof_from = set()
    shutdown_sent = set()

    try:
        sock_a.setblocking(False)
        sock_b.setblocking(False)
        sel.register(sock_a, selectors.EVENT_READ)
        sel.register(sock_b, selectors.EVENT_READ)

        while True:
            # 动态更新每个 socket 的读/写兴趣 (背压控制)
            active = False
            for s in (sock_a, sock_b):
                dst = peers[s]
                events = 0
                if s not in eof_from and len(pending[dst]) < MAX_BUF:
                    events |= selectors.EVENT_READ
                if pending[s]:
                    events |= selectors.EVENT_WRITE
                if events:
                    active = True
                    try:
                        sel.modify(s, events)
                    except KeyError:
                        sel.register(s, events)
                else:
                    try:
                        sel.unregister(s)
                    except KeyError:
                        pass
            if not active:
                break

            ready = sel.select(timeout=60.0)
            if not ready:
                continue
            for key, mask in ready:
                s = key.fileobj
                dst = peers[s]
                if mask & selectors.EVENT_READ:
                    try:
                        chunk = s.recv(65536)
                    except BlockingIOError:
                        chunk = None
                    except OSError:
                        return
                    if chunk == b"":
                        eof_from.add(s)
                        if not pending[dst] and dst not in shutdown_sent:
                            shutdown_sent.add(dst)
                            try:
                                dst.shutdown(socket.SHUT_WR)
                            except OSError:
                                pass
                    elif chunk:
                        pending[dst].extend(chunk)
                if mask & selectors.EVENT_WRITE and pending[s]:
                    try:
                        sent = s.send(pending[s])
                    except BlockingIOError:
                        sent = 0
                    except OSError:
                        return
                    if sent > 0:
                        del pending[s][:sent]
                    if not pending[s] and dst in eof_from and s not in shutdown_sent:
                        shutdown_sent.add(s)
                        try:
                            s.shutdown(socket.SHUT_WR)
                        except OSError:
                            pass
    except Exception:
        pass
    finally:
        try:
            sel.close()
        except Exception:
            pass
        for s in (sock_a, sock_b):
            try:
                s.setblocking(True)
            except Exception:
                pass


# 统一网关前缀 (fnOS 以 /app/dsh 暴露, 需重写 HTML 里的绝对资源路径, 否则浏览器请求 /assets 丢前缀 404 → 空白页)
GATEWAY_PREFIX = os.environ.get("GATEWAY_PREFIX", "/app/dsh")


def _strip_gateway_prefix(path: str, prefix: str) -> str:
    if path == prefix:
        return "/"
    if path.startswith(prefix + "/"):
        return path[len(prefix):]
    if path.startswith(prefix + "?"):
        return "/" + path[len(prefix):]
    return path


def _rebase_origin(url: str, loopback: str) -> str:
    """把 Origin/Referer 头里的 scheme://host 部分替换为回环地址 (保留路径).

    dsh fence 校验 Origin.host === Host.host; Host 已改写为 127.0.0.1:DSH_PORT,
    Origin 若仍是 https://外部域名 就会 mismatch → 403. 这里统一 rebasing.
    """
    m = re.match(r"^(https?://[^/]+)(/.*)?$", url, re.I)
    if not m:
        return url
    return loopback + (m.group(2) or "")


def _single_header(headers, name: str):
    """读取一个不可重复的平台身份头，拒绝合并值和空值。"""
    values = headers.get_all(name, [])
    if len(values) != 1:
        return None
    value = str(values[0]).strip()
    if not value or "," in value:
        return None
    return value


def _is_platform_admin(headers) -> bool:
    """只接受 fnOS 统一网关同时转发的完整管理员身份。"""
    user_id = _single_header(headers, "X-Trim-Userid")
    username = _single_header(headers, "X-Trim-Username")
    is_admin = _single_header(headers, "X-Trim-Isadmin")
    if not user_id or not re.fullmatch(r"[0-9]+", user_id):
        return False
    try:
        if int(user_id) > 2**53 - 1:
            return False
    except ValueError:
        return False
    return bool(username and is_admin and is_admin.lower() == "true")


@contextmanager
def _watch_sse_client(client, response):
    """下游断开时唤醒阻塞的 read1。HTTPResponse 的缓冲流一旦超时就无法继续读。"""
    finished = threading.Event()
    poller = select.poll()
    poller.register(client, select.POLLIN)

    def watch():
        while not finished.wait(0.25):
            try:
                if not poller.poll(0) or client.recv(1, socket.MSG_PEEK):
                    continue
            except OSError:
                pass
            try:
                upstream.shutdown(socket.SHUT_RD)
            except OSError:
                pass  # 上游同时结束
            return

    # Connection: close 时 HTTPConnection 已放弃 socket，响应仍持有可读描述符。
    with socket.socket(fileno=os.dup(response.fileno())) as upstream:
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            yield
        finally:
            finished.set()
            watcher.join()


def _rewrite_html(data: bytes) -> bytes:
    """重写 HTML body: 把绝对资源路径 (/assets, /plugins, /manifest, /favicon) 加上统一网关前缀."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    text = text.replace(
        'src="/assets/', f'src="{GATEWAY_PREFIX}/assets/'
    ).replace(
        'href="/assets/', f'href="{GATEWAY_PREFIX}/assets/'
    ).replace(
        'href="/plugins/', f'href="{GATEWAY_PREFIX}/plugins/'
    ).replace(
        'src="/plugins/', f'src="{GATEWAY_PREFIX}/plugins/'
    ).replace(
        'href="/manifest.webmanifest', f'href="{GATEWAY_PREFIX}/manifest.webmanifest'
    ).replace(
        'href="/favicon', f'href="{GATEWAY_PREFIX}/favicon'
    )
    is_html_doc = text.lstrip().lower().startswith("<!doctype html")
    # 注入 crypto.randomUUID polyfill (fnOS iframe 非安全上下文, 该 API 不可用)
    if is_html_doc and "crypto.randomUUID" not in text:
        polyfill = (
            '<script>'
            'if(!crypto.randomUUID){'
            'crypto.randomUUID=function(){'
            'return"xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g,function(c){'
            'var r=Math.random()*16|0,v=c==="x"?r:(r&0x3|0x8);return v.toString(16);});};}'
            '</script>'
        )
        text = re.sub(r"<head>", lambda m: m.group(0) + polyfill, text, count=1, flags=re.I)
    # 统一文档 base 指向网关前缀。上游 0.2.2+ 会在 <head> 后注入 <base href="./">；
    # 若保留它，裸 /app/dsh（无尾斜杠）会把 ./assets 解析到 /app/assets 而白屏。
    # 同时兜底上游未注入 <base> 的情况。
    if is_html_doc:
        base_tag = f'<base href="{GATEWAY_PREFIX}/">'
        if re.search(r"<base\b[^>]*>", text, re.I):
            text = re.sub(r"<base\b[^>]*>", base_tag, text, count=1, flags=re.I)
        else:
            text = re.sub(
                r"<head>",
                lambda m: m.group(0) + base_tag,
                text,
                count=1,
                flags=re.I,
            )
    # 部分插件前端用绝对路径 fetch('/plugins/...') / fetch('/api/...') 发请求;
    # 在 /app/dsh 子路径入口下浏览器会解析到 fnOS 站点根 (issue #19). 把这类请求
    # 补上网关前缀, 经本代理剥前缀后仍命中后端路由。
    shim = (
        '<script>(function(){var P=' + repr(GATEWAY_PREFIX) + ';'
        'function f(u){if(typeof u!=="string"||u.charAt(0)!=="/"||u.charAt(1)==="/"||u.indexOf(P+"/")===0)return u;'
        'return (u.indexOf("/plugins/")===0||u.indexOf("/api/")===0)?P+u:u;}'
        'var of=window.fetch;window.fetch=function(i,o){return of.call(this,typeof i==="string"?f(i):i,o);};'
        'var xo=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u){arguments[1]=f(u);return xo.apply(this,arguments);};'
        '})();</script>'
    )
    text = re.sub(r"</head>", lambda m: shim + m.group(0), text, count=1, flags=re.I)
    return text.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_backend_request(self, conn, path, headers, body, content_length, stream_from_client):
        conn.putrequest(self.command, path, skip_host=True, skip_accept_encoding=True)
        for k, v in headers:
            conn.putheader(k, v)
        if body is not None:
            conn.putheader("Content-Length", str(len(body)))
            conn.endheaders()
            if body:
                conn.send(body)
        elif stream_from_client and content_length is not None:
            conn.putheader("Content-Length", str(content_length))
            conn.endheaders()
            remaining = content_length
            while remaining > 0:
                chunk = self.rfile.read(min(65536, remaining))
                if not chunk:
                    break
                conn.send(chunk)
                remaining -= len(chunk)
        else:
            conn.endheaders()
        return conn.getresponse()

    def _console(self, path):
        route = path.partition('?')[0]
        reads = {'/', '/api/status', '/api/dsh/update/check', '/api/dsh/update/state'}
        writes = {
            '/api/dsh/update', '/api/dsh/cleanup', '/api/dsh/rollback',
            '/api/dsh/update/stop', '/api/dsh/restart',
        }
        if self.headers.get('Upgrade'):
            return self.send_error(400)
        headers = {'Host': 'localhost', 'X-DSH-Console': '1', 'Connection': 'close'}
        body = None
        if self.command in ('GET', 'HEAD'):
            if route not in reads and not re.fullmatch(r'/assets/[a-zA-Z0-9_.-]+', route):
                return self.send_error(404)
        elif self.command == 'POST' and route in writes:
            if self.headers.get('Sec-Fetch-Site', 'same-origin') != 'same-origin' or self.headers.get('X-DSH-Console') != '1':
                return self.send_error(403)
            if not _is_platform_admin(self.headers):
                error = '{"err":"需要 fnOS 管理员权限"}'.encode('utf-8')
                self.send_response(403)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(error)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Connection', 'close')  # 请求体尚未读取
                self.end_headers()
                self.wfile.write(error)
                return
            if self.headers.get_content_type() != 'application/json':
                return self.send_error(415)
            length = self.headers.get('Content-Length', '')
            if not length.isdigit() or self.headers.get('Transfer-Encoding'):
                return self.send_error(411)
            if int(length) > 4096:
                return self.send_error(413)
            body = self._read_exact(int(length))
            if len(body) != int(length):
                return self.send_error(400)
            headers['Content-Type'] = 'application/json'
        else:
            return self.send_error(405)

        # 单次 Unix 连接只传递明确允许的头，不进入 dsh 的 TCP 连接池。
        conn = http.client.HTTPConnection('localhost', timeout=BACKEND_TIMEOUT)
        try:
            conn.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            conn.sock.settimeout(BACKEND_TIMEOUT)
            conn.sock.connect(DASH_SOCKET)
            conn.request(self.command, path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            self.send_response(response.status)
            self.send_header('Content-Type', response.getheader('Content-Type', 'application/octet-stream'))
            self.send_header('Content-Length', response.getheader('Content-Length', str(len(data))))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if data:
                self.wfile.write(data)
        finally:
            conn.close()

    def _document(self, path):
        destination = self.headers.get('Sec-Fetch-Dest')
        view = self.headers.get('X-DSH-View')
        if destination in ('iframe', 'frame') or view == 'iframe' or not os.path.isfile(DSH_JS):
            return self._console('/')
        if not destination and self.command == 'GET':
            # 局域网 HTTP 下浏览器可能省略 Fetch Metadata。在同一地址识别嵌入窗口。
            if not view and 'text/html' in self.headers.get('Accept', ''):
                data = b'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>DeepSeek Harness</title></head><body><script>
fetch(location.href, {headers: {'X-DSH-View': self === top ? 'web' : 'iframe'}, cache: 'no-store'})
  .then(response => {
    if (!response.ok || !response.headers.get('content-type')?.includes('text/html')) throw Error();
    return response.text();
  })
  .then(html => { document.open(); document.write(html); document.close(); })
  .catch(() => { document.body.textContent = 'DeepSeek Harness unavailable'; });
</script></body></html>'''
                self.send_response(200)
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
        return self._web(path, recover_console=True)

    def _proxy(self):
        path = _strip_gateway_prefix(self.path, GATEWAY_PREFIX)
        route = path.partition('?')[0]
        try:
            if route == '/' and self.command in ('GET', 'HEAD') and not self.headers.get('Upgrade'):
                return self._document(path)
            if route in ('/console', '/advanced') or route.startswith(('/console/', '/advanced/')) or route.rstrip('/') == '/_console':
                return self.send_error(404)
            if route.startswith(CONSOLE_PREFIX):
                return self._console('/' + path[len(CONSOLE_PREFIX):])
            return self._web(path)
        except (OSError, http.client.HTTPException):
            self.send_error(502, 'Service unavailable')

    def _web(self, path, recover_console=False):
        conn = None
        reusable = False
        poolable = False
        backend = BACKEND
        response_started = False
        try:
            # WebSocket 升级请求走原始 socket 直通: http.client 对 101 的处理
            # 不可靠, 且必须保留 Connection: Upgrade / Upgrade 头才能让 Node 后端
            # 进入升级分支 (此前 Connection 被剥掉 → dsh 当普通 GET 回 404)
            if (self.headers.get("Upgrade") or "").lower() == "websocket":
                return self._ws_proxy(path)

            # 静态资产透传 Accept-Encoding (节省 65%~80% 公网流量); 可能返回 HTML 的路径剥离压缩头
            passthrough_encoding = bool(_COMPRESSIBLE_PASSTHROUGH_RE.search(path))
            te = (self.headers.get("Transfer-Encoding") or "").lower()
            is_chunked_req = "chunked" in te
            length = self.headers.get("Content-Length")
            content_length = int(length) if (not is_chunked_req and length and length.isdigit()) else None

            # 小请求体 (≤64KB) 读入内存，仅让 GET/HEAD 的失效池连接可无痛重试；写请求不复用连接池
            body = None
            stream_from_client = False
            if is_chunked_req:
                body = self._read_chunked_body()
            elif content_length is not None:
                if content_length <= 65536:
                    body = self._read_exact(content_length)
                else:
                    stream_from_client = True
            poolable = self.command in ('GET', 'HEAD') and not stream_from_client

            loopback = f"http://127.0.0.1:{backend[1]}"
            fwd_headers = [("Host", f"127.0.0.1:{backend[1]}"), ("Connection", "keep-alive")]
            for k, v in self.headers.items():
                lk = k.lower()
                if lk in ("host", "connection", "transfer-encoding", "content-length"):
                    continue
                if lk == "accept-encoding" and not passthrough_encoding:
                    continue
                if lk in ("origin", "referer"):
                    v = _rebase_origin(v, loopback)
                fwd_headers.append((k, v))

            if stream_from_client:
                conn = http.client.HTTPConnection(*backend, timeout=BACKEND_TIMEOUT)
                resp = self._send_backend_request(conn, path, fwd_headers, None, content_length, True)
            elif poolable:
                conn, from_pool = _POOL.acquire(backend[0], backend[1], BACKEND_TIMEOUT)
                try:
                    resp = self._send_backend_request(conn, path, fwd_headers, body, None, False)
                except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError, http.client.BadStatusLine):
                    if not from_pool:
                        raise
                    try:
                        conn.close()
                    except Exception:
                        pass
                    conn = http.client.HTTPConnection(*backend, timeout=BACKEND_TIMEOUT)
                    resp = self._send_backend_request(conn, path, fwd_headers, body, None, False)
            else:
                conn = http.client.HTTPConnection(*backend, timeout=BACKEND_TIMEOUT)
                resp = self._send_backend_request(conn, path, fwd_headers, body, None, False)

            ctype = resp.getheader("Content-Type", "").lower()
            cenc = resp.getheader("Content-Encoding", "").lower()
            resp_cl = resp.getheader("Content-Length")
            is_sse = "text/event-stream" in ctype
            is_html = "text/html" in ctype and self.command != "HEAD"

            # 转发状态行 + 响应头
            self.send_response(resp.status)
            response_started = True
            if is_html:
                self.send_header('Cache-Control', 'no-store')
            if is_sse:
                self.send_header('Cache-Control', 'no-store, no-transform')
                self.send_header('X-Accel-Buffering', 'no')
            strip_cenc = is_html and cenc == "gzip"
            for k, v in resp.getheaders():
                lk = k.lower()
                if lk in ("transfer-encoding", "connection", "content-length"):
                    continue
                if is_html and lk in ('cache-control', 'etag', 'last-modified'):
                    continue
                if is_sse and lk in ('cache-control', 'x-accel-buffering'):
                    continue
                if strip_cenc and lk == "content-encoding":
                    continue
                self.send_header(k, v)

            if self.command == "HEAD" or resp.status in (204, 304):
                if resp_cl is not None:
                    self.send_header("Content-Length", resp_cl)
                self.end_headers()
                resp.read()
                reusable = not resp.will_close
            elif is_html:
                raw_html = resp.read()
                if strip_cenc:
                    try:
                        raw_html = gzip.decompress(raw_html)
                    except Exception:
                        pass
                data = _rewrite_html(raw_html)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                reusable = not resp.will_close
            elif is_sse or resp_cl is None:
                # 流式响应 (SSE / 未声明长度): 逐块按 chunked 转发, 避免阻塞与 OOM
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                with _watch_sse_client(self.connection, resp) if is_sse else nullcontext():
                    while True:
                        chunk = resp.read1(4096) if is_sse else resp.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(f"{len(chunk):x}\r\n".encode("ascii") + chunk + b"\r\n")
                        self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
                reusable = (not is_sse) and (not resp.will_close)
            else:
                # 已知长度的非 HTML 响应: 分块流式透传
                self.send_header("Content-Length", resp_cl)
                self.end_headers()
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                self.wfile.flush()
                reusable = not resp.will_close
        except Exception as e:
            reusable = False
            if response_started:
                # 状态行已经发给浏览器，不能再追加一个 502。关闭当前响应，
                # 由 EventSource / fetch 自己按协议重连或报告结束。
                self.close_connection = True
                return
            if recover_console and isinstance(e, (OSError, http.client.HTTPException)):
                return self._console('/')
            try:
                self.send_response(502)
                self.send_header("Content-Type", "text/plain")
                msg = str(e).encode("utf-8", errors="replace")
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
            except Exception:
                pass
        finally:
            if conn:
                if reusable and poolable:
                    _POOL.release(conn, backend[0], backend[1])
                else:
                    try:
                        conn.close()
                    except Exception:
                        pass

    def _read_exact(self, n: int) -> bytes:
        buf = bytearray()
        while len(buf) < n:
            chunk = self.rfile.read(n - len(buf))
            if not chunk:
                break
            buf.extend(chunk)
        return bytes(buf)

    def _read_chunked_body(self):
        """解码 HTTP/1.1 chunked 请求体 (含 trailer), 返回完整 bytes."""
        chunks = []
        while True:
            line = self.rfile.readline(65537)
            if not line:
                break
            size_token = line.split(b";", 1)[0].strip()
            try:
                size = int(size_token, 16)
            except ValueError:
                break
            if size == 0:
                while True:  # 丢弃 trailer 直到空行
                    trailer = self.rfile.readline(65537)
                    if trailer in (b"\r\n", b"\n", b""):
                        break
                break
            chunk = self._read_exact(size)
            if len(chunk) < size:
                if chunk:
                    chunks.append(chunk)
                break
            chunks.append(chunk)
            # 兼容 CRLF 或单 LF 块尾, 避免 read(2) 误吞下一块长度首字节
            self.rfile.readline(65537)
        return b"".join(chunks)

    def _ws_proxy(self, path):
        """WebSocket 升级请求: 原始 socket 直通后端, 不经 http.client.

        手工组转发请求 (剥网关前缀, Host 改写回环, Connection/Upgrade 原样保留),
        透传后端 101 响应后进入单线程 selectors 双向字节流中继; 非 101 (如 404) 转发给客户端.
        """
        backend = None
        try:
            backend = socket.create_connection(BACKEND, timeout=30)
            lines = [f"{self.command} {path} HTTP/1.1"]
            loopback = f"http://127.0.0.1:{DSH_PORT}"
            for k, v in self.headers.items():
                if k.lower() in ("host", "connection", "upgrade", "content-length"):
                    continue
                if k.lower() in ("origin", "referer"):
                    v = _rebase_origin(v, loopback)
                lines.append(f"{k}: {v}")
            lines.append(f"Host: 127.0.0.1:{DSH_PORT}")
            lines.append("Connection: Upgrade")
            lines.append(f"Upgrade: {self.headers.get('Upgrade')}")
            backend.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("latin1"))
            # 读后端响应头 (逐字节兜底, 不多读 body); 头部有大小上限, 防止异常后端撑爆内存
            buf = b""
            while b"\r\n\r\n" not in buf:
                chunk = backend.recv(4096)
                if not chunk:
                    break
                buf += chunk
                if len(buf) > 65536:
                    raise RuntimeError("websocket handshake headers too large (>64KB)")
            head, _, rest = buf.partition(b"\r\n\r\n")
            head_lines = head.split(b"\r\n")
            status_line = head_lines[0].decode("latin1")
            parts = status_line.split(" ", 2)
            code = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 502
            # 解析后端响应头: 过滤 hop-by-hop 与 BaseHTTPRequestHandler 会自动补的
            # Server/Date (避免重复), Content-Length 单独记录下来补齐 body.
            resp_headers = []
            content_length = None
            for h in head_lines[1:]:
                k, _, v = h.partition(b":")
                name = k.decode("latin1").strip()
                value = v.decode("latin1").strip()
                if not name:
                    continue
                lname = name.lower()
                if lname in ("server", "date"):
                    continue
                # 101 Switching Protocols 必须保留 Connection: Upgrade / Upgrade
                # (RFC 6455), 否则客户端判定握手失败; 仅非 101 响应剥 hop-by-hop 头.
                if code != 101 and lname in ("connection", "keep-alive", "transfer-encoding"):
                    continue
                if lname == "content-length":
                    try:
                        content_length = int(value)
                    except ValueError:
                        content_length = None
                    continue
                resp_headers.append((name, value))
            self.send_response(code, parts[2] if len(parts) > 2 else "")
            for name, value in resp_headers:
                self.send_header(name, value)
            if code == 101:
                self.end_headers()
                if rest:
                    self.wfile.write(rest)
                    self.wfile.flush()  # 与随后的原始 socket 中继混写, 确保首帧先发出
                # 清除握手阶段的 30s 超时, 避免 WebSocket 空闲 30s 被 recv 超时踢断
                backend.settimeout(None)
                self.close_connection = True
                _relay(self.connection, backend)
            else:
                # 非 101: 按 Content-Length 补齐 body, 避免只发出头部缓冲里的片段,
                # 让客户端收到截断的 4xx/5xx 响应
                body = rest
                if content_length is not None:
                    remaining = content_length - len(body)
                    while remaining > 0:
                        chunk = backend.recv(min(65536, remaining))
                        if not chunk:
                            break
                        body += chunk
                        remaining -= len(chunk)
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if body:
                    self.wfile.write(body)
                    self.wfile.flush()
        except Exception as e:
            try:
                self.send_response(502)
                self.send_header("Content-Type", "text/plain")
                msg = str(e).encode("utf-8", errors="replace")
                self.send_header("Content-Length", str(len(msg)))
                self.end_headers()
                self.wfile.write(msg)
            except Exception:
                pass
        finally:
            if backend:
                try:
                    backend.close()
                except Exception:
                    pass

    def do_GET(self):  # noqa: N802
        self._proxy()

    def do_POST(self):  # noqa: N802
        self._proxy()

    def do_PUT(self):  # noqa: N802
        self._proxy()

    def do_PATCH(self):  # noqa: N802
        self._proxy()

    def do_DELETE(self):  # noqa: N802
        self._proxy()

    def do_OPTIONS(self):  # noqa: N802
        self._proxy()

    def do_HEAD(self):  # noqa: N802
        self._proxy()

    def log_message(self, *args):
        pass


class UnixServer(ThreadingHTTPServer):
    def server_bind(self):
        path = self.server_address
        if os.path.lexists(path):
            entry = os.lstat(path)
            if not stat.S_ISSOCK(entry.st_mode) or entry.st_uid != os.geteuid():
                raise RuntimeError('网关路径已被占用')
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                probe.settimeout(1)
                result = probe.connect_ex(path)
                if result != errno.ECONNREFUSED:
                    raise RuntimeError('网关 socket 正在使用')
            if not os.path.samestat(entry, os.lstat(path)):
                raise RuntimeError('网关 socket 已发生变化')
            os.unlink(path)
        try:
            super().server_bind()
        except OSError as error:
            if error.errno != errno.EADDRINUSE:
                raise
            raise RuntimeError('网关路径已被占用') from error

    def get_request(self):
        # BaseHTTPRequestHandler 在报告请求异常时需要有效的 client_address。
        client, _ = self.socket.accept()
        return client, ('localhost', 0)

    address_family = socket.AF_UNIX
    allow_reuse_address = True


def main():
    def terminate(signum, frame):
        raise SystemExit(0)

    with UnixServer(SOCK_PATH, Handler) as server:
        bound = os.lstat(SOCK_PATH)
        signal.signal(signal.SIGTERM, terminate)
        try:
            print(f"dsh proxy: {SOCK_PATH} -> 127.0.0.1:{DSH_PORT}")
            server.serve_forever()
        finally:
            try:
                if os.path.samestat(bound, os.lstat(SOCK_PATH)):
                    os.unlink(SOCK_PATH)
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    main()
